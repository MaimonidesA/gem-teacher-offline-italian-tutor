#!/usr/bin/env python3
"""Pack existing Italian narration and measured word times for the offline reader."""
import argparse
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tempfile
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from teacher import config, hpmor, reader
from teacher.speech import Speech
from teacher.story import BOOK_ID, DIGITAL_GUIDE, StoryLibrary
from teacher.story_audio import alignment_path, cached_alignment, dialogue_options, validate_timings

BOOKS = (BOOK_ID, DIGITAL_GUIDE, *hpmor.VOLUMES)
MAX_SECONDS = 45 * 60  # Bound downloads on unusually long chapters to about 22 MB.


@dataclass
class Page:
    page: int
    voice: str
    path: Path
    rate: int
    frames: int
    key: str
    words: list


def cached_page(chapter, page, section):
    """Resolve the same exact cache key used for speech, independent of profiles."""
    voices = {BOOK_ID: ('sofia',), DIGITAL_GUIDE: ('cast',)}.get(chapter['book_id'], ('cast', 'nicola', 'giorgio'))
    text = section['text']
    for voice in voices:
        try:
            path = Speech.cached_path(text, 'it', 1., voice, cache_dir=config.DATA / 'story/audio',
                                      **dialogue_options(chapter, section, voice))
        except ValueError:  # Optional voice is not installed.
            continue
        if not path.is_file():
            continue
        with wave.open(str(path)) as audio:
            rate, frames = audio.getframerate(), audio.getnframes()
            if audio.getsampwidth() != 2 or audio.getnchannels() != 1 or not frames:
                raise ValueError(f'Expected a mono 16-bit recording in {path.name}')
        timing = cached_alignment(path, text) or {}
        words = validate_timings(text, timing['words'], frames / rate) if timing.get('timing') == 'aligned' else []
        return Page(page, voice, path, rate, frames, alignment_path(path, text).stem, words)


def groups(chapter):
    pages, frames = [], 0
    for i, section in enumerate(chapter['sections']):
        page = cached_page(chapter, i, section)
        if pages and (not page or page.voice != pages[0].voice or page.rate != pages[0].rate
                      or frames + page.frames > MAX_SECONDS * page.rate):
            yield pages
            pages, frames = [], 0
        if page:
            pages.append(page)
            frames += page.frames
    if pages:
        yield pages


def pack(pages, target):
    # Encode one continuous PCM stream. Per-page MP3 padding would accumulate
    # throughout the chapter and shift every later highlight.
    command = ['ffmpeg', '-nostdin', '-loglevel', 'error', '-f', 's16le', '-ar', str(pages[0].rate),
               '-ac', '1', '-i', 'pipe:0', '-c:a', 'libmp3lame', '-b:a', '64k', '-threads', '1',
               '-write_xing', '1', str(target)]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        with encoder.stdin:
            for page in pages:
                with wave.open(str(page.path)) as audio:
                    data = audio.readframes(page.frames)
                    if len(data) != 2 * page.frames:
                        raise ValueError(f'Incomplete page {page.path.name}')
                    encoder.stdin.write(data)
        if encoder.wait():
            raise ValueError(f'Cannot encode {target.name}')


def digest(path):
    result = sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def episode(chapter, pages, folder, staging):
    first, last = pages[0].page, pages[-1].page
    voice = pages[0].voice
    number = chapter.get('original_number') or chapter['number']
    marks, offset = [], 0
    for page in pages:
        for word in page.words:
            start = round((offset / page.rate + word['start']) * 1000)
            stop = round((offset / page.rate + word['end']) * 1000)
            if start < stop:
                marks.append([start, stop, number, page.page, word['index']])
        offset += page.frames
    # New audio, timings or page boundaries get a fresh name. The current
    # manifest stays playable until the replacement has been fully written.
    key = sha256(reader.encode(['mp3-64k-v1', voice, [p.key for p in pages], marks])).hexdigest()[:12]
    name = f"it-{chapter['book_id']}-{chapter['number']}-{first}-{key}"
    audio = folder / (name + '.mp3')
    timing = audio.with_suffix('.json')

    def metadata(path):
        return dict(id=name, version=1, size=path.stat().st_size, audio=digest(path), marks=marks)

    info = metadata(audio) if audio.is_file() and timing.is_file() else None
    if not info or timing.read_bytes() != reader.encode(info):
        staged = staging / audio.name
        pack(pages, staged)
        info = metadata(staged)
        staged.with_suffix('.json').write_bytes(reader.encode(info))
        staged.replace(audio)
        staged.with_suffix('.json').replace(timing)
    partial = first != 0 or last + 1 != len(chapter['sections'])
    label = f'Chapter {number}' + (f' · {first + 1}–{last + 1}' if partial else '')
    return dict(id=name, label=label, chapters=[number], firstPage=first, lastPage=last, partial=partial,
                voice=voice, size=info['size'], audio=info['audio'], trackSize=timing.stat().st_size,
                trackHash=digest(timing))


def prepare(book):
    if book not in BOOKS:
        raise ValueError('Unknown Italian reader book')
    chapters = StoryLibrary.seed(book)
    if not chapters:
        print(f'{book} is not installed.', flush=True)
        return
    folder = config.DATA / 'reader/it/audio'
    folder.mkdir(parents=True, exist_ok=True)
    manifest = dict(book=book, sha256=sha256(reader.book_bytes(book)).hexdigest(), episodes=[])
    with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        staging = Path(tmp)
        for n in sorted(chapters):
            chapter = dict(chapters[n], book_id=book)
            for pages in groups(chapter):
                item = episode(chapter, pages, folder, staging)
                manifest['episodes'].append(item)
                print(f"{book} · {item['label']} · {item['voice']}", flush=True)
        target = folder.parent / (book + '.json')
        staged = staging / target.name
        staged.write_bytes(reader.encode(manifest))
        staged.replace(target)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--book', choices=('all', 'hpmor', *BOOKS), default='all')
    args = parser.parse_args()
    for book in {'all': BOOKS, 'hpmor': hpmor.VOLUMES}.get(args.book, (args.book,)):
        prepare(book)


if __name__ == '__main__':
    main()
