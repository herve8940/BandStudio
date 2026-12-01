"""Install the explicitly chosen local model, with pinned checkpoint hashes."""
import argparse
from pathlib import Path
import urllib.request
from setup_studio_rhythm import setup as rhythm, setup_text, verified_download

MODELS = {
    '955717e8-8726e21a.th': '8726e21a993978c7ba086d3872e7608d7d5bfca646ca4aca459ffda844faa8b4',
    '5c90dfd2-34c22ccb.th': '34c22ccb381c6f9fdbf324f04e1e2fe21aaaf293f5ded163a162697ff9a02ddd',
    '04573f0d-f3cf25b2.th': 'f3cf25b222c4eed7cd49dd8b2c9597d50c18bd154090f7b919cfa5f93cf22c49',
    '92cfc3b6-ef3bcb9c.th': 'ef3bcb9c8b40d14ae5d51b6db2587339cc12c6b77c0be151ce6d69002e087bf2',
    'd12395a8-e57c48e6.th': 'e57c48e6b0e38af4f7118d7bd08c49f0a0c0edf7d09143bdd902ea0d237303e6',
    'f7e0c4bc-ba3fe64a.th': 'ba3fe64ae8ef66ac9a4857222ce48efbdc5eb3ad375cb79dd13debee5aaa4066',
}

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
