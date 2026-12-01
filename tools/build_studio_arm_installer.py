"""Build the complete graphical installer, including on an Intel build Mac."""
import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile

import build_studio_mac as studio
from package_studio_mac_arm64 import MODELS
from package_studio_update import build as build_update
from updater import extract

ROOT = studio.ROOT
from studio_version import VERSION
WHEEL = 'https://files.pythonhosted.org/packages/9e/d4/d42eabbd9b61a965e0a262e06bf8452744593e7a3110a5c4273c4e917729/uv-0.13.0-py3-none-macosx_11_0_arm64.whl'
SHA256 = 'a5f93ae362b751737cecef0bbc0294624be68a843ff9b32d86e6862a26101630'


def run(*args):
    subprocess.run(args, check=True)


INTEL_WHEEL = 'https://files.pythonhosted.org/packages/ff/27/2a2dde8a643337b6746a8e632b3ba8aef7c82b9bc28642bb94dd3a046ef5/uv-0.13.0-py3-none-macosx_10_12_x86_64.whl'
INTEL_SHA256 = '93265932cb2efd1486d4d182211281b3f0b31637e2fc160c4c8d7b15294188d1'


def build(work, target, wheel, for_update=False, arch='arm64'):
    platform_key = 'macos-arm64' if arch == 'arm64' else 'macos-x64'
    studio.build(None, arch=arch)
    app = work / 'image/Installer BandStudio.app'
    res = app / 'Contents/Resources'
    mac = app / 'Contents/MacOS'
    mac.mkdir(parents=True)
    (res / 'bin').mkdir(parents=True)
    source = ROOT / 'install/macos-arm64'
    run('xcrun','swiftc','-O','-target',arch+'-apple-macosx15.0','-module-cache-path',
        studio.BUILD/'swift-module-cache',source/'Installer.swift','-o',mac/'Installer','-framework','AppKit')
    (app / 'Contents/Info.plist').write_bytes(plistlib.dumps(dict(CFBundleName='Installer BandStudio',
        CFBundleIdentifier='fr.bandstudio.installer.'+arch, CFBundleExecutable='Installer',
        CFBundlePackageType='APPL', CFBundleVersion='1', CFBundleShortVersionString=VERSION,
        LSMinimumSystemVersion='15.0', CFBundleIconFile='BandStudio.icns')))
    if not wheel:
        wheel = work / 'uv.whl'
        urllib.request.urlretrieve(WHEEL if arch == 'arm64' else INTEL_WHEEL,wheel)
    if hashlib.sha256(wheel.read_bytes()).hexdigest() != (SHA256 if arch == 'arm64' else INTEL_SHA256):
        raise ValueError('Invalid uv wheel checksum')
    with zipfile.ZipFile(wheel) as archive:
        for name in ['uv','LICENSE-APACHE','LICENSE-MIT']:
            [entry] = [p for p in archive.namelist() if Path(p).name == name and not p.endswith('/')]
            dest = res / 'bin' / name
            dest.write_bytes(archive.read(entry))
    (res / 'bin/uv').chmod(0o755)
    run('lipo',res/'bin/uv','-verify_arch',arch)
    bundle = studio.BUILD / 'BandStudio.app'
    embedded = bundle / 'Contents/Resources/engine-installer.zip'
    # The full installer contains BandStudio, never a second copy of itself.
    embedded.unlink(missing_ok=True)
    run('codesign', '--force', '--sign', '-', bundle)
    shutil.copytree(bundle, res / bundle.name)
    shutil.copy2(ROOT/'desktop/studio/assets/BandStudio.icns',res)
    shutil.copy2(source/'provision.py',res)
    shutil.copy2(ROOT/'THIRD_PARTY_NOTICES.md',res/'Licences.txt')
    build_update(work/'update',platform_key)
    extract(work/'update'/f'BandStudio-update-{platform_key}.zip', work/'code')
    engine = res / 'Engine'
    shutil.move(work/'code/engine',engine)
    studio.write_catalog(engine)
    (engine/'.studio-owned').write_text('BandStudio standalone analysis runtime\n')
    (engine/'install').mkdir(exist_ok=True)
    for name in ('words','chords','drums','structure'):
        shutil.copy2(ROOT/'install'/f'install_{name}_mac.sh',engine/'install')
    shutil.copy2(ROOT/'THIRD_PARTY_NOTICES.md',engine)
    shutil.copy2(ROOT/'LICENSE',engine)
    (res/'demucs.json').write_text(json.dumps(MODELS))
    (res/'architecture').write_text(arch)
    identity = hashlib.sha256(arch.encode())
    for path in sorted([p for p in engine.rglob('*') if p.is_file()] + [res/'provision.py',res/'demucs.json']):
        identity.update(path.relative_to(res).as_posix().encode())
        identity.update(hashlib.sha256(path.read_bytes()).digest())
    (res/'payload-id').write_text(identity.hexdigest()[:20])
    run('codesign','--force','--sign','-',app)
    run('codesign','--verify','--deep','--strict',app)
    run('lipo',res/'BandStudio.app/Contents/MacOS/BandStudio','-verify_arch',arch)
    if for_update:
        run('/usr/bin/ditto','-c','-k','--keepParent',app,embedded)
        run('codesign','--force','--sign','-',bundle)
    target.parent.mkdir(parents=True,exist_ok=True)
    run('hdiutil','create','-ov','-fs','HFS+','-volname','Installer BandStudio',
        '-format','UDZO','-srcfolder',work/'image',target)
    run('hdiutil','verify',target)
    target.with_suffix('.dmg.sha256').write_text(hashlib.sha256(target.read_bytes()).hexdigest()+'  '+target.name+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--uv-wheel', type=Path)
    parser.add_argument('--for-update', action='store_true')
    parser.add_argument('--arch', choices=['arm64','x86_64'], default='arm64')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='BandStudio-complet-') as scratch:
        name = 'arm64' if args.arch == 'arm64' else 'x64'
        target = args.output or ROOT/'dist/bandstudio'/f'BandStudio-Complet-macOS-{name}.dmg'
        build(Path(scratch), target.resolve(), args.uv_wheel, args.for_update, args.arch)
