"""Optional macOS Metal inference; no torch import until a worker needs it.

CPU remains the default on Intel and other platforms. A failed MPS operation is
retried once on CPU and that model stays on CPU for the rest of the process.
"""
from __future__ import annotations

import os
import sys
import warnings


def configure():
    # PyTorch reads this at import time. Preserve an explicit user choice.
    if sys.platform == "darwin":
        os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")


def device(torch):
    """Return MPS only when the installed runtime actually supports it."""
    if sys.platform == "darwin" and os.environ.get("REACUE_DEVICE", "auto").lower() != "cpu":
        mps = getattr(getattr(torch, "backends", None), "mps", None)
        if mps is not None and mps.is_available():
            return "mps"
    return "cpu"


def is_device_error(error):
    message = str(error).lower()
    return any(term in message for term in ("mps", "metal", "out of memory", "placeholder storage",
                                             "not implemented for", "mpsgraph"))


def cpu_fallback(error):
    warnings.warn(f"Metal (MPS) unavailable for this model; retrying on CPU: {error}",
                  RuntimeWarning, stacklevel=2)
    import torch
    torch.mps.empty_cache()


def forward(model, inputs):
    """Run a float32 audio model; return CPU outputs for NumPy / CTC consumers."""
    import torch
    target = "cpu" if getattr(model, "_reacue_cpu", False) else device(torch)
    try:
        model.to(target)
        if target == "mps" and hasattr(model, "modules"):
            adapt_audio_convolutions(model)
        with torch.inference_mode():
            result = model(inputs.to(target))
    except (RuntimeError, NotImplementedError, TypeError) as error:
        if target != "mps":
            raise
        model.to("cpu")
        model._reacue_cpu = True
        cpu_fallback(error)
        with torch.inference_mode():
            result = model(inputs.to("cpu"))
    if isinstance(result, tuple):
        return tuple(x.cpu() if hasattr(x, "cpu") else x for x in result)
    return result.cpu()


def _tiled_conv1d(layer, x, block=32768):
    """Split output positions while preserving stride, dilation and both borders."""
    import torch
    import torch.nn.functional as F
    stride, = layer.stride
    dilation, = layer.dilation
    kernel = dilation * (layer.kernel_size[0] - 1) + 1
    padding = layer._reversed_padding_repeated_twice
    padded = F.pad(x, padding, mode='constant' if layer.padding_mode == 'zeros' else layer.padding_mode)
    length = (padded.shape[-1] - kernel) // stride + 1
    parts = []
    for start in range(0, length, block):
        end = min(length, start + block)
        samples = padded[..., start * stride:(end - 1) * stride + kernel].contiguous()
        parts.append(F.conv1d(samples, layer.weight, layer.bias, stride, 0, dilation, layer.groups))
    return torch.cat(parts, dim=-1)


def _tiled_transpose1d(layer, x, block=8192):
    """Overlap-add contributions without duplicating the bias at tile boundaries."""
    import torch.nn.functional as F
    stride, = layer.stride
    dilation, = layer.dilation
    padding, = layer.padding
    kernel = dilation * (layer.kernel_size[0] - 1) + 1
    length = (x.shape[-1] - 1) * stride - 2 * padding + kernel + layer.output_padding[0]
    output = x.new_zeros((*x.shape[:-2], layer.out_channels, length))
    for start in range(0, x.shape[-1], block):
        tile = x[..., start:start + block].contiguous()
        part = F.conv_transpose1d(tile, layer.weight, None, stride, 0, 0, layer.groups, dilation)
        offset = start * stride - padding
        left, right = max(0, offset), min(length, offset + part.shape[-1])
        if right > left:
            output[..., left:right] += part[..., left-offset:right-offset]
    if layer.bias is not None:
        output += layer.bias[:, None]
    return output


def adapt_audio_convolutions(model):
    """PyTorch 2.5 MPS limits individual convolution dimensions to 65,536."""
    from functools import partial
    import torch.nn as nn

    if getattr(model, '_reacue_tiled_convolutions', False):
        return

    def forward(original, tiled, layer, x):
        try:
            return original(x)
        except NotImplementedError as error:
            if x.device.type != 'mps' or 'Output channels > 65536' not in str(error):
                raise
        return tiled(layer, x)

    for layer in model.modules():
        if isinstance(layer, (nn.Conv1d, nn.ConvTranspose1d)):
            tiled = _tiled_conv1d if isinstance(layer, nn.Conv1d) else _tiled_transpose1d
            layer.forward = partial(forward, layer.forward, tiled, layer)
    model._reacue_tiled_convolutions = True
