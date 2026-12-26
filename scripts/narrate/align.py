"""Find the moment of every printed word when people read a book aloud.

    runtime/cast/venv/bin/python scripts/narrate/align.py            the official English HPMOR podcast
    runtime/cast/venv/bin/python scripts/narrate/align.py <book>     a private book whose chapters name their "recording"

A recogniser listens to each recording. Runs of recognised words tie the recording to the
page; between them the printed letters are aligned with the sound, so that words the recogniser
misheard get their time too. Announcements, music and passages that were not read stay untimed.
Writes data/narration/podcast/<episode>.json: {seconds, starts: {chapter: [1/100 s, or −1]}}, or for a private
book the same files as render.py.
"""
from difflib import SequenceMatcher
import json
import re
import subprocess
import sys

import numpy as np
import torch
import torchaudio

import editions
import listen
import render
from listen import MODELS, STEP, Listener

WINDOW, MARGIN, BATCH = 24, 2, 4         # seconds of sound per window, seconds of context, windows at once

ONES = ('zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen '
        'eighteen nineteen').split()
TENS = 'twenty thirty forty fifty sixty seventy eighty ninety'.split()


def count(n):
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10 - 2] + (ONES[n % 10] if n % 10 else '')
    for size, name in ((10 ** 6, 'million'), (1000, 'thousand'), (100, 'hundred')):
        if n >= size:
            return count(n // size) + name + (count(n % size) if n % size else '')


def english(word):
    """The letters of a printed word as the recogniser would write them."""
    word = re.sub(r'(?<=\d),(?=\d{3})', '', word.replace('’', "'"))
    word = re.sub(r'\d{1,9}', lambda m: count(int(m[0])), word).replace('&', 'and').replace('%', 'percent')
    return re.sub("[^A-Z']", '', word.upper()).strip("'")


def italian(word):
    return listen.letters(render.reading(word))


LANGUAGES = {'en': ('asr-en', english), 'it': ('asr-it', italian)}


def sound(path, rate=16000):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-ac', '1', '-ar', str(rate), '-f', 'f32le', '-'], capture_output=True, check=True)
    return np.frombuffer(raw.stdout, np.float32)


class Reader:
    def __init__(self, language):
        folder, self.letters = LANGUAGES[language]
        ear = Listener(MODELS / folder)
        self.model, self.vocab, self.blank = ear.model, ear.vocab, ear.blank
        self.names = {i: c for c, i in self.vocab.items()}

    @torch.inference_mode()
    def scores(self, wave):
        """Log-probabilities of every letter, 50 times a second."""
        rate, result = 16000, []
        step, margin = WINDOW * rate, MARGIN * rate
        padded = np.pad(wave, (margin, margin + -len(wave) % step))
        windows = [padded[at:at + step + 2 * margin] for at in range(0, len(padded) - 2 * margin, step)]
        for at in range(0, len(windows), BATCH):
            x = torch.from_numpy(np.stack(windows[at:at + BATCH])).cuda()
            x = (x - x.mean(1, keepdim=True)) / (x.std(1, keepdim=True) + 1e-5)
            y = self.model(torch.nn.functional.pad(x, (0, 80)).half()).logits.float().log_softmax(-1)
            result.append(y[:, MARGIN * 50:(MARGIN + WINDOW) * 50].flatten(0, 1).cpu())
        return torch.cat(result)[:len(wave) // 320]

    def heard(self, scores):
        """[(word, first frame, last frame)] as the recogniser understood them."""
        words, word, start, before = [], '', 0, self.blank
        for t, c in enumerate(scores.argmax(-1).tolist() + [self.vocab['|']]):
            name = self.names[c]
            if name == '|' and word:
                words.append((self.letters(word), start, last))
                word = ''
            elif len(name) == 1 and name != '|' and c != before:
                start, word, last = start if word else t, word + name, t
            before = c
        return words

    @torch.inference_mode()
    def place(self, scores, words):
        """First frame of each word when these words fill these scores, or None if they cannot."""
        target = [self.vocab[c] for word in words for c in word]
        if not target or len(scores) < 1.3 * len(target):
            return None
        path, _ = torchaudio.functional.forced_align(scores[None], torch.tensor([target]), blank=self.blank)
        first, before = [], self.blank
        for t, c in enumerate(path[0].tolist()):
            if c != self.blank and c != before:
                first.append(t)
            before = c
        at, result = 0, []
        for word in words:
            result.append(first[at])
            at += len(word)
        return result


def anchors(printed, heard):
    """Runs of at least three equal words, as (index in the text, index in what was heard, length)."""
    blocks = SequenceMatcher(None, printed, [w for w, _, _ in heard]).get_matching_blocks()
    return [(b.a, b.b, b.size) for b in blocks if b.size >= 3 and sum(len(w) for w in printed[b.a:b.a + b.size]) > 9]


def align(reader, wave, words):
    """When each word starts, in hundredths of a second, or −1."""
    plain = [(i, w) for i, w in enumerate(map(reader.letters, words)) if w]
    result, scores, printed = [-1] * len(words), reader.scores(wave), [w for _, w in plain]
    for (i, _), frame in zip(plain, frames_of(reader, scores, printed)):
        result[i] = round(100 * frame * STEP) if frame >= 0 else -1
    return result


def frames_of(reader, scores, printed):
    heard = reader.heard(scores)
    result, stretch = [-1] * len(printed), []       # stretch: [(word, frame)] fixed points without a break between them

    def settle():
        while len(stretch) > 1:
            size = next((i for i, (_, frame) in enumerate(stretch) if frame - stretch[0][1] > 1500), len(stretch) - 1)
            (a, start), (b, end) = stretch[0], stretch[size]
            for i, t in enumerate(reader.place(scores[start:end], printed[a:b]) or []):
                result[a + i] = start + t
            del stretch[:size]
        stretch.clear()

    for a, b, size in anchors(printed, heard):
        if stretch:
            word, frame = stretch[-1]
            size_of_gap, frames = sum(len(w) for w in printed[word:a]), heard[b][1] - frame
            if not 1.5 * size_of_gap - 4 <= frames <= 12 * size_of_gap + 150:
                settle()                                # something else was said, or this was not read
        stretch += [(a + i, max(0, heard[b + i][1] - 2)) for i in range(size)]
        # The end of the run's last word is a fixed point too, for the word after it.
        stretch.append((a + size, heard[b + size - 1][2] + 2))
    settle()
    return result


def podcast():
    folder, texts = editions.DATA / 'podcast', [text.split() for _, text in editions.original('en')]
    todo = [e for e in editions.episodes() if not (folder / (e['id'] + '.json')).is_file()]
    reader = Reader('en')
    for episode in todo:
        wave = sound(editions.podcast(episode))
        starts = align(reader, wave, [w for c in episode['chapters'] for w in texts[c - 1]])
        report(episode['id'], wave, starts)
        chapters = {c: [starts.pop(0) for _ in texts[c - 1]] for c in episode['chapters']}
        (folder / (episode['id'] + '.json')).write_text(json.dumps({'seconds': round(len(wave) / 16000, 2), 'starts': chapters}))


def private(book):
    reader, folder = Reader('it'), render.AUDIO / book
    folder.mkdir(parents=True, exist_ok=True)
    for chapter in editions.load(book)['chapters']:
        source, path = editions.ROOT / chapter['recording'], folder / f"{chapter['number']:03}.m4a"
        wave = sound(source)
        starts = align(reader, wave, chapter['text'].split())
        report(chapter['number'], wave, starts)
        render.encode(sound(source, 24000), path)
        path.with_suffix('.json').write_text(json.dumps({'seconds': round(len(wave) / 16000, 2), 'starts': starts}))


def report(name, wave, starts):
    print(f'{name}: {sum(s >= 0 for s in starts)} of {len(starts)} words, {len(wave) / 16000 / 60:.0f} min', flush=True)


if __name__ == '__main__':
    private(sys.argv[1]) if len(sys.argv) > 1 else podcast()
