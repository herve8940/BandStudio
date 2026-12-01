from pathlib import Path
import io
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'desktop/studio'))
from windows import engine_installer as wizard


def test_retry_checks_existing_engines_without_reinstalling_them(tmp_path, monkeypatch):
    ready = {'stems', 'rhythm'}
    calls = []
    fail = True
    def install(engine, python, step, env, log):
        nonlocal fail
        calls.append(step)
        if step == 'words' and fail:
            fail = False
            raise OSError('interrupted')
        ready.add(step)
    monkeypatch.setattr(wizard, 'verified', lambda engine, python, step, env, log: step in ready)
    monkeypatch.setattr(wizard, 'install_step', install)
    log = io.StringIO()
    progress = []
    def report(count, name):
        progress.append(count)
    with pytest.raises(OSError, match='interrupted'):
        wizard.provision(tmp_path, report, log)
    wizard.provision(tmp_path, report, log)
    assert calls == ['drumsep','words','words','chords','drums','structure','creative']
    assert progress[-1] == 8
    calls.clear()
    wizard.provision(tmp_path, report, log)
    assert not calls


def test_failed_verification_stops_at_the_same_engine(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(wizard, 'verified', lambda *args:False)
    monkeypatch.setattr(wizard, 'install_step', lambda engine, python, step, env, log:calls.append(step))
    with pytest.raises(RuntimeError):
        wizard.provision(tmp_path, lambda *args:None, io.StringIO())
    assert calls == ['stems']


def test_updater_contains_both_entrypoints_and_their_dependencies(tmp_path):
    sys.path.insert(0, str(ROOT/'tools'))
    from package_studio_update import build
    import zipfile
    build(tmp_path, 'windows-x64')
    with zipfile.ZipFile(tmp_path/'BandStudio-update-windows-x64.zip') as bundle:
        for name in ('engine/windows/engine_installer.py','engine/windows/verify_engine.py',
                     'engine/windows/prepare_webview.ps1','engine/web/adapter.js','engine/tools/setup_studio_models.py'):
            assert name in bundle.namelist()
        for page in ('index.html','index.en.html'):
            html = bundle.read('engine/web/'+page)
            assert b'data-action="installAllEngines"' in html
            assert b'id="installedVersion"' in html
