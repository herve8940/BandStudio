"""Offline readiness checks run with each engine's own Python executable."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'tools')]
from setup_studio_rhythm import SHA256, file_digest, verified_download
from setup_studio_models import DRUM_SHA256, MODELS
from setup_studio_creative import KARAOKE_SHA, MUSICGEN_SHA


def prepare(step):
    if step == 'stems':
        # CPU checks in the legacy installer only load the two standard profiles.
        for name, checksum in MODELS.items():
            path = ROOT/'torch-cache/hub/checkpoints'/name
            path.parent.mkdir(parents=True, exist_ok=True)
            verified_download(path, checksum, ['https://dl.fbaipublicfiles.com/demucs/hybrid_transformer/'+name])
    elif step == 'words':
        path = ROOT/'words/whisper/small.pt'
        if path.is_file() and file_digest(path) != '9ecf779972d90ba49c06d968637d720dd632c55bbf19d441fb42bf17a411e794':
            path.unlink()
    elif step == 'structure':
        import reacue_structure as structure
        folder = structure.ckpts_dir()
        hashes = structure._md5_table(folder)
        for name in structure.CKPTS:
            path = folder/name
            if path.is_file() and name in hashes and structure._md5(path) != hashes[name]:
                path.unlink()
    elif step in ('chords','drums'):
        folder = ROOT/('chords/model' if step == 'chords' else 'drums/ADTOF-pytorch')
        if step == 'chords':
            present = len(list((folder/'cache_data').glob('joint_chord_net_ismir_naive_v1.0_reweight(0.0,10.0)_s*.best.sdict'))) == 5
        else:
            present = (folder/'src/adtof_pytorch/data/adtof_frame_rnn_pytorch_weights.pth').is_file()
        if not present:
            (folder/'.reacue_rev').unlink(missing_ok=True)


def check(step):
    if step == 'stems':
        import demucs.pretrained
        import torchaudio
        assert all(file_digest(ROOT/'torch-cache/hub/checkpoints'/name) == checksum for name,checksum in MODELS.items())
    elif step == 'rhythm':
        from beat_this.inference import Audio2Frames
        import soxr
        assert file_digest(ROOT/'rhythm/final0.ckpt') == SHA256
    elif step == 'drumsep':
        import demucs
        assert file_digest(ROOT/'drumsep/49469ca8.th') == DRUM_SHA256
    elif step == 'words':
        import whisper
        import reacue_transcribe as speech
        import reacue_words as words
        from torchaudio.functional import forced_align
        model = speech.model_file('small')
        assert model
        if model.name == 'small.pt':
            assert file_digest(model) == whisper._MODELS['small'].split('/')[-2]
        else:
            speech.load('small',device='cpu')
        assert all(words.model_files(lang, download=False)['weights'] for lang in ('fr','en','es'))
    elif step == 'chords':
        import reacue_chords as chords
        chords.load_repo()
        assert all((chords.REPO/'cache_data'/(chords.MODEL_NAME % i+'.sdict')).is_file() for i in range(chords.N_MODELS))
    elif step == 'drums':
        import reacue_drums
        reacue_drums.load_model()
    elif step == 'structure':
        import reacue_structure as structure
        directory = structure.ckpts_dir()
        hashes = structure._md5_table(directory)
        assert all(structure._md5(directory/name) == hashes[name] for name in structure.CKPTS)
        assert all(structure._hf_repo_ok(structure.STRUCT_DIR/'hf/hub'/name) for name in structure.HF_REPOS)
        structure.load_app()
    elif step == 'creative':
        import onnxruntime
        from transformers import AutoProcessor, MusicgenConfig, MusicgenForConditionalGeneration
        folder = ROOT/'creative/musicgen-small'
        AutoProcessor.from_pretrained(folder,local_files_only=True)
        MusicgenConfig.from_pretrained(folder,local_files_only=True)
        assert file_digest(folder/'model.safetensors') == MUSICGEN_SHA
        assert file_digest(ROOT/'creative/UVR_MDXNET_KARA_2.onnx') == KARAOKE_SHA
    else:
        raise ValueError(step)


if __name__ == '__main__':
    if sys.argv[1] == 'prepare':
        prepare(sys.argv[2])
    else:
        check(sys.argv[1])
