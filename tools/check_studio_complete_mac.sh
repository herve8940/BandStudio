#!/bin/bash
# Exercise the same resources, uv invocation and activation as the graphical installer.
set -euo pipefail
arch="$(uname -m)"
[[ -n "${RUNNER_TEMP:-}" ]]
image="$1"
work="$(mktemp -d "$RUNNER_TEMP/complete.XXXXXX")"
mount="$work/volume"
mkdir -p "$mount"
hdiutil attach -readonly -nobrowse -mountpoint "$mount" "$image"
trap 'hdiutil detach "$mount"' EXIT
installer="$mount/Installer BandStudio.app"
resources="$installer/Contents/Resources"
codesign --verify --deep --strict "$installer"
export HOME="$work/account"
export UV_PYTHON_INSTALL_DIR="$HOME/Library/Application Support/BandStudio/Python-$arch"
export UV_NATIVE_TLS=true UV_NO_CONFIG=1
mkdir -p "$HOME/Music/BandStudio"
cd "$HOME"
echo 'existing library' > "$HOME/Music/BandStudio/existing-song"
bootstrap=("$resources/bin/uv" run --no-project --isolated --managed-python --python 3.12.15 -- python -I -u "$resources/provision.py")
"${bootstrap[@]}"
installed="$HOME/Applications/BandStudio.app"
engine="$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["runtime"])' "$installed/Contents/Resources/studio.json")"
codesign --verify --strict --deep "$installed"
[[ -f "$engine/.complete-$arch-v1" ]]
/usr/bin/ditto -x -k "$installed/Contents/Resources/engine-installer.zip" "$work/repair"
/usr/bin/codesign --verify --deep --strict "$work/repair/Installer BandStudio.app"
"$engine/.venv-demucs/bin/python" -c 'import torch; print("PyTorch", torch.__version__, "MPS available", torch.backends.mps.is_available())'
# Exercise the real update transaction, preserving a non-default library.
python3 - "$installed/Contents/Resources/studio.json" "$work/custom library" <<'PY'
import json,sys
from pathlib import Path
config,library = map(Path,sys.argv[1:])
library.mkdir()
(library/'setlists.json').write_text('[]')
legacy = library.parent/'existing-runtime'
# Move the working runtime aside to exercise discovery and APFS reuse of an
# existing engine, without leaving the new install's completion state in place.
Path(json.loads(config.read_text())['runtime']).rename(legacy)
# Reproduce the missing lyrics executable from 1.1.0 with its models still installed.
(legacy/'.venv-words').unlink()
import platform
(legacy/f'.complete-{platform.machine()}-v1').unlink()
config.write_text(json.dumps(dict(json.loads(config.read_text()),runtime=str(legacy),library=str(library))))
PY
UV_OFFLINE=true /usr/bin/sandbox-exec -p '(version 1) (allow default) (deny network-outbound (remote ip "*:*"))' "$work/existing-runtime/.venv/bin/python" -I -u "$resources/provision.py" "$installed" | tee "$work/upgrade.log"
[[ "$(grep -c 'Déjà installé et vérifié.' "$work/upgrade.log")" -eq 7 ]]
"$engine/.venv-words/bin/python" -c 'import whisper, torch'
test "$(cat "$HOME/Music/BandStudio/existing-song")" = "existing library"
test "$(cat "$work/custom library/setlists.json")" = "[]"
python3 - "$installed/Contents/Resources/studio.json" "$work/custom library" <<'PY'
import json,sys
assert json.load(open(sys.argv[1]))['library'] == sys.argv[2]
PY
"$installed/Contents/MacOS/BandStudio" --self-test "$work/audio"

# Run the installed engines from the updated app's runtime against local fixtures.
cd "$work"
export BANDSTUDIO_TRACE_GPU=1
"$engine/import-tools/ffmpeg" -v error -f lavfi -i 'sine=frequency=220:duration=4' -ar 44100 sample.wav
printf '%s\n' '{"_root":".","tracks":[]}' > sample.json
offline=(/usr/bin/sandbox-exec -p '(version 1) (allow default) (deny network-outbound (remote ip "*:*"))')
for job in smartgrid drumsep vocalsplit generate; do
    envname=demucs
    if [[ "$job" == vocalsplit || "$job" == generate ]]; then envname=creative; fi
    mkdir "$job"
    "${offline[@]}" "$engine/.venv-$envname/bin/python" "$engine/worker.py" "$job" --quality fast \
        --engine "$engine" --project sample.json --input sample.wav --output "$job/result.json" \
        --options '{"prompt":"drum beat","duration":2}'
done
grep -E 'analysis\.(compute|fallback) ' "$HOME/Library/Logs/BandStudio/application.log"
"$engine/.venv/bin/python" - <<'PYTEST'
import json
from pathlib import Path
import numpy as np
import soundfile as sf
for job, count in [('drumsep', 4), ('vocalsplit', 2), ('generate', 1)]:
    result = json.loads((Path(job)/'result.json').read_text())
    assert len(result['tracks']) == count, (job, result)
    for track in result['tracks']:
        audio, rate = sf.read(track['path'])
        assert rate > 0 and len(audio) >= rate and np.isfinite(audio).all(), (job, track)
grid = json.loads(Path('smartgrid/result.json').read_text())
assert isinstance(grid['beats'], list) and isinstance(grid['downbeats'], list)
assert all(0 <= beat < 4 for beat in grid['beats'])
assert np.isfinite(grid['bpm']) and grid['gridStatus'] and isinstance(grid['gridReviewRequired'], bool)
PYTEST
