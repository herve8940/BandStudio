#!/usr/bin/env python3
"""Install/update the native app using staged files and a preserved previous version."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import uuid

from studio_export_resources import export_resources

ROOT=Path(__file__).resolve().parents[1]
BUILD=ROOT/'desktop-build/standalone'
from studio_version import VERSION


def copy(source,target):
    subprocess.run(['cp','-cR',str(source),str(target)],check=True)


def install(update=False):
    home=Path.home();applications=home/'Applications';support=home/'Library/Application Support/BandStudio';library=home/'Music/BandStudio'
    app=applications/'BandStudio.app';source=BUILD/'BandStudio.app'
    if app.exists() and not update:raise SystemExit('BandStudio est déjà installé. Utilise --update pour conserver une sauvegarde et mettre à jour.')
    subprocess.run(['codesign','--verify','--deep','--strict',str(source)],check=True)
    if not (BUILD/'Engine/.studio-owned').is_file():raise SystemExit('Le moteur indépendant doit être préparé avant l’installation.')
    ident=uuid.uuid4().hex[:10]
    engine=support/('Engine-'+VERSION+'-'+ident)
    engine_stage=support/('.Engine-install-'+ident);stage=applications/('.BandStudio-install-'+ident+'.app')
    engine_source=BUILD/'Engine'
    if update and (app/'Contents/Resources/studio.json').is_file():
        config=json.loads((app/'Contents/Resources/studio.json').read_text())
        library=Path(config.get('library',library))
        installed=Path(config['runtime']).expanduser()
        if (installed/'.studio-owned').is_file():engine_source=installed
    for folder in (applications,support,library):folder.mkdir(parents=True,exist_ok=True)
    copy(engine_source,engine_stage)
    # Preserve optional environments and downloaded models, then refresh program code.
    for code in (BUILD/'Engine').glob('*.py'):shutil.copy2(code,engine_stage/code.name)
    (engine_stage / 'lyric_monitor.py').unlink(missing_ok=True)
    for _, relative in export_resources():
        if '/' in relative:
            destination=engine_stage/relative
            destination.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(BUILD/'Engine'/relative,destination)
    # Queue projects share the portable document model, including on existing Mac runtimes.
    (engine_stage/'windows').mkdir(exist_ok=True)
    for name in ('__init__.py','project.py'):
        shutil.copy2(BUILD/'Engine/windows'/name,engine_stage/'windows'/name)
    if (BUILD/'Engine/build.json').is_file():shutil.copy2(BUILD/'Engine/build.json',engine_stage/'build.json')
    for name in ('.venv','.venv-demucs','.venv-structure','.venv-words','.venv-chords','.venv-drums','.venv-creative'):
        environment=engine_stage/name
        # A local installation can deliberately reuse another runtime's environment.
        if not environment.is_dir() or not (environment/'pyvenv.cfg').resolve().is_relative_to(engine_stage.resolve()):continue
        version='3.11' if name=='.venv-structure' else '3.12';base=engine/('python'+version.replace('.',''))
        (engine_stage/name/'pyvenv.cfg').write_text(f'home = {base}/bin\ninclude-system-site-packages = false\nversion = {version}\n')
    os.rename(engine_stage,engine)
    copy(source,stage)
    (stage/'Contents/Resources/studio.json').write_text(json.dumps({'runtime':str(engine),'library':str(library)}))
    subprocess.run(['codesign','--force','--sign','-',str(stage)],check=True)
    subprocess.run(['codesign','--verify','--deep','--strict',str(stage)],check=True)
    backup=None
    if app.exists():
        previous=support/'PreviousVersions';previous.mkdir(exist_ok=True)
        backup=previous/('BandStudio-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'.app')
        os.rename(app,backup)
    try:os.rename(stage,app)
    except BaseException:
        if backup and not app.exists():os.rename(backup,app)
        raise
    # Never replace a user's project while updating the program.
    if not update:
        for project in (BUILD/'Projects').glob('*.bandstudio'):
            dest=library/project.name
            if not dest.exists():copy(project,dest)
    record=dict(app=str(app),engine=str(engine),library=str(library),version=VERSION,previousApp=str(backup) if backup else None)
    temp=support/'installation.json.tmp';temp.write_text(json.dumps(record,indent=2));os.replace(temp,support/'installation.json')
    print(json.dumps(record,ensure_ascii=False))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--update',action='store_true');a=p.parse_args();install(a.update)
