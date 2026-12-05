"""Analysis-only input handling. Never alters the original stereo media."""
import numpy as np


def analysis_mono(samples):
    """Match the usual downmix except on severe whole-file stereo cancellation.

    The guard intentionally does not try to repair frequency-selective
    cancellation. A single physical channel is an analysis fallback, never
    a playback or export downmix.
    """
    x = np.asarray(samples)
    if x.ndim != 2 or not x.shape[1]:
        raise ValueError("Analysis audio must be indexed by frames and channels.")
    mono = x.mean(axis=1)
    if x.shape[1] != 2 or not len(x):
        return mono, None
    # Scan in chunks without allocating a squared copy of the complete song.
    channel_power = np.zeros(2, dtype=np.float64)
    mono_power = 0.
    for i in range(0, len(x), 262144):
        a = x[i:i+262144]
        b = mono[i:i+262144]
        channel_power += np.einsum('tc,tc->c', a, a, dtype=np.float64)
        mono_power += np.einsum('t,t->', b, b, dtype=np.float64)
    average = float(np.mean(channel_power))
    if average / len(x) <= 1e-8 or not np.isfinite(average) or mono_power >= .10 * average:
        return mono, None
    index = int(np.argmax(channel_power))
    return np.ascontiguousarray(x[:, index]), index


def separation_cancellation(samples):
    """Do not confuse an audible stereo input with actual silence."""
    x = np.asarray(samples)
    if x.ndim != 2 or x.shape[1] != 2 or len(x) < 2:
        return False
    return bool(np.std(x.mean(axis=1), dtype=np.float64) < 1e-8
                and np.max(np.std(x, axis=0, dtype=np.float64)) >= 1e-7)
