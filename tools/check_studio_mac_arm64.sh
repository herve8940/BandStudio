#!/bin/bash
# Install as the current user on a fresh Apple Silicon runner. Never replace a working studio.
set -euo pipefail
image="${1:?expected a BandStudio .dmg}"
app="$HOME/Applications/BandStudio.app"
engine="$HOME/Library/Application Support/BandStudio/Engine-arm64"
[[ "$(uname -m)" == arm64 && ! -e "$app" && ! -e "$engine" ]]
work="$(mktemp -d)"
mount="$work/volume"
mkdir "$mount"
hdiutil attach -readonly -nobrowse -mountpoint "$mount" "$image"
trap 'hdiutil detach "$mount"' EXIT
/usr/sbin/installer -pkg "$mount/Installer BandStudio.pkg" -target CurrentUserHomeDirectory
hdiutil detach "$mount"
trap - EXIT
/usr/bin/codesign --verify --strict --deep "$app"
cd "$work"
unset PYTHONHOME PYTHONPATH VIRTUAL_ENV
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
export PYTHONNOUSERSITE=1 BANDSTUDIO_TRACE_GPU=1
export NUMBA_CACHE_DIR="$work/numba-cache"
python="$engine/.venv/bin/python"
ffmpeg="$engine/import-tools/ffmpeg"
offline=(/usr/bin/sandbox-exec -p '(version 1) (allow default) (deny network-outbound (remote ip "*:*"))')
"$python" - "$app" "$engine" <<'PY'
import json, platform, sys
from pathlib import Path
import librosa, soundfile, reportlab, scipy, torch, torchaudio
app, engine = map(Path, sys.argv[1:])
config = json.loads((app / 'Contents/Resources/studio.json').read_text())
assert Path(config['runtime']).expanduser() == engine
assert platform.machine() == 'arm64' and Path(sys.prefix).resolve().is_relative_to(engine)
PY
"$ffmpeg" -v error -f lavfi -i 'sine=frequency=440:duration=4' -ar 44100 first-song.mp3
"${offline[@]}" "$app/Contents/MacOS/BandStudio" --self-test "$work/native-audio"
"${offline[@]}" "$python" "$engine/worker.py" decode --engine "$engine" --input first-song.mp3 --output "$work/decoded.json"
"${offline[@]}" "$python" "$engine/worker.py" grid --engine "$engine" --input import.wav --output "$work/grid.json"
"${offline[@]}" "$engine/.venv-demucs/bin/python" "$engine/worker.py" separate --engine "$engine" --input import.wav --output "$work/separate.json" --quality fast
"$python" - <<'PY'
import json
import numpy as np
import soundfile as sf
from pathlib import Path
import torch
result = json.loads(Path('separate.json').read_text())
print('Demucs compute', result['compute'], flush=True)
if torch.backends.mps.is_available():
    assert result['compute']['device'] == 'mps', result['compute']
tracks = result['tracks']
assert {t['role'] for t in tracks} == {'vocals', 'bass', 'drums', 'other'}
for track in tracks:
    audio, rate = sf.read(track['path'])
    assert rate == 44100 and len(audio) == 4 * rate and np.isfinite(audio).all()
assert json.loads(Path('grid.json').read_text())['duration'] > 3.9
PY
