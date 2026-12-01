#!/usr/bin/env python3
"""Publish code-only, architecture-specific updates with a fixed runtime contract."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import zipfile

from studio_version import VERSION, build_info
from studio_export_resources import export_resources

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'desktop/studio'))
from updater import allowed_path

def build(output,platform_name,app=None):
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    output.mkdir(parents=True,exist_ok=True)
    target=output/('BandStudio-update-'+platform_name+'.zip')
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as archive:
        for source in (ROOT/'desktop/studio').rglob('*'):
            if not source.is_file() or (source.suffix not in ('.py','.html','.js','.css','.svg','.ps1') and source.name not in ('rhythm-quality.json','rhythm-adapter.json')):continue
            path='engine/'+source.relative_to(ROOT/'desktop/studio').as_posix()
            if not allowed_path(path):continue
            content=source.read_bytes()
            if platform_name.startswith('windows') and path=='engine/web/index.html':
                content=content.decode().replace("script-src 'self'","script-src 'self' 'unsafe-eval'").replace('<script src="diagnostics.js"','<script src="adapter.js" defer></script><script src="diagnostics.js"').encode()
            archive.writestr(path,content)
            if platform_name.startswith('windows') and path=='engine/web/index.html':
                archive.writestr('engine/web/index.en.html',content.replace(b'<html lang="fr">',b'<html lang="en">'))
        if platform_name.startswith('windows'):archive.write(ROOT/'desktop/studio/windows/adapter.js','engine/web/adapter.js')
        included = set(archive.namelist())
        for source, relative in export_resources():
            name = 'engine/' + relative
            if name not in included:
                assert allowed_path(name), name
                archive.write(source,name)
        for source in ROOT.glob('reacue_*.py'):archive.write(source,'engine/'+source.name)
        for source in ROOT.glob('tools/setup_studio_*.py'):archive.write(source,'engine/tools/'+source.name)
        for component in ('stems','structure','words','chords','drums','whisper'):
            archive.write(ROOT/('requirements-'+component+'.txt'),'engine/requirements-'+component+'.txt')
            script=ROOT/'install'/('install_'+component+'_windows.ps1')
            if platform_name.startswith('windows') and script.is_file():
                text=script.read_text(encoding='utf-8-sig').replace('ReaCue','BandStudio')
                archive.writestr('engine/install/'+script.name,b'\xef\xbb\xbf'+text.replace('\r\n','\n').replace('\n','\r\n').encode('utf-8'))
        archive.writestr('engine/build.json',json.dumps(build_info()))
        if app:
            for source in app.rglob('*'):
                if source.is_file():
                    path='mac-app/'+source.relative_to(app).as_posix()
                    if allowed_path(path):archive.write(source,path)
    value={'platform':platform_name,'commit':commit,'file':target.name,'sha256':hashlib.sha256(target.read_bytes()).hexdigest()}
    target.with_suffix('.json').write_text(json.dumps(value,indent=2))
    print(target)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,default=ROOT/'dist/updates');p.add_argument('--platform',required=True);p.add_argument('--app',type=Path);a=p.parse_args();build(a.output,a.platform,a.app)
