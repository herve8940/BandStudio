#!/bin/bash
# Exercise the same resources, uv invocation and activation as the graphical installer.
set -euo pipefail
[[ "$(uname -m)" == arm64 && -n "${RUNNER_TEMP:-}" ]]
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
export UV_PYTHON_INSTALL_DIR="$HOME/Library/Application Support/BandStudio/Python-arm64"
export UV_NATIVE_TLS=true UV_NO_CONFIG=1
mkdir -p "$HOME/Music/BandStudio"
cd "$HOME"
echo 'existing library' > "$HOME/Music/BandStudio/existing-song"
bootstrap=("$resources/bin/uv" run --no-project --isolated --managed-python --python 3.12.15 -- python -I -u "$resources/provision.py")
"${bootstrap[@]}"
installed="$HOME/Applications/BandStudio.app"
engine="$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["runtime"])' "$installed/Contents/Resources/studio.json")"
codesign --verify --strict --deep "$installed"
[[ -f "$engine/.complete-arm64-v1" ]]
/usr/bin/ditto -x -k "$installed/Contents/Resources/engine-installer.zip" "$work/repair"
/usr/bin/codesign --verify --deep --strict "$work/repair/Installer BandStudio.app"
"$engine/.venv/bin/python" -c 'import torch; print("ARM PyTorch", torch.__version__, "MPS available", torch.backends.mps.is_available())'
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
config.write_text(json.dumps(dict(json.loads(config.read_text()),runtime=str(legacy),library=str(library))))
PY
UV_OFFLINE=true /usr/bin/sandbox-exec -p '(version 1) (allow default) (deny network-outbound (remote ip "*:*"))' "${bootstrap[@]}"
test "$(cat "$HOME/Music/BandStudio/existing-song")" = "existing library"
test "$(cat "$work/custom library/setlists.json")" = "[]"
python3 - "$installed/Contents/Resources/studio.json" "$work/custom library" <<'PY'
import json,sys
assert json.load(open(sys.argv[1]))['library'] == sys.argv[2]
PY
"$installed/Contents/MacOS/BandStudio" --self-test "$work/audio"
