"""Wrap the verified, relocatable Windows application in a per-user installer."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def build(package, target, compiler=None):
    compiler = compiler or shutil.which('makensis')
    if not compiler and os.name == 'nt':
        compiler = Path(os.environ['ProgramFiles(x86)'])/'NSIS/makensis.exe'
    if not compiler:
        raise RuntimeError('NSIS makensis is required')
    for name in ('BandStudio.exe', 'engine/python/pythonw.exe', 'engine/windows/engine_installer.py',
                 'engine/windows/verify_engine.py', 'engine/python/DLLs/_tkinter.pyd'):
        if not (package/name).is_file():
            raise ValueError(f'Incomplete Windows package: {name}')
    target.parent.mkdir(parents=True, exist_ok=True)
    prefix = '/' if os.name == 'nt' else '-'
    defines = {'PACKAGE':package.resolve(), 'OUTPUT':target.resolve(), 'ICON':ROOT/'desktop/studio/assets/BandStudio.ico'}
    subprocess.run([compiler, prefix+'V2', *[f'{prefix}D{k}={v}' for k,v in defines.items()],
                    ROOT/'install/bandstudio_windows.nsi'], check=True)
    with target.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    target.with_suffix('.exe.sha256').write_text(f'{digest}  {target.name}\n', encoding='ascii')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--package', type=Path, default=ROOT/'dist/bandstudio/stage/BandStudio')
    parser.add_argument('--output', type=Path, default=ROOT/'dist/bandstudio/BandStudio-Setup.exe')
    parser.add_argument('--compiler', type=Path)
    args = parser.parse_args()
    build(args.package, args.output, args.compiler)
