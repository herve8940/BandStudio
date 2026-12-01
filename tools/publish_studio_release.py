#!/usr/bin/env python3
"""Publish immutable tested binaries first, then atomically replace the main feed."""
import hashlib
import json
import os
from pathlib import Path
import subprocess

from studio_version import VERSION

def gh(*args):return subprocess.check_output(['gh',*args],text=True).strip()

def main():
    repo=os.environ['GH_REPO'];sha=os.environ['SOURCE_SHA'];dist=Path('release-assets')
    if gh('api','repos/'+repo+'/git/ref/heads/main','--jq','.object.sha')!=sha:
        print('main has advanced; publication belongs to the newer build.');return
    tag='bandstudio-'+sha[:12]
    manifests=list(dist.rglob('BandStudio-update-*.json'))
    assert len(manifests)==3,manifests
    platforms={}
    assets=[]
    for path in manifests:
        info=json.loads(path.read_text());asset=path.with_suffix('.zip')
        assert info['commit']==sha and hashlib.sha256(asset.read_bytes()).hexdigest()==info['sha256']
        platforms[info['platform']]={'url':f'https://github.com/{repo}/releases/download/{tag}/{asset.name}','sha256':info['sha256']}
        assets.append(str(asset))
    assets+=list(map(str,dist.rglob(f'BandStudio-{VERSION}-Windows-x64.zip*')))
    for name in (f'BandStudio-{VERSION}-macOS-arm64.dmg', 'BandStudio-Complet-macOS-arm64.dmg', 'BandStudio-Complet-macOS-x64.dmg', 'BandStudio-Setup.exe'):
        installer, = dist.rglob(name)
        checksum = installer.with_suffix(installer.suffix+'.sha256')
        with installer.open('rb') as package:
            assert checksum.read_text().split() == [hashlib.file_digest(package, 'sha256').hexdigest(), installer.name]
        assets.extend([str(installer), str(checksum)])
    notes=dist/'notes.md'
    notes.write_text(Path('docs/RELEASE_2026-12-01.md').read_text(encoding='utf-8')+'\n\nWindows : ouvrez BandStudio-Setup.exe. Mac Intel ou Apple Silicon (macOS 15+) : ouvrez le DMG de votre Mac puis Installer BandStudio. Sur une installation existante, la mise à jour propose le même assistant. Les modèles se téléchargent avec une fenêtre de progression.\n\nRévision : '+sha+'\n',encoding='utf-8')
    exists=subprocess.run(['gh','release','view',tag],capture_output=True).returncode==0
    if not exists:gh('release','create',tag,*assets,'--target',sha,'--title','BandStudio '+VERSION+' · '+sha[:7],'--notes-file',str(notes),'--latest=true')
    # A retried job may find a release whose first upload was interrupted.
    remote={a['name']:a for a in json.loads(gh('api','repos/'+repo+'/releases/tags/'+tag))['assets']}
    for filename in assets:
        asset=Path(filename)
        if asset.name not in remote:
            gh('release','upload',tag,filename)
        else:
            uploaded=remote[asset.name]
            assert uploaded['size']==asset.stat().st_size,'Existing asset has a different size: '+asset.name
            if uploaded.get('digest'):
                assert uploaded['digest']=='sha256:'+hashlib.sha256(asset.read_bytes()).hexdigest(),'Existing asset differs: '+asset.name
    if gh('api','repos/'+repo+'/git/ref/heads/main','--jq','.object.sha')!=sha:
        print('main advanced during upload; keeping the previous update feed.');return
    feed=dist/'update.json';feed.write_text(json.dumps({'schema':1,'runtime':1,'arm64EngineInstaller':1,'version':VERSION,'commit':sha,'platforms':platforms},indent=2))
    if subprocess.run(['gh','release','view','bandstudio-main'],capture_output=True).returncode:
        gh('release','create','bandstudio-main',str(feed),'--target',sha,'--title','BandStudio · mises à jour automatiques de main','--notes-file',str(notes),'--prerelease','--latest=false')
    else:gh('release','upload','bandstudio-main',str(feed),'--clobber')
    windows=list(map(str,dist.rglob(f'BandStudio-{VERSION}-Windows-x64.zip*')))
    gh('release','upload','bandstudio-main',*windows,'--clobber')
    gh('release','edit','bandstudio-main','--notes-file',str(notes))

if __name__=='__main__':main()
