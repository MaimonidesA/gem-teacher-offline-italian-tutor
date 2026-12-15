#!/usr/bin/env python3
"""Install Giorgio for offline Italian book narration with Piper word timing."""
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
    argparse.ArgumentParser(description=__doc__).parse_args()
    runtime = Path(os.environ.get('PARLIAMO_RUNTIME', Path(__file__).resolve().parents[1] / 'runtime'))
    install(runtime / 'voices')
    print('Giorgio is ready for offline narration.')
