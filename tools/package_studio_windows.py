#!/usr/bin/env python3
"""Build a relocatable Windows development archive from an explicit source allowlist."""
import argparse
import hashlib
from http.client import IncompleteRead, RemoteDisconnected
import json
import importlib.metadata
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from studio_export_resources import export_resources
sys.path.insert(0,str(ROOT/'desktop/studio'))
from chord_provider_defaults import write_catalog

from studio_version import VERSION, build_info


RETRY_HTTP = {408, 429, 500, 502, 503, 504}
DOWNLOAD_BACKOFF = (2, 5, 15)


def download(url, target):
    """Retry transient network failures, never leave a partial destination."""
    target.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={'User-Agent': 'BandStudio-development-build'})
    for attempt in range(len(DOWNLOAD_BACKOFF) + 1):
        temporary = None
        retry_after = None
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                with tempfile.NamedTemporaryFile(dir=target.parent, prefix=target.name + '.', suffix='.part', delete=False) as f:
                    temporary = Path(f.name)
                    shutil.copyfileobj(response, f)
                    size = response.headers.get('Content-Length')
                    if size is not None and f.tell() != int(size):
                        raise IncompleteRead(b'', max(0, int(size) - f.tell()))
            temporary.replace(target)
            return
        except urllib.error.HTTPError as error:
            retry_after = error.headers.get('Retry-After') if error.headers else None
            error.close()
            if error.code not in RETRY_HTTP or attempt == len(DOWNLOAD_BACKOFF):
                raise
            reason = f'HTTP {error.code}'
        except (TimeoutError, ConnectionResetError, IncompleteRead, RemoteDisconnected) as error:
            if attempt == len(DOWNLOAD_BACKOFF):
                raise
            reason = type(error).__name__
        except urllib.error.URLError as error:
            if not isinstance(error.reason, (TimeoutError, ConnectionResetError)) or attempt == len(DOWNLOAD_BACKOFF):
                raise
            reason = type(error.reason).__name__
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        delay = DOWNLOAD_BACKOFF[attempt]
        if retry_after is not None and retry_after.isascii() and retry_after.isdecimal() and len(retry_after) <= 8:
            delay = min(60, max(delay, int(retry_after)))
        print(f'{url}: {reason}; retrying in {delay}s', file=sys.stderr, flush=True)
        time.sleep(delay)


def download_ffmpeg(url, cache):
    checksum, archive = cache/'ffmpeg.sha256', cache/'ffmpeg.zip'
    download(url + '.sha256', checksum)
    fields = checksum.read_text(encoding='ascii').split()
    if not fields or len(fields[0]) != 64 or any(c not in '0123456789abcdefABCDEF' for c in fields[0]):
        raise ValueError('Invalid FFmpeg SHA-256 checksum')
    expected = fields[0].lower()
    download(url, archive)
    with archive.open('rb') as binary:
        actual = hashlib.file_digest(binary, 'sha256').hexdigest()
    if actual != expected:
        archive.unlink()
        raise ValueError('FFmpeg archive failed SHA-256 verification')
    return archive, expected


def extract(zip_path,target):
    with zipfile.ZipFile(zip_path) as archive:
        for item in archive.infolist():
            path=(target/item.filename).resolve()
            if not path.is_relative_to(target.resolve()):raise ValueError('Archive path escapes destination')
        archive.extractall(target)


def source_files():
    files=[ROOT/'LICENSE',ROOT/'THIRD_PARTY_NOTICES.md']
    for name in ['ui_language.py','services.py','analysis_cache.py','analysis_audio.py','rhythm_quality.py','rhythm_adapter.py','cue_corrector.py','cue_corrector_runtime.py','cue_corrector_bundle.py','chord_provider_defaults.py','cue_feedback.py','structure_review.py','structure_sources.py','song_memory.py','musical_patterns.py','chord_sources.py','lyrics_reference.py','lyrics_alignment.py','chord_alignment.py','chord_features.py','section_evidence.py','chart_sections.py','chord_choice.py','section_functions.py','musical_timing.py','section_grid_rollback.py','listening.py','diagnostics.py','compute.py','catalog.py','artwork.py','updater.py','preparation.py','batch_queue.py','batch_project.py','platform_tools.py','worker.py','analysis_progress.py','advanced.py','phone.py','creative.py']:files.append(ROOT/'desktop/studio'/name)
    for name in ('rhythm-quality.json','rhythm-adapter.json'):
        calibration=ROOT/'desktop/studio'/name
        if calibration.is_file():files.append(calibration)
    files += [ROOT/'desktop/studio/assets/BandStudio.ico']
    files+=list((ROOT/'desktop/studio/windows').glob('*.py'))+list((ROOT/'desktop/studio/windows').glob('*.js'))+list((ROOT/'desktop/studio/windows').glob('*.ps1'))
    files+=[p for p in (ROOT/'desktop/studio/web').iterdir() if p.suffix in ('.html','.js','.css','.svg','.ico')]
    for name in ['reacue_structure.py','reacue_metal.py','reacue_performance.py','reacue_transcribe.py','reacue_words.py','reacue_chords.py','reacue_drums.py','reacue_stems.py','reacue_gpu.py']:files.append(ROOT/name)
    for component in ['stems','structure','words','chords','drums']:
        files.extend([ROOT/'install'/('install_'+component+'_windows.ps1'),ROOT/('requirements-'+component+'.txt')])
    files.append(ROOT/'requirements-whisper.txt')
    files.extend([ROOT/'tools/setup_studio_models.py',ROOT/'tools/setup_studio_rhythm.py',ROOT/'tools/setup_studio_creative.py'])
    return files


def build(output):
    if os.name!='nt':raise SystemExit('Run this builder on Windows x64 (GitHub Actions).')
    output=Path(output).resolve();stage=output/'stage';package=stage/'BandStudio';engine=package/'engine';engine.mkdir(parents=True,exist_ok=False)
    for source in source_files():
        if source.is_relative_to(ROOT/'desktop/studio'):relative=source.relative_to(ROOT/'desktop/studio')
        else:relative=source.relative_to(ROOT)
        dest=engine/relative;dest.parent.mkdir(parents=True,exist_ok=True)
        if source.suffix=='.ps1' and source.parent.name=='install':
            # Keep original executable/module filenames, while naming this product in console messages.
            text=source.read_text(encoding='utf-8-sig').replace('ReaCue','BandStudio')
            dest.write_bytes(b'\xef\xbb\xbf'+text.replace('\r\n','\n').replace('\n','\r\n').encode('utf-8'))
        else:shutil.copy2(source,dest)
    for source, relative in export_resources():
        destination = engine / relative
        destination.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(source,destination)
    write_catalog(engine)
    (engine/'build.json').write_text(json.dumps(build_info()))
    shutil.copy2(ROOT/'desktop/studio/README.en.txt',package/'README.en.txt')
    shutil.copy2(ROOT/'desktop/studio/windows/LIRE-MOI.txt',package/'LIRE-MOI.txt')
    shutil.copy2(ROOT/'desktop/studio/windows/THIRD_PARTY.txt',package/'WINDOWS_THIRD_PARTY.txt')
    shutil.copy2(ROOT/'LICENSE',package/'LICENSE');shutil.copy2(ROOT/'THIRD_PARTY_NOTICES.md',package/'THIRD_PARTY_NOTICES.md')
    html=engine/'web/index.html';text=html.read_text(encoding='utf-8');text=text.replace("script-src 'self'","script-src 'self' 'unsafe-eval'");text=text.replace('<script src="diagnostics.js" defer>', '<script src="adapter.js" defer></script><script src="diagnostics.js" defer>');html.write_text(text,encoding='utf-8');shutil.copy2(ROOT/'desktop/studio/windows/adapter.js',engine/'web/adapter.js')
    (html.parent/'index.en.html').write_text(text.replace('<html lang="fr">', '<html lang="en">'), encoding='utf-8')
    uv=shutil.which('uv');assert uv,'uv must be installed on the build runner'
    managed=output/'python-build';env=os.environ.copy();env['UV_PYTHON_INSTALL_DIR']=str(managed)
    subprocess.run([uv,'python','install','3.12'],check=True,env=env)
    bases=list(managed.glob('cpython-3.12.*-windows-x86_64-*'));assert len(bases)==1,bases
    shutil.copytree(bases[0],engine/'python');python=engine/'python/python.exe';assert python.is_file()
    subprocess.run([uv,'pip','install','--python',str(python),'--system','--break-system-packages','-r',str(ROOT/'desktop/studio/windows/requirements.txt')],check=True)
    # Keep this with the runtime, outside code-only updates. Only unchanged
    # libraries from this inventory may have their download marker removed.
    libraries = [dict(path=p.relative_to(engine/'python').as_posix(), sha256=hashlib.sha256(p.read_bytes()).hexdigest())
                 for p in sorted((engine/'python').rglob('*')) if p.is_file() and p.suffix.lower() in ('.dll', '.pyd')]
    assert any(p['path'].lower()=='lib/site-packages/pythonnet/runtime/python.runtime.dll' for p in libraries)
    (engine/'python/runtime-libraries.json').write_text(json.dumps({'schema':1,'libraries':libraries},indent=2),encoding='utf-8')
    (engine/'tools').mkdir(exist_ok=True);shutil.copy2(uv,engine/'tools/uv.exe')
    download('https://raw.githubusercontent.com/astral-sh/uv/'+importlib.metadata.version('uv')+'/LICENSE-MIT',engine/'tools/uv-LICENSE-MIT')
    cache=output/'downloads';cache.mkdir(exist_ok=True)
    ffmpeg_url='https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip'
    archive,expected=download_ffmpeg(ffmpeg_url,cache)
    unpack=cache/'ffmpeg';extract(archive,unpack);tools=engine/'import-tools';tools.mkdir()
    for name in ['ffmpeg.exe','ffprobe.exe']:shutil.copy2(next(unpack.rglob(name)),tools/name)
    ffroot=next(unpack.iterdir())
    for name in ['LICENSE','README.txt']:
        if (ffroot/name).is_file():shutil.copy2(ffroot/name,tools/('ffmpeg-'+name))
    dependency_list=subprocess.check_output([str(python),'-c',"import importlib.metadata,json; print(json.dumps(sorted([(d.metadata['Name'],d.version) for d in importlib.metadata.distributions()])))"],text=True)
    (package/'BUNDLED_PACKAGES.json').write_text(dependency_list,encoding='utf-8')
    demo=package/'examples/Decouverte.bandstudio'
    subprocess.run([str(python),str(engine/'windows/demo.py'),str(demo)],check=True,env={**os.environ,'PYTHONPATH':str(engine),'PYTHONUTF8':'1'})
    english_demo=output/'english-demo.bandstudio'
    subprocess.run([str(python),str(engine/'windows/demo.py'),str(english_demo)],check=True,env={**os.environ,'PYTHONPATH':str(engine),'PYTHONUTF8':'1','BANDSTUDIO_UI_LANGUAGE':'en'})
    shutil.copy2(english_demo/'project.json',package/'examples/demo.en.json')
    compiler=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    subprocess.run([str(compiler),'/nologo','/target:winexe','/platform:x64','/reference:System.Windows.Forms.dll','/win32icon:'+str(ROOT/'desktop/studio/assets/BandStudio.ico'),'/out:'+str(package/'BandStudio.exe'),str(ROOT/'desktop/studio/windows/Bootstrap.cs')],check=True)
    (package/'Demarrer-avec-console.cmd').write_bytes(b'@echo off\r\nsetlocal\r\ncd /d "%~dp0"\r\nset PYTHONUTF8=1\r\n"%~dp0engine\\python\\python.exe" "%~dp0engine\\windows\\launcher.py"\r\nif errorlevel 1 pause\r\n')
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip();runtime=subprocess.check_output([str(python),'--version'],text=True).strip()
    manifest=dict(product='BandStudio',version=VERSION,commit=commit,platform='Windows 11 x64',python=runtime,models_bundled=False,ffmpeg_url=ffmpeg_url,ffmpeg_sha256=expected)
    (package/'BUILD_INFO.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    archive=output/('BandStudio-'+VERSION+'-Windows-x64.zip')
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for path in sorted(package.rglob('*')):
            if path.is_file() and '__pycache__' not in path.parts and path.suffix not in ('.pyc','.pyo'):z.write(path,path.relative_to(stage))
    archive.with_suffix('.zip.sha256').write_text(hashlib.sha256(archive.read_bytes()).hexdigest()+'  '+archive.name+'\n')
    print(archive)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,default=ROOT/'dist/bandstudio');args=parser.parse_args();build(args.output)
