"""Validate and install a prepared, transcript-matched human recording.

Preparation is deliberately separate from activation. The manifest and every
clip are checked before changing learning records, and original editions remain
recoverable from SQLite and resolved-text backups.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import sqlite3
import tempfile
import wave

from . import config
from .store import database
from .story import BOOK_ID, StoryLibrary, book_id, clean_source, encoded, number, prepare_chapters, string
from .story_audio import MAX_AUDIO, match_words, validate_timings


TABLES = ('story_chapters', 'story_progress', 'story_exchanges', 'story_audio')
PROVENANCE_FIELDS = ('source_audio_sha256', 'source_start_frame', 'source_end_frame',
                     'source_transcription_sha256', 'source_metadata_sha256')


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True)
class PreparedRecording:
    manifest_path: Path
    manifest_sha256: str
    edition_id: str
    chapters: dict
    audio: dict
    book_id: str = BOOK_ID

    def summary(self):
        files = {item['audio_sha256']: item for item in self.audio.values()}
        return {'valid': True, 'version': 1, 'edition_id': self.edition_id, 'book_id': self.book_id,
                'manifest_sha256': self.manifest_sha256, 'chapters': len(self.chapters),
                'sections': len(self.audio),
                'duration_seconds': round(sum(item['timings']['duration'] for item in self.audio.values()), 3),
                'bytes': sum(item['bytes'] for item in files.values())}


def _clip_path(folder, value):
    if not isinstance(value, str) or not value or '\0' in value:
        raise ValueError('Each section needs a relative audio_path.')
    relative = Path(value)
    if relative.is_absolute() or '..' in relative.parts:
        raise ValueError('Audio paths must stay inside the edition directory.')
    candidate = (folder / relative).resolve()
    if not candidate.is_relative_to(folder) or not candidate.is_file():
        raise ValueError('Audio paths must identify files inside the edition directory.')
    return candidate


def _wav_duration(path):
    try:
        size = path.stat().st_size
        if not 0 < size <= MAX_AUDIO:
            raise ValueError('Each prepared WAV must be at most 15 MiB.')
        with wave.open(str(path), 'rb') as handle:
            frames, rate = handle.getnframes(), handle.getframerate()
            duration = frames / rate
            if not math.isfinite(duration) or not 0 < duration <= 180:
                raise ValueError('Each prepared WAV must last more than zero and at most 180 seconds.')
            expected = frames * handle.getnchannels() * handle.getsampwidth()
            if handle.getcomptype() != 'NONE' or len(handle.readframes(frames)) != expected:
                raise ValueError('Prepared WAV is truncated or compressed.')
    except (OSError, EOFError, wave.Error, ZeroDivisionError) as exc:
        raise ValueError(f'Unreadable prepared WAV: {path.name}') from exc
    return duration, size


def _timings(text, value, duration):
    if not isinstance(value, dict) or value.get('timing') not in ('aligned', 'unavailable'):
        raise ValueError('Each section needs aligned or unavailable timings.')
    saved_duration = value.get('duration')
    if (type(saved_duration) not in (int, float) or not math.isfinite(saved_duration) or saved_duration <= 0
            or abs(saved_duration - duration) > .05):
        raise ValueError('Timing duration must match the prepared WAV.')
    if value['timing'] == 'aligned':
        words = validate_timings(text, value.get('words'), duration)
        if any(not 0 <= word['start'] < word['end'] <= duration for word in words):
            raise ValueError('Word timings must fall inside the prepared WAV.')
    elif value.get('words') == []:
        words = []
    else:
        raise ValueError('Unavailable timings must have an empty words list.')
    result = {'timing': value['timing'], 'words': words, 'duration': duration,
              'timing_source': string(value.get('timing_source', 'imported'), 'Timing source', 100)}
    if 'coverage' in value:
        coverage = value['coverage']
        if type(coverage) not in (int, float) or not math.isfinite(coverage) or not 0 <= coverage <= 1:
            raise ValueError('Invalid timing coverage.')
        result['coverage'] = coverage
    return result


def _json_file(folder, relative):
    path = _clip_path(folder, relative)
    try:
        raw = path.read_bytes()
        value = json.loads(raw)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f'Cannot read recording provenance: {relative}') from exc
    if not isinstance(value, dict):
        raise ValueError(f'Recording provenance must be an object: {relative}')
    return value, hashlib.sha256(raw).hexdigest()


def validate_raw_chapter(folder, chapter):
    """Bind measured word evidence to its completed decoded audio artifact."""
    folder = Path(folder).resolve()
    prefix = f'chapter{chapter:02d}/'
    meta, metadata_hash = _json_file(folder, prefix + 'raw-metadata.json')
    if (meta.get('version') not in ('digrande-raw-1', 'story-recording-raw-1')
            or meta.get('complete') is not True or meta.get('chapter') != chapter
            or meta.get('audio') != 'audio.wav' or meta.get('transcription') != 'whisper.json'
            or meta.get('language') != 'it' or meta.get('max_len') != 1
            or meta.get('split_on_word') is not True or meta.get('output_json_full') is not True):
        raise ValueError(f'Chapter {chapter}: raw recording metadata is incomplete or incompatible.')
    audio = _clip_path(folder, prefix + 'audio.wav')
    transcript = _clip_path(folder, prefix + 'whisper.json')
    audio_hash, transcript_hash = sha256(audio), sha256(transcript)
    if meta.get('audio_sha256') != audio_hash or meta.get('transcription_sha256') != transcript_hash:
        raise ValueError(f'Chapter {chapter}: raw audio/transcription hashes changed; transcribe again.')
    if 'transcription_repair' in meta:
        repair = meta['transcription_repair']
        if (not isinstance(repair, dict) or repair.get('kind') != 'whisper-token-utf8-fragments-v1'
                or type(repair.get('repaired_tokens')) is not int or repair['repaired_tokens'] <= 0
                or repair.get('raw_transcription') != 'whisper.raw.json'
                or meta.get('segment_text_unchanged') is not True):
            raise ValueError(f'Chapter {chapter}: invalid raw transcription repair provenance.')
        original = _clip_path(folder, prefix + 'whisper.raw.json')
        if sha256(original) != repair.get('raw_transcription_sha256'):
            raise ValueError(f'Chapter {chapter}: original raw transcription hash changed.')
    return {'audio': audio, 'transcription': transcript, 'audio_sha256': audio_hash,
            'transcription_sha256': transcript_hash, 'metadata_sha256': metadata_hash}


def _reference_provenance(folder, source, chapters, selected_book):
    if not any(key in source for key in ('corrections_sha256', 'canonical_sha256')):
        return False
    corrections, corrections_hash = _json_file(folder, 'corrections.json')
    book, canonical_hash = _json_file(folder, 'canonical-text.json')
    if (source.get('corrections_sha256') != corrections_hash or corrections.get('complete') is not True
            or corrections.get('canonical_sha256') != canonical_hash
            or source.get('canonical_sha256', canonical_hash) != canonical_hash):
        raise ValueError('Reference text/corrections changed or review is incomplete; prepare the recording again.')
    # Validate chapter identities/size before applying the same documented edits.
    if book.get('book_id', BOOK_ID) != selected_book:
        raise ValueError('The recording reference belongs to a different book.')
    prepare_chapters(book.get('chapters'), {}, selected_book)
    texts = {number(item['number'], selected_book): string(item['text'], 'Reference chapter', 150000)
             for item in book['chapters']}
    if set(texts) != set(chapters):
        raise ValueError('The recording reference must contain exactly the manifest chapters.')
    changes = []
    for key in ('corrections', 'recording_variants'):
        if not isinstance(corrections.get(key, []), list):
            raise ValueError('Invalid reference corrections.')
        changes.extend(corrections.get(key, []))
    for change in changes:
        if not isinstance(change, dict):
            raise ValueError('Invalid reference correction.')
        n = number(change.get('chapter'), selected_book)
        old, new = change.get('old'), change.get('new')
        if n not in texts or not isinstance(old, str) or not old or not isinstance(new, str) or texts[n].count(old) != 1:
            raise ValueError(f'Reference correction is not unique in chapter {n}.')
        texts[n] = texts[n].replace(old, new, 1)
    expected = prepare_chapters([{'number': n, 'text': text} for n, text in texts.items()], {}, selected_book)
    for n, chapter in chapters.items():
        if [section['text'] for section in chapter['sections']] != [section['text'] for section in expected[n]['sections']]:
            raise ValueError(f'Chapter {n}: manifest text differs from the current corrected reference.')
    return True


def _source_partition(folder, chapter, sections, audio):
    provenance = validate_raw_chapter(folder, chapter)
    with wave.open(str(provenance['audio']), 'rb') as original:
        params = original.getparams()
        previous = 0
        for section in sections:
            sid = section['id']
            first, last = section.get('source_start_frame'), section.get('source_end_frame')
            if (type(first) is not int or type(last) is not int
                    or not first == previous < last <= params.nframes
                    or section.get('source_audio_sha256') != provenance['audio_sha256']):
                raise ValueError(f'{sid}: missing or stale source frame provenance.')
            for key, actual in (('source_metadata_sha256', provenance['metadata_sha256']),
                                ('source_transcription_sha256', provenance['transcription_sha256'])):
                if key in section and section[key] != actual:
                    raise ValueError(f'{sid}: raw timing evidence changed; prepare the recording again.')
            frames = last - first
            expected = original.readframes(frames)
            if len(expected) != frames * params.nchannels * params.sampwidth:
                raise ValueError(f'{sid}: source audio is truncated.')
            with wave.open(str(audio[sid]['path']), 'rb') as clip:
                if (clip.getparams()[:3] != params[:3] or clip.getcomptype() != params.comptype
                        or clip.getnframes() != frames or clip.readframes(frames) != expected):
                    raise ValueError(f'{sid}: prepared clip differs from the original source frames.')
            previous = last
        if previous != params.nframes:
            raise ValueError(f'Chapter {chapter}: prepared clips omit source audio.')


def load_timing_supplements(folder):
    """Optional measured retries, separately bound to their section and audio."""
    folder = Path(folder).resolve()
    if not (folder / 'timing-supplements.json').exists():
        return {}, None
    document, digest = _json_file(folder, 'timing-supplements.json')
    if (type(document.get('version')) is not int or document['version'] != 1
            or not isinstance(document.get('sections'), dict)
            or any(not re.fullmatch(r'c[1-9][0-9]*-s[1-9][0-9]*', sid) or not isinstance(value, dict)
                   for sid, value in document['sections'].items())):
        raise ValueError('Invalid timing supplement specification.')
    return document['sections'], digest


def supplemental_timings(folder, section, clip_path, specification):
    """Recompute word spans from the retained retry; never accept supplied spans."""
    folder, clip_path = Path(folder).resolve(), Path(clip_path)
    text = section['text']
    if (not isinstance(specification, dict)
            or specification.get('text_sha256') != hashlib.sha256(text.encode()).hexdigest()
            or specification.get('clip_sha256') != sha256(clip_path)):
        raise ValueError(f"{section['id']}: timing supplement targets a different text or clip.")
    audio = _clip_path(folder, specification.get('audio_path'))
    duration, _ = _wav_duration(audio)
    if sha256(audio) != specification.get('audio_sha256'):
        raise ValueError('Supplemental recognition audio hash changed.')
    with wave.open(str(clip_path), 'rb') as clip, wave.open(str(audio), 'rb') as retry:
        if (clip.getparams()[:3] != retry.getparams()[:3] or clip.getcomptype() != retry.getcomptype()
                or clip.getnframes() != retry.getnframes()
                or clip.readframes(clip.getnframes()) != retry.readframes(retry.getnframes())):
            raise ValueError('Supplemental recognition must use exactly the existing clip PCM.')
    transcript_path = specification.get('transcription_path')
    raw, transcript_hash = _json_file(folder, transcript_path)
    if transcript_hash != specification.get('transcription_sha256'):
        raise ValueError('Supplemental transcription hash changed.')
    if ('attempt_path' in specification) != ('attempt_sha256' in specification):
        raise ValueError('Supplemental attempt provenance needs both its path and hash.')
    if 'attempt_path' in specification:
        attempt = _clip_path(folder, specification['attempt_path'])
        if sha256(attempt) != specification['attempt_sha256']:
            raise ValueError('Supplemental recognition attempt hash changed.')
    try:
        segments = raw.get('transcription')
        if not isinstance(segments, list):
            raise ValueError('Missing transcription segments.')
        words, coverage = match_words(text, segments, duration)
        words = validate_timings(text, words, duration)
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError('Supplemental recognition has no reliable matching word timings.') from exc
    return {'timing': 'aligned', 'words': words, 'duration': duration, 'coverage': coverage,
            'timing_source': string(specification.get('timing_source'), 'Supplemental timing source', 100)}


def validate_manifest(path):
    """Read and validate a complete edition without opening a learner database.

Version 1 has source metadata and a complete set of chapters, each with number, text and the
exact sections produced by split_sections. Each section supplies id,
text_sha256, audio_path, audio_sha256, timings, and question {sha256, prompt}.
Audio paths are relative to the manifest's directory.
"""
    path = Path(path).resolve()
    try:
        raw = path.read_bytes()
        if len(raw) > 20 * 1024 * 1024:
            raise ValueError('Prepared recording manifest exceeds 20 MiB.')
        document = json.loads(raw)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError('Cannot read the prepared recording manifest.') from exc
    if not isinstance(document, dict) or type(document.get('version')) is not int or document['version'] != 1:
        raise ValueError('Prepared recording manifest must use version 1.')
    selected_book = book_id(document.get('book_id', BOOK_ID))
    if document.get('language', 'it') != 'it':
        raise ValueError('This importer expects an Italian recording.')
    count = document.get('chapter_count', 27 if selected_book == BOOK_ID else None)
    count = number(count, selected_book)
    if selected_book == BOOK_ID and count != 27:
        raise ValueError('A prepared Little Prince recording must contain all 27 chapters.')
    source = document.get('source')
    if not isinstance(source, dict):
        raise ValueError('Recording source metadata is required.')
    source = clean_source(source)
    string(source.get('title'), 'Source title', 500)
    edition_id = string(document.get('edition_id', path.stem), 'Edition ID', 200)
    items = document.get('chapters')
    chapters = prepare_chapters(items, source, selected_book)
    if set(chapters) != set(range(1, count + 1)):
        raise ValueError(f'A prepared recording must contain all {count} chapters.')
    reference_bound = _reference_provenance(path.parent, source, chapters, selected_book)
    supplements = {}
    if 'timing_supplements_sha256' in source:
        supplements, supplement_hash = load_timing_supplements(path.parent)
        if supplement_hash != source['timing_supplements_sha256']:
            raise ValueError('Timing supplement specification changed; prepare the recording again.')
    audio = {}
    checked_files = {}
    for item in items:
        chapter = chapters[int(item['number'])]
        supplied = item.get('sections')
        if not isinstance(supplied, list) or len(supplied) != len(chapter['sections']):
            raise ValueError(f"Chapter {chapter['number']} sections must match split_sections exactly.")
        for section, record in zip(chapter['sections'], supplied):
            sid = section['id']
            text_hash = hashlib.sha256(section['text'].encode()).hexdigest()
            if (not isinstance(record, dict) or record.get('id') != sid
                    or record.get('text_sha256') != text_hash):
                raise ValueError(f'Section ID or text hash does not match: {sid}')
            if 'text' in record and record['text'] != section['text']:
                raise ValueError(f'Section text does not match: {sid}')
            question = record.get('question')
            if not isinstance(question, dict) or question.get('sha256') != text_hash:
                raise ValueError(f'Question must match the section text: {sid}')
            section['questions'][0]['prompt'] = string(question.get('prompt'), 'Question', 400)
            clip = _clip_path(path.parent, record.get('audio_path'))
            if clip not in checked_files:
                duration, size = _wav_duration(clip)
                checked_files[clip] = (sha256(clip), duration, size)
            audio_hash, duration, size = checked_files[clip]
            if record.get('audio_sha256') != audio_hash:
                raise ValueError(f'Audio hash does not match: {sid}')
            timings = _timings(section['text'], record.get('timings'), duration)
            supplement = record.get('timing_supplement')
            if 'timing_supplements_sha256' in source and supplement != supplements.get(sid):
                raise ValueError(f'{sid}: manifest timing supplement differs from its specification.')
            if supplement is not None:
                measured = supplemental_timings(path.parent, section, clip, supplement)
                if timings != measured:
                    raise ValueError(f'{sid}: supplemental timings differ from the measured retry.')
            audio[sid] = {'chapter': chapter['number'], 'section': sid,
                          'text_hash': text_hash, 'audio_sha256': audio_hash,
                          'path': clip, 'bytes': size, 'timings': timings}
        if reference_bound or any(key in section for section in supplied for key in PROVENANCE_FIELDS):
            _source_partition(path.parent, chapter['number'], supplied, audio)
    if set(supplements) - set(audio):
        raise ValueError('Timing supplement refers to an unknown section.')
    return PreparedRecording(path, hashlib.sha256(raw).hexdigest(), edition_id, chapters, audio, selected_book)


def _has_table(db, table):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone())


def _matches(db, recording):
    if not _has_table(db, 'story_chapters') or not _has_table(db, 'story_audio'):
        return False
    saved_chapters = {row['chapter']: json.loads(row['content']) for row in
                      db.execute('SELECT chapter,content FROM story_chapters WHERE book=?', (recording.book_id,))}
    saved_audio = {row['section']: dict(row) for row in
                   db.execute('SELECT * FROM story_audio WHERE book=?', (recording.book_id,))}
    if saved_chapters != recording.chapters or set(saved_audio) != set(recording.audio):
        return False
    for sid, item in recording.audio.items():
        row = saved_audio[sid]
        if (row['chapter'] != item['chapter'] or row['text_hash'] != item['text_hash']
                or row['audio_hash'] != item['audio_sha256']
                or json.loads(row['timings']) != item['timings']):
            return False
    return True


def _story_state(db):
    result = {}
    for name in TABLES:
        rows = [canonical(dict(row)) for row in db.execute('SELECT * FROM ' + name)] if _has_table(db, name) else []
        result[name] = sorted(rows)
    return hashlib.sha256(canonical(result).encode()).hexdigest()


def _back_up(recording, stores):
    root = config.DATA / 'story/backups'
    root.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    destination = root / (stamp + '-' + recording.manifest_sha256[:12])
    temporary = Path(tempfile.mkdtemp(prefix='.recording-backup-', dir=root))
    snapshots = {}
    try:
        shutil.copyfile(recording.manifest_path, temporary / 'recording-manifest.json')
        if sha256(temporary / 'recording-manifest.json') != recording.manifest_sha256:
            raise ValueError('Prepared recording manifest changed before backup; retry the import.')
        # seed() only reads packaged text. Avoid constructing a library because
        # its schema initialization would change a database before its backup.
        library = object.__new__(StoryLibrary)
        seed = library.seed(recording.book_id)
        for pid, store in stores.items():
            with store.connect() as original, database(temporary / (pid + '.sqlite3')) as backup:
                original.backup(backup)
                backup.row_factory = sqlite3.Row
                snapshots[pid] = _story_state(backup)
                chapters = dict(seed)
                if _has_table(backup, 'story_chapters'):
                    chapters.update({row['chapter']: json.loads(row['content']) for row in
                                     backup.execute('SELECT chapter,content FROM story_chapters WHERE book=?', (recording.book_id,))})
                document = {'version': 1, 'profile': pid, 'created': stamp,
                            'book_id': recording.book_id, 'chapters': [chapters[n] for n in sorted(chapters)]}
                (temporary / (pid + '-resolved-chapters.json')).write_text(encoded(document) + '\n')
        temporary.rename(destination)
    except BaseException:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    return destination, snapshots


def _publish(recording):
    root = config.DATA / 'story/audio'
    root.mkdir(parents=True, exist_ok=True)
    unique = {item['audio_sha256']: item for item in recording.audio.values()}
    for digest, item in unique.items():
        destination = root / (digest + '.wav')
        if destination.exists():
            if sha256(destination) != digest:
                raise ValueError(f'Existing shared recording has an incorrect hash: {destination.name}')
            continue
        with tempfile.NamedTemporaryFile(dir=root, prefix='.recording-', suffix='.wav', delete=False) as handle:
            temporary = Path(handle.name)
            try:
                with item['path'].open('rb') as source:
                    shutil.copyfileobj(source, handle)
                handle.flush()
                os.fsync(handle.fileno())
                if sha256(temporary) != digest:
                    raise ValueError('A prepared clip changed during import; validate it again.')
                try:
                    os.link(temporary, destination)
                except FileExistsError:
                    if sha256(destination) != digest:
                        raise ValueError('Concurrent shared recording publication has an incorrect hash.')
            finally:
                temporary.unlink(missing_ok=True)


def install_recording(manifest_path, stores):
    """Install validated clips for {profile_id: Store}, retaining prior editions.

Stop the live application before calling this function. Per-profile transactions
also detect changes since backup and refuse to discard unbacked learning work.
An identical installed edition leaves progress and exchanges untouched.
"""
    recording = validate_manifest(manifest_path)
    if not stores or any(not isinstance(pid, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,80}', pid) for pid in stores):
        raise ValueError('Choose at least one valid profile ID.')
    changed = {}
    result = {**recording.summary(), 'profiles': {}, 'backup': None}
    for pid, store in stores.items():
        with store.connect() as db:
            same = _matches(db, recording)
        result['profiles'][pid] = {'installed': False, 'unchanged': same, 'reset_chapters': []}
        if not same:
            changed[pid] = store
    if changed:
        backup, snapshots = _back_up(recording, changed)
        result['backup'] = str(backup)
    # Also restore a missing immutable clip on an otherwise idempotent rerun.
    _publish(recording)
    for pid, store in changed.items():
        with store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if _matches(db, recording):
                result['profiles'][pid]['unchanged'] = True
                continue
            if _story_state(db) != snapshots[pid]:
                raise ValueError(f'Profile {pid} changed after backup; stop the app and retry the import.')
            for statement in (
                'CREATE TABLE IF NOT EXISTS story_chapters (book TEXT, chapter INTEGER, content TEXT, PRIMARY KEY(book,chapter))',
                'CREATE TABLE IF NOT EXISTS story_progress (book TEXT, chapter INTEGER, content TEXT, PRIMARY KEY(book,chapter))',
                'CREATE TABLE IF NOT EXISTS story_exchanges (id INTEGER PRIMARY KEY AUTOINCREMENT, book TEXT, chapter INTEGER, section TEXT, role TEXT, content TEXT, created TEXT)',
                'CREATE INDEX IF NOT EXISTS story_history ON story_exchanges(book,chapter,section,id)',
                'CREATE TABLE IF NOT EXISTS story_audio (book TEXT, chapter INTEGER, section TEXT, text_hash TEXT, audio_hash TEXT, timings TEXT, PRIMARY KEY(book,chapter,section))',
            ):
                db.execute(statement)
            # Narration/timing/citation improvements do not invalidate learning
            # work when the passage IDs, text and teaching questions are identical.
            library = object.__new__(StoryLibrary)
            prior = dict(library.seed(recording.book_id))
            imported_chapters = {row['chapter']: json.loads(row['content']) for row in
                                 db.execute('SELECT chapter,content FROM story_chapters WHERE book=?', (recording.book_id,))}
            prior.update(imported_chapters)
            resets = {n for n, chapter in recording.chapters.items()
                      if {k: v for k, v in prior.get(n, {}).items() if k != 'source'}
                      != {k: v for k, v in chapter.items() if k != 'source'}}
            # A bundled paper guide may cover additional chapters. It remains
            # available, with its notes, when a recorded edition is shorter.
            removed = set(imported_chapters) - set(recording.chapters)
            resets.update(removed)
            for n in removed:
                for table in TABLES:
                    db.execute('DELETE FROM ' + table + ' WHERE book=? AND chapter=?', (recording.book_id, n))
            for n, chapter in recording.chapters.items():
                db.execute('INSERT OR REPLACE INTO story_chapters VALUES (?,?,?)', (recording.book_id, n, encoded(chapter)))
                for table in (('story_progress', 'story_exchanges', 'story_audio') if n in resets else ('story_audio',)):
                    db.execute('DELETE FROM ' + table + ' WHERE book=? AND chapter=?', (recording.book_id, n))
            for item in recording.audio.values():
                db.execute('INSERT INTO story_audio VALUES (?,?,?,?,?,?)',
                           (recording.book_id, item['chapter'], item['section'], item['text_hash'], item['audio_sha256'], encoded(item['timings'])))
        result['profiles'][pid]['installed'] = True
        result['profiles'][pid]['reset_chapters'] = sorted(resets)
    return result
