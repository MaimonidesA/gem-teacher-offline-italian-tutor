#!/usr/bin/env python3
"""Measure Italian narration against a prepared edition without changing the original."""
import argparse
import difflib
import itertools
import json
from pathlib import Path
import sys
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from teacher import config
from teacher.story_audio import normal, save_alignment, validate_timings
from teacher.story_recording import sha256, validate_manifest

# parseh/aligner-it, revision e2785517cb23ef5825e64fa87ca7a75546401731
MODEL = '94009e742d5fa40976eb5594e038199e3a3ca81eee21de28c9b86493e7325da5'
VOCAB = 'deee9194b91e4e4f628ff37da6226a9c9cfe564810c917ae545920458723c58e'


def measure(text, frames, vocab, duration):
    """Match runs of recognized letters even if the recognizer joins two words."""
    peaks = []
    for token, group in itertools.groupby(enumerate(frames), lambda p: p[1]):
        if token > 6:  # Skip blank, boundary and punctuation tokens in this vocabulary.
            group = list(group)
            peaks.append((normal(vocab[token]), group[0][0] / 50, (group[-1][0] + 1) / 50))
    heard = ''.join(p[0] for p in peaks)
    tokens = text.split()
    expected = [normal(token) for token in tokens]
    matcher = difflib.SequenceMatcher(None, ''.join(expected), heard, autojunk=False)
    mapping = {a + i: b + i for a, b, n in matcher.get_matching_blocks() if n >= 3 for i in range(n)}
    words, pos = [], 0
    for i, plain in enumerate(expected):
        start, pos = pos, pos + len(plain)
        hits = [mapping[j] for j in range(start, pos) if j in mapping]
        if not hits or len(hits) < len(plain) * .65 or hits[-1] - hits[0] > len(plain) + 1:
            continue
        if any(peaks[b][1] - peaks[a][2] > .5 for a, b in zip(hits, hits[1:])):
            continue
        # A peak marks a letter, not the entire sound. Adjacent words meet
        # between peaks. Cap both margins so headings and pauses remain blank.
        first, last = hits[0], hits[-1]
        onset, finish = peaks[first][1], peaks[last][2]
        left = peaks[first - 1][2] if first else 0
        right = peaks[last + 1][1] if last + 1 < len(peaks) else duration
        begin = max(0, onset - .1, (onset + left) / 2)
        end = min(duration, finish + .16, (finish + right) / 2)
        if .02 <= end - begin <= 2:
            words.append({'text': tokens[i], 'index': i, 'start': round(begin, 3), 'end': round(end, 3)})
    coverage = len(words) / max(1, sum(bool(word) for word in expected))
    if coverage < .90:
        return None
    return {'timing': 'aligned', 'timing_source': 'italian-ctc', 'duration': duration,
            'coverage': round(coverage, 3), 'words': validate_timings(text, words, duration)}


def recognize(path, session):
    import numpy as np
    with wave.open(str(path)) as clip:
        if (clip.getframerate(), clip.getsampwidth(), clip.getnchannels()) != (16000, 2, 1):
            raise ValueError('Expected the original mono 16 kHz PCM16 clips.')
        audio = np.frombuffer(clip.readframes(clip.getnframes()), dtype='<i2').astype('float32')
    # 15-second windows with 2 seconds of overlapping left/right context.
    frames = len(audio) // 320
    for a in range(0, frames, 750):
        b = min(a + 750, frames)
        left, right = max(a - 100, 0), min(b + 100, frames)
        x = audio[left * 320:right * 320 + 320]
        x = (x - x.mean()) / (x.std() + 1e-7)
        logits = session.run(None, {'input_values': x[None, :]})[0][0]
        yield from logits[a - left:b - left].argmax(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('--model-dir', type=Path, required=True, help='Local parseh/aligner-it files')
    args = parser.parse_args()
    model, vocabulary = args.model_dir / 'model.int8.onnx', args.model_dir / 'vocab.json'
    if sha256(model) != MODEL or sha256(vocabulary) != VOCAB:
        parser.error('Unexpected Italian alignment model or vocabulary.')
    vocab = {v: k for k, v in json.loads(vocabulary.read_text()).items()}
    recording = validate_manifest(args.manifest)
    sys.path.insert(0, str(config.RUNTIME / 'piper'))
    import onnxruntime as rt
    options = rt.SessionOptions()
    options.intra_op_num_threads = 4
    options.add_session_config_entry('session.intra_op.allow_spinning', '0')
    session = rt.InferenceSession(str(model), options, providers=['CPUExecutionProvider'])
    for chapter in recording.chapters.values():
        for section in chapter['sections']:
            item = recording.audio[section['id']]
            result = measure(section['text'], recognize(item['path'], session), vocab, item['timings']['duration'])
            if result:
                save_alignment(item['path'], section['text'], result)
            print(section['id'], result['coverage'] if result else 'Keeping original timing', flush=True)


if __name__ == '__main__':
    main()
