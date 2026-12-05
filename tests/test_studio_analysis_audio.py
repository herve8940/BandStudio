"""Analysis-only stereo guard: downmix contract, silence and cache invalidation."""
import importlib.util
from pathlib import Path
import sys
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'desktop'/'studio'))
from analysis_audio import analysis_mono, separation_cancellation
from analysis_cache import model_signature
from services import calibrate_grid


def example():
    return (np.sin(np.arange(16001)*.021)*.08).astype(np.float32)


@pytest.mark.parametrize('channels',[1, 2, 4])
def test_normal_audio_preserves_original_downmix_and_inputs(channels):
    x=np.random.default_rng(channels).normal(size=(8001,channels)).astype(np.float32)*.05
    before=x.copy()
    mono,chosen=analysis_mono(x)
    assert chosen is None and np.array_equal(mono,x.mean(axis=1))
    assert np.array_equal(x,before) and not separation_cancellation(x)


@pytest.mark.parametrize('gain',[1.,.90,1.10])
def test_cancellation_uses_louder_physical_channel_only_for_rhythm(gain):
    signal=example()
    x=np.stack((signal,-gain*signal),axis=-1)
    original=x.copy()
    mono,channel=analysis_mono(x)
    assert channel==(1 if gain>1. else 0)
    assert np.array_equal(mono,x[:,channel]) and np.array_equal(x,original)
    assert separation_cancellation(x)==(gain==1.)


def test_true_silence_and_shared_dc_are_not_cancellation():
    zero=np.zeros((100,2),np.float32)
    assert analysis_mono(zero)[1] is None
    assert not separation_cancellation(zero)
    assert not separation_cancellation(np.tile(np.array([.125,-.125],np.float32),(100,1)))


def test_cancellation_brief_or_frequency_selective_is_not_implicit_channel_switch():
    v=example();other=example()[::-1]*4.
    x=np.stack((other+v,other-v),axis=1)
    mono,channel=analysis_mono(x)
    assert channel is None and np.array_equal(mono,x.mean(axis=1))


def test_cache_signatures_include_guard_for_both_rhythm_workers(tmp_path):
    import analysis_cache
    (tmp_path/'rhythm').mkdir()
    (tmp_path/'rhythm'/'final0.ckpt').write_bytes(b'model')
    expected=analysis_cache.digest(ROOT/'desktop'/'studio'/'analysis_audio.py')
    for kind in ('grid','rhythm'):
        assert model_signature(tmp_path,kind)['inputAudio']==expected


def test_repeated_calibration_keeps_channel_note():
    raw=dict(beats=[i*.5 for i in range(24)],downbeats=[i*2. for i in range(6)],analysisChannel=1)
    status=calibrate_grid(calibrate_grid(raw))['gridStatus']
    assert status.count('1 : annulation')==1 or status.count('1: stereo')==1


def test_windows_package_inventory_includes_audio_helper():
    sys.path.insert(0,str(ROOT/'tools'))
    import package_studio_windows
    assert ROOT/'desktop'/'studio'/'analysis_audio.py' in package_studio_windows.source_files()
