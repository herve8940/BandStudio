"""Focus on the two regressions that made the original ARM install incomplete."""
import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'desktop/studio'))
import compute
import reacue_metal

def test_apple_probe_and_backend_recovery(monkeypatch):
    monkeypatch.setattr(reacue_metal.sys, 'platform', 'darwin')
    monkeypatch.delenv('REACUE_DEVICE', raising=False)
    calls = []
    torch = SimpleNamespace(backends=SimpleNamespace(mps=SimpleNamespace(is_available=lambda:True)),
                            ones=lambda n,device:1, mps=SimpleNamespace(synchronize=lambda:None,
                            empty_cache=lambda:calls.append('release')))
    monkeypatch.setattr(compute.diagnostics,'event',lambda *args,**kw:None)
    def separate(info):
        calls.append(info['device'])
        if info['device']=='mps':
            raise RuntimeError('MPS out of memory')
        return 'stems'
    result, info = compute.run(torch,'separate',separate)
    assert result == 'stems' and info['device']=='cpu' and calls==['mps','release','cpu']
    with pytest.raises(RuntimeError, match='shape'):
        compute.run(torch,'separate',lambda _: (_ for _ in ()).throw(RuntimeError('invalid shape')))

def test_interrupted_setup_resumes_at_first_unfinished_engine(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location('arm_setup', ROOT/'install/macos-arm64/provision.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    engine=tmp_path/'Engine'
    markers=engine/'.installer'
    markers.mkdir(parents=True)
    (markers/'0').touch()
    calls=[]
    def interruption(*args,**kwargs):
        calls.append(args)
        raise RuntimeError('network interrupted')
    monkeypatch.setattr(module,'run',interruption)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(module.os,'environ',dict(module.os.environ))
    with pytest.raises(RuntimeError,match='network interrupted'):
        module.setup(engine,None)
    assert calls[0][1].name=='install_words_mac.sh' and not (markers/'1').exists()
