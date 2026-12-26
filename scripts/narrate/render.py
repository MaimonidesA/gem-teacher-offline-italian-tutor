"""Record the full-cast audiobook of a book, with the time of every word.

    runtime/cast/venv/bin/python scripts/narrate/render.py hpmor-1 [hpmor-2 ...]

Needs the voices (voices.py) and the cast (cast.py). Every clip is transcribed back; clips that
do not say their text are spoken again. Finished chapters in data/narration/audio are kept.
"""
import json
import re
import subprocess
import sys
import time

import numpy as np

import cast
import editions

AUDIO, RATE = editions.DATA / 'audio', 24000
PAUSE_FILE = editions.DATA / 'pause'       # create it to free the GPU after the current batch
LONG, TOO_LONG, WINDOW = 230, 360, 1500
LOUDNESS = 10 ** (-20 / 20)

UNITS = ('zero uno due tre quattro cinque sei sette otto nove dieci undici dodici tredici quattordici quindici sedici '
         'diciassette diciotto diciannove').split()
TENS = 'venti trenta quaranta cinquanta sessanta settanta ottanta novanta'.split()
SIGNS = {'=': 'uguale', '+': 'più', '×': 'per', '&': 'e', '%': 'per cento', '#': 'numero', '$': 'dollari', '°': 'gradi'}
SHORT = 'po be mo di fa va sta da to vabbe'.split()      # words cut short by an apostrophe


def count(n):
    """An Italian cardinal number in words."""
    if n < 20:
        return UNITS[n]
    if n < 100:
        ten, one = TENS[n // 10 - 2], n % 10
        return ten if not one else (ten[:-1] if one in (1, 8) else ten) + ('tré' if one == 3 else UNITS[one])
    if n < 1000:
        hundred, rest = ('' if n < 200 else UNITS[n // 100]) + 'cento', count(n % 100) if n % 100 else ''
        return (hundred[:-1] if rest.startswith('ott') else hundred) + rest
    for size, single, many in ((10 ** 9, 'un miliardo', ' miliardi'), (10 ** 6, 'un milione', ' milioni'), (1000, 'mille', 'mila')):
        if n >= size:
            head = single if n < 2 * size else count(n // size) + many
            return head + ((' ' if size > 1000 else '') + count(n % size) if n % size else '')


def number(m):
    whole, rest = m[1].replace('.', ''), m[2]
    if len(whole) > 1 and whole[0] == '0' or len(whole) > 12:
        return ' ' + ' '.join(UNITS[int(d)] for d in whole + re.sub(r'\D', '', rest or '')) + ' '
    whole = count(int(whole))
    if rest and rest[0] == ':' and len(rest) == 3:
        rest = ' e ' + count(int(rest[1:]))
    elif rest:
        rest = ' virgola ' + (count(int(rest[1:])) if len(rest) < 4 and rest[1] != '0' else ' '.join(UNITS[int(d)] for d in rest[1:]))
    return f' {whole}{rest or ""} '


def reading(token):
    """How one printed word is said: numbers and signs in words, no quotation marks."""
    word = re.sub('[«»“”"*_\\[\\]()]', '', token).replace('’', "'")
    if m := re.fullmatch(r"([^\w']*)['‘]?(.*?\w)'([^\w']*)'?", word):    # a closing quote, or l’, un’, po’
        word = m[1] + m[2] + ("'" if m[2][-1] not in 'aeiouàèéìòù0123456789' or m[2].lower() in SHORT else '') + m[3]
    word = re.sub("^['‘]|(?<=[.,!?…])'", '', word)
    word = re.sub(r'(\d{1,3}(?:\.\d{3})+(?!\d)|\d+)([.,:]\d+)?', number, word)
    word = re.sub('[' + re.escape(''.join(SIGNS)) + ']', lambda m: f' {SIGNS[m[0]]} ', word)
    if len(re.sub(r'\W', '', word)) > 1 and word.isupper() and not re.fullmatch(r'\W*[IVXLC]+\W*', word):
        word = word.lower()
    return re.sub(r'\s+([.,;:!?…])', r'\1', re.sub(r'\s*[–—/]+\s*', ' ', word)).strip()


def script(book, text, voices):
    """Split a chapter into clips: voice, words (index and reading) and the silence after them."""
    clips, index = [], 0
    for paragraph in cast.words(book, text, voices):
        words = [(index + i, printed, reading(printed), voice) for i, (printed, voice) in enumerate(paragraph)]
        index += len(words)
        if not any(c.isalnum() for printed, _ in paragraph for c in printed):
            if clips:
                clips[-1]['rest'] = 1.5                     # a break between scenes
            continue
        start, size = 0, 0
        for i, (_, printed, said, voice) in enumerate(words):
            size += len(said) + 1
            following = words[i + 1][3] if i + 1 < len(words) else None
            if following != voice:
                rest = .62 if following is None else .16
            elif re.search(r'[.!?…][»”’)"]*$', printed) and following and (
                    size + len(' '.join(w[2] for w in words[i + 1:i + 30]).split('. ')[0]) > LONG):
                rest = .34
            elif size > TOO_LONG and i + 4 < len(words) and (re.search(r'[,;:–][»”’)"]*$', printed)
                                                             or words[i + 1][1] in ('e', 'ed', 'ma', 'che', 'poi', 'quando', 'mentre', 'se')):
                rest = .12
            else:
                continue
            part = [(w[0], w[2]) for w in words[start:i + 1]]
            if any(c.isalnum() for w in part for c in w[1]):
                clips.append({'voice': voice, 'words': part, 'rest': rest})
            elif clips:
                clips[-1]['rest'] = max(rest, clips[-1]['rest'])
            start, size = i + 1, 0
    for clip in clips:
        said = re.sub(r'\s+([.,;:!?…])', r'\1', ' '.join(w for _, w in clip['words'] if w)).strip(' ,;:')
        clip['text'] = said + ('' if said[-1] in '.!?…' else '.')
    return clips, index


def tidy(wave):
    """Trim the silence around a clip and bring speech to one loudness."""
    size = RATE // 100
    level = np.sqrt(np.square(wave[:len(wave) // size * size].reshape(-1, size)).mean(1) + 1e-12)
    loud = np.flatnonzero(level > max(level.max() * .035, .002))
    if not len(loud):
        return wave, 0.
    start, end = max(0, loud[0] - 4) * size, min(len(level), loud[-1] + 9) * size
    speech = level[level > level.max() * .1]
    gain = min(LOUDNESS / np.sqrt(np.square(speech).mean()), .97 / np.abs(wave).max())
    wave = wave[start:end] * gain
    fade = np.linspace(0, 1, size)
    wave[:size] *= fade
    wave[-size:] *= fade[::-1]
    return wave, start / RATE


def acceptable(clip, heard, wave, ended):
    letters = sum(c.isalpha() for c in clip['text'])
    pace = len(wave) / RATE / letters
    return ended and .035 < pace < (.16 if letters > 12 else .5) and heard['error'] * letters <= max(2, letters * .1)


class Studio:
    def __init__(self):
        import soundfile
        from engine import Engine
        from listen import Listener
        from voices import FOLDER, MODELS, VOICES
        self.engine, self.ear, self.voices = Engine(MODELS / 'base-1.7b'), Listener(), {}
        for name, (_, _, line) in VOICES.items():
            self.voices[name] = self.engine.voice(soundfile.read(FOLDER / (name + '.wav'), dtype='float32'), line)

    def record(self, clips):
        """Give every clip its sound and word times. Return the ones that stayed doubtful."""
        import torch
        waiting = clips
        for _ in range(4):
            again, line = [], sorted(waiting, key=lambda c: len(c['text']))
            while line:
                if PAUSE_FILE.exists():
                    raise SystemExit('Paused.')
                size = self.engine.fits(len(line[-1]['text']))
                part, line = line[-size:], line[:-size]
                part = (part * size)[:size]             # few clips: several takes of each, and the best is kept
                voices = [self.voices[c['voice']] for c in part]
                codes, ended = self.engine.codes([c['text'] for c in part], voices)
                waves = self.engine.sound(codes, voices)
                heard = self.ear.hear(waves, [[w for _, w in c['words']] for c in part])
                for clip, wave, report, whole in zip(part, waves, heard, ended):
                    good = acceptable(clip, report, wave, whole) and any(report['words'])
                    if (not good, report['error']) < (not clip.get('good'), clip.get('error', 9)):
                        clip.update(error=report['error'], heard=report['heard'], times=report['words'], good=good)
                        clip['wave'], clip['trim'] = tidy(wave)
                again += [c for c in {id(c): c for c in part}.values() if not c['good']]
                torch.cuda.empty_cache()
            waiting = again
            if not waiting:
                break
        return waiting


def assemble(clips, words):
    """One chapter's sound, and the start of each of its words in hundredths of a second."""
    sound, starts, at = [np.zeros(int(.4 * RATE), np.float32)], [-1] * words, .4
    for clip in clips:
        for (index, _), span in zip(clip['words'], clip['times']):
            if span and index >= 0:
                starts[index] = round(100 * (at + max(0, span[0] - clip['trim'])))
        silence = np.zeros(int(clip['rest'] * RATE), np.float32)
        sound += [clip['wave'], silence]
        at += (len(clip['wave']) + len(silence)) / RATE
    return np.concatenate(sound), starts


def encode(sound, path, rate=RATE):
    """Opus in an MP4 file. In an Ogg file, Android would miss the word a reader touches by up to nine seconds."""
    part = path.with_suffix('.part')            # never change a finished file: the library links to it
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(rate), '-ac', '1', '-i', '-', '-c:a', 'libopus', '-b:a', '32k',
                    '-application', 'audio', '-movflags', '+faststart', '-f', 'mp4', str(part)], input=sound.astype('<f4').tobytes(), check=True)
    part.replace(path)


def main(books):
    todo = []
    for book in books:
        voices = json.loads((cast.FOLDER / (book + '.json')).read_text())
        for chapter in editions.load(book)['chapters']:
            path = AUDIO / book / f'{chapter["number"]:03}.m4a'
            if path.with_suffix('.json').is_file():
                continue
            clips, words = script(book, chapter['text'], voices[str(chapter['number'])])
            name = [w for w in ('Capitolo', str(chapter.get('label') or chapter['number']) + '.', *chapter['title'].split())]
            heading = [(-1, reading(w)) for w in name]
            text = re.sub(r'\s+([.,;:!?…])', r'\1', ' '.join(w for _, w in heading))
            clips.insert(0, {'voice': 'narrator', 'words': heading, 'rest': 1., 'text': text + ('' if text[-1] in '.!?…' else '.')})
            todo.append((path, clips, words))
    studio, started, total = Studio() if todo else None, time.time(), 0
    while todo:
        window = [todo.pop(0)]
        while todo and sum(len(c) for _, c, _ in window) + len(todo[0][1]) <= WINDOW:
            window.append(todo.pop(0))
        doubtful = studio.record([c for _, clips, _ in window for c in clips])
        for path, clips, words in window:
            path.parent.mkdir(parents=True, exist_ok=True)
            sound, starts = assemble(clips, words)
            total += len(sound) / RATE
            encode(sound, path)
            path.with_suffix('.json').write_text(json.dumps({
                'seconds': round(len(sound) / RATE, 2), 'starts': starts, 'doubtful': [[c['voice'], c['text'], c['heard'], round(c['error'], 2)]
                                                                                     for c in clips if not c.get('good')]}, ensure_ascii=False))
            for clip in clips:
                clip.pop('wave')
        print(f'{window[-1][0].parent.name} {window[-1][0].stem}: {total / 60:.0f} min of sound, {len(doubtful)} doubtful clips, '
              f'{total / (time.time() - started):.0f}x real time, {len(todo)} chapters left', flush=True)


if __name__ == '__main__':
    main(sys.argv[1:])
