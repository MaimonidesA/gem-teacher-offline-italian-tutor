#!/usr/bin/env python3
"""Build seekable English narration indexes on the host. No audio leaves this computer."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from hashlib import sha256
import itertools
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from teacher import config, reader_english as books
from teacher.story_audio import normal

REVISION = 'a19f851b3d42865797e410752b4c570c871e4825'
MODELS = {
    'model_fp16.onnx': '378348ee38b739cc77e77e3fb8502f0f40ed53da0dbf7401b24c25c8fafe03de',
    'model_quantized.onnx': 'cd5040c147381580ed73258143dd8e0c28e800a09e74ee42ee2b3e8cb4d760a3',
}
# The pinned English model uses 20ms CTC frames and | between words.
VOCAB = "____|etaonihsrdlumwcfgypbvk'xjqz"


def digest(path):
    h = sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def load_model(gpu):
    name = 'model_fp16.onnx' if gpu else 'model_quantized.onnx'
    path = config.RUNTIME / 'align-en' / name
    if not path.is_file() or digest(path) != MODELS[name]:
        path.parent.mkdir(parents=True, exist_ok=True)
        url = f'https://huggingface.co/Xenova/wav2vec2-base-960h/resolve/{REVISION}/onnx/{name}'
        with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
            copy = Path(tmp) / name
            with urllib.request.urlopen(url, timeout=100) as src, copy.open('wb') as out:
                for block in iter(lambda: src.read(1048576), b''):
                    out.write(block)
                    if out.tell() > 200_000_000:
                        raise ValueError('Unexpected alignment model size')
            if digest(copy) != MODELS[name]:
                raise ValueError('Unexpected English alignment model checksum')
            copy.replace(path)
    if gpu:
        import torch
        if not torch.cuda.is_available():
            raise ValueError('CUDA not available. Omit --gpu to use the portable CPU engine.')
    else:
        sys.path.insert(0, str(config.RUNTIME / 'piper'))
    import onnxruntime as rt
    options = rt.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    options.add_session_config_entry('session.intra_op.allow_spinning', '0')
    providers = [('CUDAExecutionProvider', {'gpu_mem_limit': 1800 * 1024 * 1024,
                                           'arena_extend_strategy': 'kSameAsRequested'})] if gpu else []
    session = rt.InferenceSession(str(path), sess_options=options, providers=providers + ['CPUExecutionProvider'])
    if gpu and session.get_providers()[0] != 'CUDAExecutionProvider':
        raise ValueError('Install onnxruntime-gpu matching your CUDA runtime or omit --gpu.')
    return session


def frames(session, path):
    """Use overlapping windows for context without retaining the hours of decoded audio."""
    import numpy as np
    # 320 samples per frame, 2 s of overlapping context on each side.
    steps, margin = 800, 100
    size, pad = steps * 640, margin * 640
    process = subprocess.Popen(['ffmpeg', '-nostdin', '-loglevel', 'error', '-threads', '1',
                                '-i', str(path), '-vn', '-ac', '1', '-ar', '16000', '-f', 's16le', '-'],
                               stdout=subprocess.PIPE)
    try:
        stream = process.stdout
        left = b''
        chunk = stream.read(size + pad)
        while chunk:
            data = left + chunk
            x = np.frombuffer(data, dtype='<i2').astype('float32')
            if x.size < 400:
                break
            x = (x - x.mean()) / (x.std() + 1e-7)
            logits = session.run(None, {'input_values': x[None, :]})[0][0]
            offset = len(left) // 640
            yield from logits[offset:offset + steps].argmax(1)
            left = chunk[max(0, size - pad):size]
            chunk = chunk[size:] + stream.read(size)
        if process.wait():
            raise ValueError('Cannot decode podcast file')
    finally:
        if process.poll() is None:
            process.kill()
        process.stdout.close()
        process.wait()


def recognize(tokens):
    chars, first, last = [], 0, 0
    for value, group in itertools.groupby(enumerate(tokens), key=lambda x: x[1]):
        start, _ = next(group)
        end = max((i for i, _ in group), default=start)
        if value == 4 or (chars and start - last > 32):
            if chars and normal(''.join(chars)):
                yield normal(''.join(chars)), first * 20, (last + 1) * 20
            chars.clear()
        if value > 4:
            if not chars:
                first = start
            chars.append(VOCAB[value])
            last = end
    if chars and normal(''.join(chars)):
        yield normal(''.join(chars)), first * 20, (last + 1) * 20


def align(words, heard):
    """Anchor genuine runs of matching words, including parts of split chapters.

    Do not distribute printed words across credits, music or a different reading.
    Adjacent anchors permit isolated exact words, never estimated timestamps.
    """
    source = [w[0] for w in words]
    spoken = [w[0] for w in heard]
    anchors = [b for b in SequenceMatcher(None, source, spoken).get_matching_blocks() if b.size >= 4]
    pairs = []
    previous = None
    for block in anchors:
        if previous:
            a = previous.a + previous.size
            b = previous.b + previous.size
            if 0 < block.a - a <= 35 and 0 < block.b - b <= 35:
                nearby = SequenceMatcher(None, source[a:block.a], spoken[b:block.b], autojunk=False)
                for x, y, count in nearby.get_matching_blocks():
                    pairs.extend((a + x + i, b + y + i) for i in range(count))
        pairs.extend((block.a + i, block.b + i) for i in range(block.size))
        previous = block
    marks = []
    for i, j in pairs:
        _, begin, end = heard[j]
        prev = heard[j - 1][2] if j else 0
        following = heard[j + 1][1] if j + 1 < len(heard) else end
        start = max(begin - 100, (begin + prev) // 2, 0)
        stop = min(end + 140, (end + following) // 2)
        if 20 <= stop - start <= 2600:
            marks.append([start, stop, *words[i][1:]])
    return marks


def chapter_words(episode):
    for book in books.list_books():
        for item in book['chapters']:
            n = item['original_number']
            if n not in episode['chapters']:
                continue
            chapter = books.get_chapter(book['id'], item['number'])
            for page, section in enumerate(chapter['sections']):
                for index, word in enumerate(section['text'].split()):
                    if plain := normal(word):
                        yield plain, n, page, index


def prepare(session, ep, path):
    words = list(chapter_words(ep))
    target = path.with_suffix('.json')
    audio_hash = digest(path)
    text_hash = sha256(json.dumps(words).encode()).hexdigest()
    if target.is_file():
        old = json.loads(target.read_text())
        if (old.get('version') == 1 and old.get('id') == ep['id'] and old.get('size') == path.stat().st_size
                and old.get('audio') == audio_hash and old.get('text') == text_hash):
            print('Already checked', ep['id'], flush=True)
            return
    heard = list(recognize(frames(session, path)))
    marks = align(words, heard)
    if len(marks) < 20:
        marks = []
    payload = {'id': ep['id'], 'version': 1, 'size': path.stat().st_size, 'audio': audio_hash,
               'text': text_hash, 'marks': marks}
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        staged = Path(tmp) / 'timing.json'
        staged.write_text(json.dumps(payload, separators=(',', ':')))
        staged.replace(target)
    print(f"{ep['id']}  {len(marks)} matched / {len(heard)} heard / {len(words)} in chapter(s)", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gpu', action='store_true', help='Use locally installed torch with CUDA and onnxruntime-gpu')
    parser.add_argument('--download', action='store_true', help='Fetch missing episodes from the publisher')
    parser.add_argument('episodes', nargs='*', help='Episode IDs (default: all available)')
    args = parser.parse_args()
    episodes = {e['id']: e for e in books.list_episodes()}
    if not books.list_books():
        parser.error('Install the English books first.')
    if set(args.episodes) - episodes.keys():
        parser.error('Unknown episode')
    selected = [episodes[key] for key in args.episodes or episodes
                if args.download or books.audio_path(key).is_file()]
    if not selected:
        parser.error('No recordings found. Use --download to retrieve episodes.')
    session = load_model(args.gpu)
    failed = []
    def fetch(item):
        return books.fetch_episode(item['id']) if args.download else books.audio_path(item['id'])
    with ThreadPoolExecutor(max_workers=1) as worker:
        task = worker.submit(fetch, selected[0])
        for i, ep in enumerate(selected):
            started = time.monotonic()
            current = task
            if i + 1 < len(selected):
                task = worker.submit(fetch, selected[i + 1])
            try:
                prepare(session, ep, current.result())
                print(f"{i+1}/{len(selected)} in {time.monotonic()-started:.1f}s", flush=True)
            except Exception as exc:
                failed.append(ep['id'])
                print(f"Skipped {ep['id']}: {exc}", flush=True)
    if failed:
        parser.exit(1, 'Retry episodes ' + ' '.join(failed) + '\n')


if __name__ == '__main__':
    main()
