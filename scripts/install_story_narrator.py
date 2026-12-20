#!/usr/bin/env python3
"""Install a local Italian narrator with word timing for Story Time."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
import urllib.request

REPOSITORY = 'https://huggingface.co/kirys79/piper_italiano'
REVISION = '37020d3892ae230be3b8da27cec260459ecb0594'
VOICE = 'Giorgio/giorgio-epoch%3D5028-step%3D1098436'
FILES = {
    'it-giorgio.onnx': (VOICE + '.onnx', '6bfc837a53dd420a7d10e6d237eee2d7d276ee5cb3bf521bfa2b2446d0ff1dc9'),
    'it-giorgio.onnx.json': (VOICE + '.json', '3cdc6f20d2bb287c3bcf33e5b88340810e53908ab507b54a78abecffff8e1aac'),
    'it-giorgio-MODEL_CARD.md': ('README.md', '2ef9ca3eaf3e94122f25d76bdd767a7e8c504c5eca231a705a14bb17e4afc040'),
}
ALIGNED_SHA256 = '5381c453c000c422b2c502ad4509d3978c7e546dd3697a0230c9323f0d8138f2'
KOKORO = 'https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX'
KOKORO_REVISION = '1939ad2a8e416c0acfeecc08a694d14ef25f2231'
NICOLA_FILES = {
    'model.onnx': ('onnx/model.onnx', '8fbea51ea711f2af382e88c833d9e288c6dc82ce5e98421ea61c058ce21a34cb'),
    'im_nicola.bin': ('voices/im_nicola.bin', 'bc578e510d52a96d6940d46f12e96d7b3df00905dbea075113226d100e6e1ab0'),
    'if_sara.bin': ('voices/if_sara.bin', '409b69248798fcdc2542330c76953d230710f19b057e59cb82fdc3c4cf71265c'),
    'tokenizer.json': ('tokenizer.json', '77a02c8e164413299b4b4c403b14f8e0e1c1b727db4d46a09d6327b861060a34'),
}


def install_nicola(folder, local=None):
    """Verify the Italian model and styles before publishing them."""
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        for name, (remote, digest) in NICOLA_FILES.items():
            path = folder / name
            if path.is_file():
                with path.open('rb') as current:
                    check = hashlib.sha256()
                    for chunk in iter(lambda: current.read(1024 * 1024), b''):
                        check.update(chunk)
                if check.hexdigest() == digest:
                    continue
            print(f'Preparing {name}…', flush=True)
            source = ((local / name).open('rb') if local else
                      urllib.request.urlopen(f'{KOKORO}/resolve/{KOKORO_REVISION}/{remote}', timeout=120))
            check = hashlib.sha256()
            with source, (Path(temp) / name).open('wb') as output:
                for chunk in iter(lambda: source.read(1024 * 1024), b''):
                    output.write(chunk)
                    check.update(chunk)
            if check.hexdigest() != digest:
                raise ValueError(f'Checksum mismatch for {name}. No files installed.')
        for name in ('tokenizer.json', 'im_nicola.bin', 'if_sara.bin', 'model.onnx'):
            staged = Path(temp) / name
            if staged.exists():
                staged.replace(folder / name)


def with_durations(model):
    """Apply Piper's patch_voice_with_alignment output for this exact ONNX file.

    Both digests are pinned. The 18-byte GraphProto.output exposes the existing
    Ceil tensor, adding its length to the graph's encoded size. No weights
    change. This avoids installing a separate ONNX editor on each machine.
    """
    if hashlib.sha256(model).hexdigest() != FILES['it-giorgio.onnx'][1]:
        raise ValueError('Unexpected Giorgio model version.')
    output = b'\x62\x10\x0a\x0e/Ceil_output_0'
    patched = bytearray(model)
    patched[20] += len(output)
    patched[-4:-4] = output
    if hashlib.sha256(patched).hexdigest() != ALIGNED_SHA256:
        raise ValueError('Failed to expose the verified Piper duration output.')
    return patched


def install(folder):
    folder.mkdir(parents=True, exist_ok=True)
    expected = {name: digest for name, (_, digest) in FILES.items()}
    expected['it-giorgio.onnx'] = ALIGNED_SHA256
    if all((folder / name).is_file() and hashlib.sha256((folder / name).read_bytes()).hexdigest() == digest
           for name, digest in expected.items()):
        return
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        for name, (remote, digest) in FILES.items():
            print(f'Downloading {name}…', flush=True)
            with urllib.request.urlopen(f'{REPOSITORY}/resolve/{REVISION}/{remote}', timeout=90) as response:
                data = response.read(64_000_000)
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(f'Checksum mismatch for {name}. No files installed.')
            (Path(temp) / name).write_bytes(with_durations(data) if name.endswith('.onnx') else data)
        metadata = {'author': 'kirys79', 'license': 'CC-BY-4.0', 'repository': REPOSITORY, 'revision': REVISION,
                    'modification': 'Expose existing /Ceil_output_0 for Piper phoneme timing', 'sha256': expected}
        (Path(temp) / 'it-giorgio-source.json').write_text(json.dumps(metadata, indent=2))
        for name in ('it-giorgio-MODEL_CARD.md', 'it-giorgio-source.json', 'it-giorgio.onnx.json', 'it-giorgio.onnx'):
            (Path(temp) / name).replace(folder / name)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--voice', choices=('nicola', 'giorgio'), default='giorgio')
    args = parser.parse_args()
    runtime = Path(os.environ.get('PARLIAMO_RUNTIME', Path(__file__).resolve().parents[1] / 'runtime'))
    if args.voice == 'nicola':
        install_nicola(runtime / 'voices/nicola')
    else:
        install(runtime / 'voices')
    print(f'{args.voice.title()} is ready for offline narration.')
