"""Install fixed public models. Personal audio never leaves this computer."""
import argparse
from pathlib import Path
from setup_studio_rhythm import file_digest, setup_text, verified_download
REVISION='4c8334b02c6ec4e8664a91979669a501ec497792'
MUSICGEN_SHA='1bdc99d43eb6c775967df24b65b0a9f847c0907e95664698d93b5a1c35f5090d'
KARAOKE_SHA='bf32e15105a09c0f7dddd2b67346146334d6f3ecb399ed7638eba2ab07cbf5f4'

def setup(engine):
    from huggingface_hub import snapshot_download
    folder=Path(engine)/'creative';folder.mkdir(parents=True,exist_ok=True)
    print(setup_text('MusicGen Small : modèle CC-BY-NC 4.0, usage non commercial. Calcul local après téléchargement.', 'MusicGen Small uses the CC BY-NC 4.0 license for noncommercial use. Processing runs locally after download.'),flush=True)
    weights = folder/'musicgen-small/model.safetensors'
    if weights.is_file() and file_digest(weights) != MUSICGEN_SHA:
        weights.unlink()
    snapshot_download('facebook/musicgen-small',revision=REVISION,local_dir=folder/'musicgen-small',allow_patterns=['config.json','generation_config.json','model.safetensors','preprocessor_config.json','special_tokens_map.json','spiece.model','tokenizer.json','tokenizer_config.json','README.md'])
    target=folder/'UVR_MDXNET_KARA_2.onnx'
    verified_download(target, KARAOKE_SHA, [
        'https://github.com/TRvlvr/model_repo/releases/download/all_public_uvr_models/UVR_MDXNET_KARA_2.onnx',
    ])
    (folder/'musicgen-revision.txt').write_text(REVISION+'\n')
    print(setup_text('Modèles locaux prêts.', 'Local models ready.'),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('engine');setup(p.parse_args().engine)
