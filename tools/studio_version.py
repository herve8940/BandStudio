"""Release metadata shared by standalone installers and code updates."""
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
VERSION = json.loads((ROOT / "desktop/studio/capabilities.json").read_text())["version"]


def build_info():
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    local = subprocess.run(["git", "diff", "--quiet", "--ignore-cr-at-eol", "HEAD", "--"], cwd=ROOT).returncode == 1
    return {"version": VERSION, "commit": commit, "runtime": 1, "local": local}
