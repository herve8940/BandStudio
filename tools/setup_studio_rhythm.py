"""Download the MIT-licensed Beat This checkpoint; all inference stays offline."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import urllib.request

URL='https://cloud.cp.jku.at/public.php/dav/files/7ik4RrBKTS273gp/final0.ckpt'
SHA256='8c328b45f59d8dd3dff219253ff6a8d6482be57d0133a29140e2febbf8eb8331'


def setup_text(french, english):
    return english if os.environ.get("BANDSTUDIO_UI_LANGUAGE") == "en" else french


def file_digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def verified_download(target, checksum, urls):
    if target.is_file() and file_digest(target) == checksum:
        return
    part = target.with_suffix('.part')
    for i, url in enumerate(urls):
        try:
            with urllib.request.urlopen(url, timeout=120) as src, part.open('wb') as out:
                shutil.copyfileobj(src, out)
            if file_digest(part) != checksum:
                raise ValueError(setup_text('Empreinte du modèle incorrecte.', 'Model checksum mismatch.'))
            part.replace(target)
            return
        except (OSError, ValueError):
            if i == len(urls) - 1:
                raise
        finally:
            part.unlink(missing_ok=True)


def setup(engine):
    folder=Path(engine)/'rhythm';folder.mkdir(parents=True,exist_ok=True)
    target=folder/'final0.ckpt'
    verified_download(target, SHA256, [URL])
    with urllib.request.urlopen('https://raw.githubusercontent.com/CPJKU/beat_this/v1.1.0/LICENSE',timeout=60) as response:
        (folder/'LICENSE').write_bytes(response.read())
    print('Beat This final0',target.stat().st_size,'bytes',SHA256)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('engine');setup(p.parse_args().engine)
