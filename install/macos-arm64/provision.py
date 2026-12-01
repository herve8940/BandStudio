"""Prepare a complete user-owned ARM runtime, then switch the app atomically."""
import ctypes
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import plistlib
import shutil
import subprocess
import sys
import tempfile
import urllib.request

RESOURCES = Path(__file__).resolve().parent
SUPPORT = Path.home() / 'Library/Application Support/BandStudio'
ARCH = platform.machine()
TORCH_VERSION = '2.2.2' if ARCH == 'x86_64' else '2.5.1'
VISION_VERSION = '0.17.2' if ARCH == 'x86_64' else '0.20.1'
APPLICATION = Path.home() / 'Applications/BandStudio.app'
STEPS = ('Audio et séparation', 'Paroles et alignement', 'Rythme et éléments de batterie',
         'Accords', 'Transcription batterie', 'Structure', 'Chant, chœurs et création', 'Vérification et activation')


def step_label(index):
    if os.environ.get('BANDSTUDIO_UI_LANGUAGE') == 'en':
        return ('Audio and separation', 'Lyrics and alignment', 'Rhythm and drums', 'Chords',
                'Drum transcription', 'Song structure', 'Vocals and creation', 'Verification and activation')[index]
    return STEPS[index]


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def config(app):
    path = app / 'Contents/Resources/studio.json'
    if not app.exists():
        return {}
    return json.loads(path.read_text())


def clone(source, target):
    # Copy once into a separate directory. A failed copy is never used on retry.
    with tempfile.TemporaryDirectory(dir=target.parent) as work:
        staged = Path(work) / 'copy'
        if source.stat().st_dev == target.parent.stat().st_dev:
            run('/bin/cp', '-cR', source, staged)
        else:
            run('/usr/bin/ditto', source, staged)
        staged.rename(target)


# Probes run in the worker's own interpreter with external model access disabled.
# Existing installs, interrupted downloads and locally removed components all use this path.
BASE_PROBE = """import librosa, numpy, reportlab, qrcode, scipy, soundfile
assert Path('import-tools/ffmpeg').is_file()
"""
PROBES = [
    ('-demucs', """import demucs, numpy, torch, torchaudio
assert numpy.__version__ == '1.26.4' and torch.__version__.split('+')[0] == torch_version
assert all(checksum(Path('torch-cache/hub/checkpoints', n)) == h for n,h in models.items())
"""),
    ('-words', """import whisper, reacue_transcribe as transcription, reacue_words as words
from torchaudio.functional import forced_align
path = transcription.model_file('small')
assert path
if path.name == 'small.pt':
    assert checksum(path) == whisper._MODELS['small'].split('/')[-2]
else:
    transcription.load('small',device='cpu')
assert all(words.model_files(lang, download=False)['weights'] for lang in ('fr','en','es'))
"""),
    ('-demucs', """from beat_this.inference import Audio2Frames
import soxr
from setup_studio_models import DRUM_SHA256
from setup_studio_rhythm import SHA256
assert checksum('rhythm/final0.ckpt') == SHA256 and checksum('drumsep/49469ca8.th') == DRUM_SHA256
"""),
    ('-chords', """import librosa, scipy, reacue_chords as c
assert all((c.REPO/'cache_data'/(c.MODEL_NAME % i + '.sdict')).is_file() for i in range(c.N_MODELS))
c.load_repo()
"""),
    ('-drums', """import reacue_drums as d
assert d.weights_path().is_file()
d.load_model()
"""),
    ('-structure', """import reacue_structure as s
ckpts = s.ckpts_dir()
hashes = s._md5_table(ckpts)
assert all(s._md5(ckpts/name) == hashes[name] for name in s.CKPTS)
assert all(s._hf_repo_ok(s.STRUCT_DIR/'hf/hub'/name) for name in s.HF_REPOS)
s.load_app()
"""),
    ('-creative', """import onnxruntime
from transformers import MusicgenForConditionalGeneration
from setup_studio_creative import KARAOKE_SHA, MUSICGEN_SHA
assert checksum('creative/UVR_MDXNET_KARA_2.onnx') == KARAOKE_SHA
assert checksum('creative/musicgen-small/model.safetensors') == MUSICGEN_SHA
from transformers import AutoProcessor, MusicgenConfig
AutoProcessor.from_pretrained('creative/musicgen-small', local_files_only=True)
MusicgenConfig.from_pretrained('creative/musicgen-small', local_files_only=True)
"""),
]


def ready(engine, index, models):
    name, probe = PROBES[index]
    if index == 0 and not probe_environment(engine, '', BASE_PROBE, models):
        return False
    return probe_environment(engine, name, probe, models)


def probe_environment(engine, name, probe, models):
    python = engine / ('.venv' + name) / 'bin/python'
    if not python.is_file():
        return False
    script = """import hashlib, platform, sys
from pathlib import Path
sys.path.insert(0, 'tools')

def checksum(filename):
    with open(filename, 'rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()
"""
    try:
        result = subprocess.run([python, '-c', script + f'assert platform.machine() == {ARCH!r}\ntorch_version = {TORCH_VERSION!r}\n' + 'models = ' + repr(models) + '\n' + probe],
                                env={**os.environ, 'HF_HUB_OFFLINE':'1'}, cwd=engine,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return False
    return result.returncode == 0


def setup(engine, previous):
    uv = RESOURCES / 'bin/uv'
    base = engine / '.venv/bin/python'
    os.environ.update(PATH=str(uv.parent) + ':/usr/bin:/bin:/usr/sbin:/sbin', BANDSTUDIO_TOOL_DIR=str(uv.parent),
                      TORCH_HOME=str(engine / 'torch-cache'), REAPER_RESOURCE_PATH=str(engine / 'worker-state'),
                      REACUE_WORDS_ENGINE='auto', REACUE_WORDS_LANGS='fr,en,es', REACUE_LYRICS_MODEL='small',
                      REACUE_DRUMS_ACCEPT='yes', REACUE_STRUCTURE_ACCEPT='yes', PYTHONNOUSERSITE='1',
                      PYTORCH_ENABLE_MPS_FALLBACK='1', PYTHONUNBUFFERED='1')
    os.environ.pop('VIRTUAL_ENV', None)
    os.environ.pop('HF_HUB_OFFLINE', None)
    os.chdir(engine)
    models = json.loads((RESOURCES / 'demucs.json').read_text())
    def environment(name):
        folder = engine / name
        if not (folder / 'bin/python').is_file():
            native = engine / 'python312/bin/python3.12'
            if name == '.venv' and native.is_file():
                run(uv, 'venv', '--system-site-packages', '--python', native, folder)
            else:
                run(uv, 'venv', '--python', '3.12.15', folder)
        return folder / 'bin/python'

    def pip(python, *args):
        run(uv, 'pip', 'install', '--python', python, *args)

    def core():
        environment('.venv')
        stem_python = engine/'.venv-demucs/bin/python'
        pip(stem_python, '-r', 'requirements-stems.txt', 'torch=='+TORCH_VERSION, 'torchaudio=='+TORCH_VERSION)
        pip(base, 'numpy==1.26.4', 'scipy==1.13.1', 'librosa==0.11.0', 'numba==0.62.1', 'llvmlite==0.45.1',
            'imageio-ffmpeg==0.6.0', 'soundfile==0.13.1', 'reportlab==4.4.10', 'qrcode[pil]==8.2')
        tools = engine / 'import-tools'
        tools.mkdir(exist_ok=True)
        package = subprocess.check_output([base, '-c', 'import imageio_ffmpeg; print(imageio_ffmpeg.__file__)'], text=True).strip()
        ffmpeg, = (Path(package).parent / 'binaries').glob('ffmpeg-*')
        if not (tools / 'ffmpeg').exists():
            (tools / 'ffmpeg').symlink_to(os.path.relpath(ffmpeg, tools))
        run(tools / 'ffmpeg', '-version')
        checkpoints = engine / 'torch-cache/hub/checkpoints'
        checkpoints.mkdir(parents=True, exist_ok=True)
        for number, (name, checksum) in enumerate(models.items(), 1):
            path = checkpoints / name
            if path.is_file() and digest(path) == checksum:
                continue
            old = previous / 'torch-cache/hub/checkpoints' / name if previous else None
            if old and old.is_file() and digest(old) == checksum:
                shutil.copy2(old, path)
                continue
            url = 'https://dl.fbaipublicfiles.com/demucs/hybrid_transformer/' + name
            print(f'Téléchargement du modèle de séparation {number}/{len(models)}…', flush=True)
            temp = path.with_suffix('.part')
            with urllib.request.urlopen(url, timeout=120) as src, temp.open('wb') as out:
                shutil.copyfileobj(src, out)
            if digest(temp) != checksum:
                raise ValueError('Empreinte du modèle Demucs incorrecte : ' + name)
            temp.replace(path)

    def component(name):
        if name in ('chords', 'drums'):
            folder = engine / ('chords/model' if name == 'chords' else 'drums/ADTOF-pytorch')
            expected = list(folder.glob('cache_data/joint_chord_net_ismir_naive_v1.0_reweight(0.0,10.0)_s*.best.sdict')) if name == 'chords' else [folder / 'src/adtof_pytorch/data/adtof_frame_rnn_pytorch_weights.pth']
            if len(expected) != (5 if name == 'chords' else 1) or not all(p.is_file() for p in expected):
                (folder / '.reacue_rev').unlink(missing_ok=True)
        if name == 'words':
            cached = engine / 'words/whisper/small.pt'
            if cached.is_file() and digest(cached) != '9ecf779972d90ba49c06d968637d720dd632c55bbf19d441fb42bf17a411e794':
                cached.unlink()
        if name == 'structure':
            python = engine / '.venv-structure/bin/python'
            if not python.is_file():
                run(uv, 'venv', '--python', '3.11', python.parents[1])
            # Upstream skips every existing checkpoint, even an interrupted one.
            run(python, '-c', """import reacue_structure as s
folder = s.ckpts_dir()
table = s._md5_table(folder)
for name in s.CKPTS:
    path = folder/name
    if path.is_file() and name in table and s._md5(path) != table[name]:
        path.unlink()
""")
            # Known-compatible model serialization and the torchvision ABI.
            pip(python, 'torch=='+TORCH_VERSION, 'torchaudio=='+TORCH_VERSION, 'torchvision=='+VISION_VERSION)
        run('/bin/bash', engine / 'install' / ('install_' + name + '_mac.sh'), os.environ.get('BANDSTUDIO_UI_LANGUAGE','fr'))

    def rhythm():
        python = engine / '.venv-demucs/bin/python'
        pip(python, '-r', 'requirements-stems.txt', 'torch=='+TORCH_VERSION, 'torchaudio=='+TORCH_VERSION, 'numpy==1.26.4', 'beat-this==1.1.0',
            'rotary-embedding-torch==0.6.5', 'soxr==0.3.7', 'gdown==5.2.0')
        for name in ('rhythm', 'drumsep'):
            run(python, engine / 'tools/setup_studio_models.py', engine, name)
        run(python, '-c', 'from beat_this.inference import Audio2Frames; import soxr, demucs')

    def creative():
        python = environment('.venv-creative')
        pip(python, 'torch=='+TORCH_VERSION, 'torchaudio=='+TORCH_VERSION, 'numpy==1.26.4', 'soundfile==0.13.1',
            'transformers==4.44.2', 'sentencepiece==0.2.0', 'safetensors==0.4.5', 'onnxruntime==1.19.2' if ARCH == 'x86_64' else 'onnxruntime==1.20.1')
        run(python, engine / 'tools/setup_studio_creative.py', engine)
        run(python, '-c', 'import onnxruntime; from transformers import MusicgenForConditionalGeneration')

    # Scripts use relative model paths. The candidate's permanent path also
    # keeps Python shebangs and venv references valid after activation.
    actions = [core, lambda: component('words'), rhythm, lambda: component('chords'),
               lambda: component('drums'), lambda: component('structure'), creative]
    markers = engine / '.installer'
    markers.mkdir(exist_ok=True)
    for name in ('-demucs','-words','-chords','-drums'):
        alias = engine / ('.venv' + name)
        if not alias.exists() and not alias.is_symlink():
            alias.symlink_to('.venv')
    for i, action in enumerate(actions):
        print(f'BANDSTUDIO_STEP {i+1}/8 {step_label(i)}', flush=True)
        marker = markers / str(i)
        if ready(engine, i, models):
            print('Déjà installé et vérifié.', flush=True)
            marker.touch()
            continue
        marker.unlink(missing_ok=True)
        action()
        if not ready(engine, i, models):
            raise RuntimeError('Vérification incomplète : ' + STEPS[i])
        marker.touch()


def activate(app, candidate):
    app.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=app.parent) as tmp:
        staged = Path(tmp) / 'BandStudio.app'
        run('/usr/bin/ditto', RESOURCES / 'BandStudio.app', staged)
        # Keep the same repair assistant available from the BandStudio menu
        # after ejecting the DMG. Its nested app is the installer-free template.
        archive = staged / 'Contents/Resources/engine-installer.zip'
        run('/usr/bin/ditto', '-c', '-k', '--keepParent', RESOURCES.parents[1], archive)
        old_config = config(app)
        (staged / 'Contents/Resources/studio.json').write_text(json.dumps({'library': str(Path.home()/'Music/BandStudio'), **old_config, 'runtime': str(candidate)}))
        run('/usr/bin/codesign', '--force', '--sign', '-', staged)
        run('/usr/bin/codesign', '--verify', '--deep', '--strict', staged)
        if app.exists():
            # RENAME_SWAP keeps the existing app valid up to the instant of commit.
            backups = SUPPORT / 'PreviousVersions'
            backups.mkdir(exist_ok=True)
            clone(app, backups / ('BandStudio-' + Path(tmp).name + '.app'))
            libc = ctypes.CDLL(None, use_errno=True)
            if libc.renamex_np(os.fsencode(staged), os.fsencode(app), 2) != 0:
                raise OSError(ctypes.get_errno(), 'Impossible de remplacer BandStudio')
        else:
            staged.rename(app)


def install(app=APPLICATION):
    if platform.system() != 'Darwin' or ARCH != (RESOURCES/'architecture').read_text().strip() or os.geteuid() == 0:
        raise RuntimeError('Lance cet installeur depuis ton compte sur un Mac compatible avec ce paquet.')
    SUPPORT.mkdir(parents=True, exist_ok=True)
    with (SUPPORT / '.installer.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        source = RESOURCES / 'Engine'
        candidate = SUPPORT / ('Engine-complet-' + (RESOURCES / 'payload-id').read_text().strip())
        if app.exists():
            identifier = plistlib.loads((app/'Contents/Info.plist').read_bytes()).get('CFBundleIdentifier')
            if identifier != 'fr.bandstudio.mac':
                raise ValueError('Ce dossier contient une autre application.')
        elif app != APPLICATION:
            raise ValueError('Installation BandStudio introuvable.')
        old = config(app).get('runtime')
        if not candidate.exists():
            clone(source, candidate)
        previous = Path(old).expanduser() if old else None
        if previous and previous != candidate:
            # Only clone environments internal to a BandStudio runtime. Relative
            # Python aliases remain valid, while the current app stays usable.
            for name in ('python311','python312','.venv','.venv-demucs','.venv-words','.venv-chords','.venv-drums',
                         '.venv-creative','.venv-structure','words','drumsep','drums','structure',
                         'rhythm','creative','chords','torch-cache','import-tools'):
                source = previous / name
                if not source.is_dir() or source.is_symlink() or (candidate / name).exists():
                    continue
                if name.startswith(('.venv', 'python')):
                    binary = source / 'bin/python'
                    if not binary.exists() or subprocess.run(
                            ['lipo', binary, '-verify_arch',ARCH], capture_output=True).returncode:
                        continue
                clone(source, candidate / name)
        setup(candidate, previous)
        print('BANDSTUDIO_STEP 8/8 ' + step_label(-1), flush=True)
        for name in ('-demucs', '-words', '-chords', '-drums', '-structure', '-creative'):
            python = candidate / ('.venv' + name) / 'bin/python'
            run(python, '-c', f"import platform, torch; assert platform.machine() == {ARCH!r}")
        run(candidate / '.venv/bin/python', '-c', 'import librosa, soundfile, reportlab, qrcode')
        run(candidate / '.venv-demucs/bin/python', '-c', 'import demucs, beat_this, soundfile')
        (candidate / f'.complete-{ARCH}-v1').touch()
        executable = app/'Contents/MacOS/BandStudio'
        if executable.is_file():
            running = subprocess.run(['/usr/sbin/lsof', '-t', '-a', '-c', '/^BandStudio$/',
                                      '-u', str(os.getuid()), str(executable)], capture_output=True)
            if running.returncode != 1:
                raise RuntimeError('Quitte BandStudio, puis clique sur Reprendre.')
        intact = previous == candidate and subprocess.run(
            ['/usr/bin/codesign','--verify','--strict','--deep',app],capture_output=True).returncode == 0
        if not intact:
            activate(app, candidate)
        print('BANDSTUDIO_DONE', flush=True)


if __name__ == '__main__':
    install(Path(sys.argv[1]) if len(sys.argv) == 2 else APPLICATION)
