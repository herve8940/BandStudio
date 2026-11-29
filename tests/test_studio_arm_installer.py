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

@pytest.mark.skipif(sys.platform == "win32", reason="macOS installer uses a POSIX file lock")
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
    (tmp_path/'demucs.json').write_text('{}')
    monkeypatch.setattr(module, 'RESOURCES', tmp_path)
    monkeypatch.setattr(module, 'ready', lambda engine,index,models: index == 0)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(module.os,'environ',dict(module.os.environ))
    with pytest.raises(RuntimeError,match='network interrupted'):
        module.setup(engine,None)
    assert calls[0][1].name=='install_words_mac.sh' and not (markers/'1').exists()

@pytest.mark.skipif(sys.platform == "win32", reason="macOS installer uses a POSIX file lock")
def test_existing_engines_skip_downloads_without_receipts(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location('arm_setup', ROOT/'install/macos-arm64/provision.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    (tmp_path/'demucs.json').write_text('{}')
    monkeypatch.setattr(module, 'RESOURCES', tmp_path)
    monkeypatch.setattr(module.os, 'environ', dict(module.os.environ))
    monkeypatch.chdir(tmp_path)
    checks=[]
    def present(engine,index,models):
        checks.append(index)
        return True
    monkeypatch.setattr(module,'ready',present)
    monkeypatch.setattr(module,'run',lambda *a,**k:pytest.fail("unexpected installation"))
    module.setup(tmp_path,None)
    assert checks == list(range(7))

def test_whisper_keeps_inference_on_indexed_mps_and_moves_only_dtw(monkeypatch):
    import types
    import reacue_transcribe
    whisper=types.ModuleType('whisper')
    timing=types.ModuleType('whisper.timing')
    timing.dtw=lambda matrix: matrix
    whisper.timing=timing
    monkeypatch.setitem(sys.modules,'whisper',whisper)
    monkeypatch.setitem(sys.modules,'whisper.timing',timing)
    matrix=SimpleNamespace(cpu=lambda:'cpu cost matrix')
    model=SimpleNamespace(device='mps:0')
    assert reacue_transcribe.on_whisper_device(model, lambda:timing.dtw(matrix)) == 'cpu cost matrix'
    assert timing.dtw(matrix) is matrix


def test_long_demucs_convolutions_preserve_samples_across_tiles():
    torch = pytest.importorskip('torch')
    x = torch.randn(2, 4, 79)
    for layer in [torch.nn.Conv1d(4, 6, 5, stride=3, padding=2, dilation=2, groups=2),
                  torch.nn.ConvTranspose1d(4, 6, 5, stride=3, padding=2, dilation=2,
                                           output_padding=1, groups=2)]:
        tiled = (reacue_metal._tiled_conv1d if isinstance(layer, torch.nn.Conv1d)
                 else reacue_metal._tiled_transpose1d)
        with torch.inference_mode():
            torch.testing.assert_close(tiled(layer, x, block=7), layer(x))
