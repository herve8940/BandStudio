"""Create the first-install Apple Silicon package on a native macOS runner."""
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import plistlib
import shutil
import subprocess
import sys
import tempfile
import urllib.request

import build_studio_mac as studio

ROOT = studio.ROOT
VERSION = '1.1.0'
NAME = 'BandStudio-1.1.0-macOS-arm64.dmg'
ENGINE = Path('Library/Application Support/BandStudio/Engine-arm64')
MODELS = {
    '955717e8-8726e21a.th': '8726e21a993978c7ba086d3872e7608d7d5bfca646ca4aca459ffda844faa8b4',
    '5c90dfd2-34c22ccb.th': '34c22ccb381c6f9fdbf324f04e1e2fe21aaaf293f5ded163a162697ff9a02ddd',
    '04573f0d-f3cf25b2.th': 'f3cf25b222c4eed7cd49dd8b2c9597d50c18bd154090f7b919cfa5f93cf22c49',
    '92cfc3b6-ef3bcb9c.th': 'ef3bcb9c8b40d14ae5d51b6db2587339cc12c6b77c0be151ce6d69002e087bf2',
    'd12395a8-e57c48e6.th': 'e57c48e6b0e38af4f7118d7bd08c49f0a0c0edf7d09143bdd902ea0d237303e6',
    'f7e0c4bc-ba3fe64a.th': 'ba3fe64ae8ef66ac9a4857222ce48efbdc5eb3ad375cb79dd13debee5aaa4066',
}


def run(*args):
    subprocess.run(args, check=True)


def checksum(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def add_runtime(engine, scratch):
    uv = shutil.which('uv')
    if not uv:
        raise SystemExit('Install uv on the build runner.')
    managed = scratch / 'managed'
    run(uv, 'python', 'install', '--no-bin', '--install-dir', managed, '3.12.15')
    (base,) = [p for p in managed.glob('cpython-3.12.*-macos-aarch64-none') if not p.is_symlink()]
    python_dir = engine / 'python312'
    shutil.move(base, python_dir)
    python = python_dir / 'bin/python3.12'
    run(uv, 'pip', 'install', '--python', python, '--break-system-packages',
        '-r', ROOT / 'requirements-stems.txt', 'torch==2.5.1', 'torchaudio==2.5.1',
        'scipy==1.13.1', 'librosa==0.11.0', 'numba==0.62.1', 'llvmlite==0.45.1',
        'imageio-ffmpeg==0.6.0', 'soundfile==0.13.1', 'reportlab==4.4.10', 'qrcode[pil]==8.2')
    for name in ('.venv', '.venv-demucs'):
        (engine / name).symlink_to(python_dir.name)
    tools = engine / 'import-tools'
    tools.mkdir()
    ffmpeg = Path(subprocess.check_output([python, '-c',
        'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())'], text=True).strip())
    if not ffmpeg.is_relative_to(python_dir):
        raise ValueError('FFmpeg must come from the bundled wheel')
    (tools / 'ffmpeg').symlink_to(os.path.relpath(ffmpeg, tools))
    run('lipo', '-verify_arch', 'arm64', ffmpeg)
    run('lipo', '-verify_arch', 'arm64', python)
    shutil.copy2(uv, tools / 'uv')
    uv_dist = importlib.metadata.distribution('uv')
    for name in ('LICENSE-MIT', 'LICENSE-APACHE'):
        license_file = next(path for path in uv_dist.files if path.name == name)
        shutil.copy2(uv_dist.locate_file(license_file), tools / ('uv-' + name))
    run(uv, 'pip', 'check', '--python', python)

    cache = engine / 'torch-cache/hub/checkpoints'
    cache.mkdir(parents=True)
    for name, digest in MODELS.items():
        url = 'https://dl.fbaipublicfiles.com/demucs/hybrid_transformer/' + name
        with urllib.request.urlopen(url, timeout=120) as response, (cache / name).open('wb') as target:
            shutil.copyfileobj(response, target)
        if checksum(cache / name) != digest:
            raise ValueError('Invalid model checksum: ' + name)


def package(scratch, output):
    # The update archive and the installer share the same allowlist of engine code.
    from package_studio_update import build as build_update
    from updater import extract
    update_dir = scratch / 'update'
    build_update(update_dir, 'macos-arm64')
    extract(update_dir / 'BandStudio-update-macos-arm64.zip', scratch / 'code')
    payload = scratch / 'payload'
    engine = payload / ENGINE
    engine.parent.mkdir(parents=True)
    shutil.move(scratch / 'code/engine', engine)
    studio.write_catalog(engine)
    (engine / '.studio-owned').write_text('BandStudio standalone analysis runtime\n')
    for name in ('LICENSE', 'THIRD_PARTY_NOTICES.md'):
        shutil.copy2(ROOT / name, engine / name)
    for component in ('words', 'structure', 'chords', 'drums'):
        script = ROOT / 'install' / f'install_{component}_mac.sh'
        (engine / 'install').mkdir(exist_ok=True)
        shutil.copy2(script, engine / 'install' / script.name)
    add_runtime(engine, scratch)

    app = payload / 'Applications/BandStudio.app'
    app.parent.mkdir()
    shutil.copytree(studio.BUILD / app.name, app, symlinks=True)
    resources = app / 'Contents/Resources'
    (resources / 'studio.json').write_text(json.dumps({'runtime': '~/' + ENGINE.as_posix()}))
    info = app / 'Contents/Info.plist'
    metadata = plistlib.loads(info.read_bytes())
    metadata['LSMinimumSystemVersion'] = '15.0'
    info.write_bytes(plistlib.dumps(metadata))
    run('codesign', '--force', '--sign', '-', app)
    run('codesign', '--verify', '--deep', '--strict', app)
    run('lipo', '-verify_arch', 'arm64', app / 'Contents/MacOS/BandStudio')
    for path in engine.rglob('*'):
        if path.is_symlink() and (not path.exists() or not path.resolve().is_relative_to(engine.resolve())):
            raise ValueError('Non-portable symbolic link: ' + str(path))

    component = scratch / 'BandStudioComponent.pkg'
    plist = scratch / 'components.plist'
    plist.write_bytes(plistlib.dumps([dict(RootRelativeBundlePath='Applications/BandStudio.app',
        BundleIsRelocatable=False, BundleHasStrictIdentifier=True, BundleIsVersionChecked=False,
        BundleOverwriteAction='upgrade')]))
    run('pkgbuild', '--root', payload, '--identifier', 'fr.bandstudio.mac.arm64',
        '--component-plist', plist, '--version', VERSION, '--install-location', '/', component)
    image_root = scratch / 'image'
    image_root.mkdir()
    run('productbuild', '--distribution', ROOT / 'install/BandStudio-arm64.xml',
        '--package-path', scratch, image_root / 'Installer BandStudio.pkg')
    run('hdiutil', 'create', '-fs', 'HFS+', '-volname', 'BandStudio Apple Silicon',
        '-format', 'UDZO', '-srcfolder', image_root, output)
    run('hdiutil', 'verify', output)
    output.with_suffix('.dmg.sha256').write_text(checksum(output) + '  ' + output.name + '\n')


if __name__ == '__main__':
    if sys.platform != 'darwin' or platform.machine() != 'arm64':
        raise SystemExit('Build on an Apple Silicon Mac.')
    target = ROOT / 'dist/bandstudio' / NAME
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='BandStudio-arm64-') as folder:
        package(Path(folder), target)
    print(target)
