"""Install the explicitly chosen local model, with pinned checkpoint hashes."""
import argparse
from pathlib import Path
import urllib.request
from setup_studio_rhythm import setup as rhythm, setup_text, verified_download

DRUM_SHA256='aefaa8543c9b9c75e22f5f32b53ab86dfe416457849af1383ff1aef83401423f'


def drums(engine):
    folder=Path(engine)/'drumsep';folder.mkdir(parents=True,exist_ok=True)
    target=folder/'49469ca8.th'
    verified_download(target, DRUM_SHA256, [
        'https://drive.usercontent.google.com/download?id=1-Dm666ScPkg8Gt2-lK3Ua0xOudWHZBGC&export=download&confirm=t',
        'https://huggingface.co/vincewin/drumsep/resolve/18ebf41/49469ca8.th',
    ])
    with urllib.request.urlopen('https://raw.githubusercontent.com/inagoy/drumsep/main/LICENSE',timeout=60) as response:
        (folder/'LICENSE').write_bytes(response.read())
    print(setup_text('DrumSep prêt : grosse caisse, caisse claire, toms, cymbales et charleston regroupés.', 'DrumSep ready: kick, snare, toms and a combined cymbals/hi-hat track.'))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('engine');p.add_argument('component',choices=['rhythm','drumsep']);a=p.parse_args()
    (rhythm if a.component=='rhythm' else drums)(a.engine)
