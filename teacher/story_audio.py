"""Local narration with measured phoneme lengths or matched recognition timestamps."""
import base64
import difflib
import functools
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import threading
import unicodedata
import wave
from pathlib import Path
from . import config
from .italian_dialogue import preceding_roles
from .speech import voice_for, whisper_threads
from .story import DIGITAL_GUIDE, NARRATED_BOOKS, book_id as validate_book_id

ALIGN_LOCK = threading.Lock()
MAX_AUDIO = 15 * 1024 * 1024


def normal(word):
    return ''.join(c for c in unicodedata.normalize('NFKD', word.casefold()) if c.isalnum())


def match_words(text, segments, duration):
    """Map recognized word spans to exact transcript indexes; abstain on mismatch."""
    expected = re.findall(r'\S+', text)
    normalized = [normal(word) for word in expected]
    heard = []
    for segment in segments:
        value = segment.get('text', '').strip()
        offsets = segment.get('offsets', {})
        start, end = offsets.get('from', -1) / 1000, offsets.get('to', -1) / 1000
        if not value or value.startswith('[') or len(value.split()) != 1:
            continue
        if 0 <= start < end <= duration + .1 and normal(value):
            heard.append((value, start, min(end, duration)))
    matcher = difflib.SequenceMatcher(None, normalized, [normal(w[0]) for w in heard], autojunk=False)
    words = []
    for block in matcher.get_matching_blocks():
        for offset in range(block.size):
            index = block.a + offset
            _, start, end = heard[block.b + offset]
            if normalized[index] and (not words or start >= words[-1]['end'] - .01):
                words.append({'text': expected[index], 'index': index, 'start': start, 'end': end})
    # Dialogue dashes and other standalone punctuation have no spoken word.
    # Retain their positions above so returned indexes still match the reader.
    coverage = len(words) / max(1, sum(bool(word) for word in normalized))
    return (words if coverage >= .70 else []), round(coverage, 3)


def validate_timings(text, words, duration):
    expected = re.findall(r'\S+', text)
    if not isinstance(words, list) or not words or len(words) > len(expected):
        raise ValueError('Horodatages invalides / Invalid word timings.')
    clean, previous, last = [], -1, 0
    for word in words:
        if not isinstance(word, dict):
            raise ValueError('Invalid word timing.')
        index, start, end = word.get('index'), word.get('start'), word.get('end')
        if (type(index) is not int or not previous < index < len(expected)
                or any(type(v) not in (int, float) or not math.isfinite(v) for v in (start, end))
                or not last <= start < end <= duration + .05 or word.get('text') != expected[index]):
            raise ValueError('Les horodatages doivent correspondre au texte et à la durée audio / Timings must match the text and audio duration.')
        clean.append({'index': index, 'text': expected[index], 'start': start, 'end': min(end, duration)})
        previous, last = index, end
    return clean


def duration_of(path):
    with wave.open(str(path)) as audio:
        return audio.getnframes() / audio.getframerate()


@functools.lru_cache(maxsize=16384)
def _alignment_key(path, text, size, modified, changed):
    # Keep both narrators' hashes for the whole library. A single volume can
    # exceed 1,100 files and otherwise evict its own keys on every refresh.
    return hashlib.sha256(path.read_bytes() + text.encode() + b'word-segments-v1').hexdigest()


def alignment_path(path, text):
    stat = path.stat()
    key = _alignment_key(path, text, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
    return config.DATA / 'story' / 'timings' / (key + '.json')


def cached_alignment(path, text):
    """Read previously measured timing without requiring an installed aligner."""
    try:
        result = json.loads(alignment_path(path, text).read_text())
        if isinstance(result, dict) and isinstance(result.get('words'), list) and result.get('timing') in ('aligned', 'unavailable'):
            return result
    except (OSError, ValueError):
        pass
    return None


def save_alignment(path, text, result):
    cache = alignment_path(path, text)
    cache.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', dir=cache.parent, prefix='.timings-', suffix='.tmp', delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write(json.dumps(result, ensure_ascii=False))
            handle.flush()
            temp.replace(cache)
        finally:
            temp.unlink(missing_ok=True)


def save_voice_timing(path, text, words, source='piper-phonemes'):
    duration = duration_of(path)
    measured = validate_timings(text, words, duration)
    if [word['index'] for word in measured] != [i for i, token in enumerate(text.split()) if normal(token)]:
        return  # Fall back to recognition when a spoken word is missing.
    save_alignment(path, text, {'words': measured, 'timing': 'aligned', 'duration': duration,
                                'coverage': 1, 'timing_source': source})


def recording_timings(path, text, original):
    """Prefer a verified refinement of automatic timings for this exact clip."""
    if str(original.get('timing_source', '')).startswith('whisper'):
        refined = cached_alignment(path, text)
        if refined and refined.get('timing_source') == 'italian-ctc':
            try:
                duration = duration_of(path)
                words = validate_timings(text, refined['words'], duration)
                if len(words) >= .9 * sum(bool(normal(token)) for token in text.split()):
                    return {**refined, 'timing': 'aligned', 'words': words, 'duration': duration}
            except (OSError, EOFError, ValueError, wave.Error):
                pass
    return original


def align(path, text):
    duration = duration_of(path)
    result = {'words': [], 'timing': 'unavailable', 'duration': duration, 'coverage': 0}
    binary = config.RUNTIME / 'whisper/bin/whisper-cli'
    model = config.RUNTIME / 'whisper/ggml-small.bin'
    with ALIGN_LOCK:
        cached = cached_alignment(path, text)
        if cached is not None:
            return cached
        if not binary.is_file() or not model.is_file() or not shutil.which('ffmpeg'):
            return result
        with tempfile.TemporaryDirectory(prefix='parliamo-align-') as folder:
            wav, output = Path(folder) / 'speech.wav', Path(folder) / 'alignment'
            try:
                subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-i', str(path), '-ac', '1', '-ar', '16000', str(wav)],
                               check=True, capture_output=True, timeout=30)
                subprocess.run([str(binary), '-m', str(model), '-f', str(wav), '-l', 'it', '-ml', '1', '-sow',
                                '-oj', '-of', str(output), '-np', '-ng', '-t', str(whisper_threads())],
                               env=dict(os.environ, LD_LIBRARY_PATH=str(config.RUNTIME / 'whisper/lib')),
                               check=True, capture_output=True, timeout=120)
                data = json.loads(output.with_suffix('.json').read_text())
                words, coverage = match_words(text, data.get('transcription', []), duration)
                result.update(words=words, coverage=coverage, timing='aligned' if words else 'unavailable')
            except (OSError, ValueError, subprocess.SubprocessError):
                return result  # Playback still works; a later request can retry alignment.
        save_alignment(path, text, result)
    return result


def book_voices(book):
    if book not in NARRATED_BOOKS:
        return []
    available = []
    for narrator in ('nicola', 'giorgio', 'cast'):
        try:
            voice_for('it', narrator)
        except ValueError:
            continue
        available.append(narrator)
    return available


def dialogue_options(chapter, section, narrator):
    if narrator != 'cast':
        return {}
    # Keep the existing identity for HPMOR pages, including prepared audio.
    book = chapter['book_id']
    options = {'previous_roles': preceding_roles(chapter['sections'], section, book)}
    if book == DIGITAL_GUIDE:
        options['dialogue_book'] = book
    return options


def narration_settings(book, prefs, voice='auto'):
    """Keep the book narrator independent of each learner's teacher and speed."""
    if voice not in ('auto', 'teacher'):
        if voice not in book_voices(book):
            raise ValueError('Narrateur indisponible / Narrator unavailable.')
        return voice, 1.0
    if voice == 'auto' and (voices := book_voices(book)):
        if book == DIGITAL_GUIDE and 'cast' in voices:
            return 'cast', 1.0
        return voices[0], 1.0
    return prefs['teacher'], prefs['speech_rate']


def section_from(library, data):
    chapter = library.chapter(data.get('book_id', 'little-prince'), data.get('chapter'))
    if chapter.get('mode') == 'paper':
        raise ValueError('Lecture dans votre livre papier / Read from your paper book; no digital transcript is available for narration.')
    section = next((s for s in chapter['sections'] if s['id'] == data.get('section_id')), None)
    if section is None:
        raise ValueError('Section inconnue / Unknown section.')
    return chapter, section


def _recording_path(section, row):
    """Use a learner's recording only while the file and exact edition match."""
    if row and row['text_hash'] == hashlib.sha256(section['text'].encode()).hexdigest():
        path = config.DATA / 'story/audio' / (row['audio_hash'] + '.wav')
        if path.is_file():
            return path
    return None


class StoryAudio:
    def __init__(self, store, library, speech):
        self.store, self.library, self.speech = store, library, speech
        with store.connect() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS story_audio (
                book TEXT, chapter INTEGER, section TEXT, text_hash TEXT, audio_hash TEXT, timings TEXT,
                PRIMARY KEY(book,chapter,section))''')

    def recording_sections(self, chapter):
        with self.store.connect() as db:
            rows = {r['section']: r for r in db.execute(
                'SELECT section,text_hash,audio_hash FROM story_audio WHERE book=? AND chapter=?',
                (chapter['book_id'], chapter['number']))}
        return [s['id'] for s in chapter['sections'] if _recording_path(s, rows.get(s['id']))]

    def speech_for(self, data, *, use_imported=True):
        chapter, section = section_from(self.library, data)
        slow = data.get('slow', False)
        if type(slow) is not bool:
            raise ValueError('Invalid narration settings.')
        if use_imported and data.get('voice', 'auto') == 'auto':
            with self.store.connect() as db:
                row = db.execute('SELECT * FROM story_audio WHERE book=? AND chapter=? AND section=?',
                                 (chapter['book_id'], chapter['number'], section['id'])).fetchone()
            if path := _recording_path(section, row):
                timings = recording_timings(path, section['text'], json.loads(row['timings']))
                return {**timings, 'url': '/story-audio/' + path.name, 'narration': 'imported', 'playback_rate': .8 if slow else 1}
        prefs = self.store.settings()
        rate = prefs['speech_rate']
        narrator, rendered_rate = narration_settings(chapter['book_id'], prefs, data.get('voice', 'auto'))
        timing = (functools.partial(save_voice_timing, source='kokoro-phonemes')
                  if narrator in ('nicola', 'cast') else save_voice_timing)
        path = self.speech.synthesize(section['text'], 'it', rendered_rate, teacher=narrator,
                                      cache_dir=config.DATA / 'story/audio', on_timing=timing,
                                      **dialogue_options(chapter, section, narrator))
        playback_rate = rendered_rate / (min(2, max(1.45, rate * 1.35)) if slow else rate)
        return {**align(path, section['text']), 'url': '/story-audio/' + path.name,
                'narration': narrator, 'playback_rate': playback_rate}

    def readiness(self, book_id=None, voice='auto'):
        """Inspect durable audio for this edition and current teacher, without work."""
        if book_id is not None:
            validate_book_id(book_id)
        prefs = self.store.settings()
        result = {'sections': 0, 'audio_ready': 0, 'timings_ready': 0, 'timings_checked': 0,
                  'teacher': prefs['teacher'], 'speech_rate': prefs['speech_rate'], 'bytes': 0, 'ready': False,
                  'book_id': book_id, 'paper_chapters': 0}
        with self.store.connect() as db:
            imported = {(row['book'], row['chapter'], row['section']): dict(row)
                        for row in db.execute('SELECT * FROM story_audio')}
        files = set()
        for book in self.library.catalog()['books']:
            if book_id is not None and book['id'] != book_id:
                continue
            narrator, rendered_rate = narration_settings(book['id'], prefs, voice)
            if book_id is not None:
                result['narrator'] = narrator
                result['voices'] = book_voices(book['id'])
            for entry in book['chapters']:
                if not entry['ready']:
                    continue
                chapter = self.library.chapter(book['id'], entry['number'])
                if chapter.get('mode') == 'paper':
                    result['paper_chapters'] += 1
                    continue
                for section in chapter['sections']:
                    result['sections'] += 1
                    path, timings = None, None
                    row = imported.get((book['id'], entry['number'], section['id']))
                    if voice == 'auto' and (path := _recording_path(section, row)):
                        try:
                            timings = json.loads(row['timings'])
                        except ValueError:
                            pass
                    if path is None:
                        try:
                            path = self.speech.cached_path(section['text'], 'it', rendered_rate,
                                teacher=narrator, cache_dir=config.DATA / 'story/audio',
                                **dialogue_options(chapter, section, narrator))
                        except (OSError, ValueError):
                            continue
                    try:
                        if not path.is_file() or duration_of(path) <= 0:
                            continue
                        result['audio_ready'] += 1
                        files.add(path)
                        timings = timings if timings is not None else cached_alignment(path, section['text'])
                        if (isinstance(timings, dict) and isinstance(timings.get('words'), list)
                                and timings.get('timing') in ('aligned', 'unavailable')):
                            result['timings_checked'] += 1
                            if timings['timing'] == 'aligned' and timings['words']:
                                result['timings_ready'] += 1
                    except (OSError, EOFError, wave.Error):
                        continue
        result['bytes'] = sum(path.stat().st_size for path in files if path.is_file())
        result['ready'] = result['sections'] > 0 and result['audio_ready'] == result['sections']
        return result

    def import_audio(self, data):
        chapter, section = section_from(self.library, data)
        encoded = data.get('audio')
        if not isinstance(encoded, str) or len(encoded) > MAX_AUDIO * 4 // 3 + 4:
            raise ValueError('Audio trop volumineux (15 Mo) / Audio exceeds 15 MB.')
        try:
            raw = base64.b64decode(encoded, validate=True)
        except ValueError as exc:
            raise ValueError('Invalid audio encoding.') from exc
        if not raw or len(raw) > MAX_AUDIO:
            raise ValueError('Invalid audio size.')
        is_wav = raw[:4] == b'RIFF' and raw[8:12] == b'WAVE'
        is_mp3 = raw[:3] == b'ID3' or (len(raw) > 1 and raw[0] == 255 and raw[1] & 224 == 224)
        if not is_wav and not is_mp3:
            raise ValueError('Choisissez un fichier WAV ou MP3 / Choose a WAV or MP3 file.')
        if not shutil.which('ffmpeg'):
            raise ValueError('ffmpeg est nécessaire pour importer un audio / ffmpeg is required for audio import.')
        with tempfile.TemporaryDirectory(prefix='parliamo-import-') as folder:
            source, output = Path(folder) / 'input', Path(folder) / 'output.wav'
            source.write_bytes(raw)
            try:
                # Bound decoded output to avoid decompression bombs and long chapter uploads.
                subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-protocol_whitelist', 'file,pipe', '-i', str(source),
                                '-t', '181', '-ac', '1', '-ar', '16000', '-c:a', 'pcm_s16le', str(output)],
                               check=True, capture_output=True, timeout=30)
            except subprocess.SubprocessError as exc:
                raise ValueError('Audio illisible / Unreadable audio file.') from exc
            duration = duration_of(output)
            if not .2 <= duration <= 180:
                raise ValueError('Importez un extrait de 3 minutes maximum / Import a section of up to 3 minutes.')
            if data.get('timings') is not None:
                words = validate_timings(section['text'], data['timings'], duration)
                timings = {'words': words, 'timing': 'aligned', 'duration': duration, 'timing_source': 'imported'}
            else:
                timings = align(output, section['text'])
            digest = hashlib.sha256(output.read_bytes()).hexdigest()
            destination = config.DATA / 'story/audio' / (digest + '.wav')
            destination.parent.mkdir(parents=True, exist_ok=True)
            if not destination.exists():
                shutil.copyfile(output, destination)
        with self.store.connect() as db:
            db.execute('INSERT OR REPLACE INTO story_audio VALUES (?,?,?,?,?,?)',
                       (chapter['book_id'], chapter['number'], section['id'], hashlib.sha256(section['text'].encode()).hexdigest(),
                        digest, json.dumps(timings)))
        return {**timings, 'url': '/story-audio/' + digest + '.wav', 'narration': 'imported', 'playback_rate': 1}
