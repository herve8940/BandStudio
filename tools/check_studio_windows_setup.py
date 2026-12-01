"""Install the real EXE twice in an isolated account directory and exercise its bundled GUI."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def check(exe):
    with tempfile.TemporaryDirectory(prefix='BandStudio contrôle ') as scratch:
        target = Path(scratch)/'BandStudio'
        # NSIS requires /D=... as the last, unquoted part of its command line.
        command = f'"{exe.resolve()}" /S /D={target}'
        for attempt in range(2):
            subprocess.run(command, check=True, timeout=240)
            assert (target/'BandStudio.exe').is_file()
            marker = target/'engine/preserved-model.txt'
            if attempt:
                assert marker.read_text() == 'existing engine'
            marker.write_text('existing engine')
        engine = target/'engine'
        subprocess.run([engine/'python/python.exe','-c',
                        'import tkinter as tk; root=tk.Tk(); root.update(); root.destroy(); '
                        'from windows import engine_installer; assert len(engine_installer.STEPS)==8'],
                       cwd=engine, env={**os.environ,'PYTHONUTF8':'1'}, check=True, timeout=60)

        # Exercise the native bootstrap's exact UTF-8 pipes with an isolated worker.
        launcher = engine/'windows/launcher.py'
        launcher.write_text("import sys\nprint('Préparation réussie')\nprint('Vérification terminée', file=sys.stderr)\n", encoding='utf-8')
        account = Path(scratch)/'Compte é'
        subprocess.run([target/'BandStudio.exe'], env={**os.environ,'LOCALAPPDATA':str(account)},
                       cwd=target, check=True, timeout=60)
        output = (account/'BandStudio/Logs/startup.log').read_text(encoding='utf-8-sig')
        assert 'Préparation réussie' in output and 'Vérification terminée' in output, output


if __name__ == '__main__':
    check(Path(sys.argv[1]))
