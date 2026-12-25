"""Profile-free editions for the offline reader. Never export learner databases."""
from functools import lru_cache
from hashlib import sha256
import base64
import ssl
import json
from pathlib import Path
import re
from . import config, english_dialogue, hpmor, reader_english
from .italian_dialogue import role_starts
from .story import BOOKS, BOOK_ID, DIGITAL_GUIDE, StoryLibrary

PUBLIC = (BOOK_ID, *hpmor.VOLUMES)
PERSONAL_APK = 'Parliamo-Reader-private.apk'


def installer():
    personal = config.DATA / 'reader' / PERSONAL_APK
    if personal.is_file():
        return personal
    return config.ROOT / 'resources/reader/Parliamo-Reader.apk'


def pairing():
    """Only public DER is shared. Compare its code on the computer and phone."""
    certificate = config.DATA / 'tls/phone-ca.crt'
    try:
        pem = certificate.read_text('ascii').strip()
        if 'PRIVATE KEY' in pem or pem.count('BEGIN CERTIFICATE') != 1:
            return {}
        der = ssl.PEM_cert_to_DER_cert(pem)
    except (OSError, ValueError):
        return {}
    fingerprint = sha256(der).hexdigest()[:12].upper()
    return dict(ca=base64.urlsafe_b64encode(der).decode('ascii').rstrip('='),
                code='-'.join(fingerprint[i:i+4] for i in range(0, 12, 4)))


def catalog(personal=False):
    items = []
    for key in (BOOK_ID, *((DIGITAL_GUIDE,) if personal else ()), *hpmor.VOLUMES):
        meta = BOOKS[key]
        source = edition_file(key)
        if source.is_file():
            items.append(dict(id=key, private=key == DIGITAL_GUIDE, **meta))
    if (config.DATA / 'reader/en/hpmor.epub').is_file():
        for key, volume in reader_english.VOLUMES.items():
            items.append(dict(volume, id=key, title=reader_english.TITLES[volume['volume'] - 1],
                              language='en', author='Eliezer Yudkowsky', series=reader_english.SERIES))
    return {'version': 1, 'books': items}


def edition_file(book):
    if book == BOOK_ID:
        return config.ROOT / 'resources/story/little-prince.json'
    if book in hpmor.VOLUMES or book == DIGITAL_GUIDE:
        return config.DATA / 'story/editions' / (book + '.json')
    if book in reader_english.VOLUMES:
        return config.DATA / 'reader/en/hpmor.epub'
    raise ValueError('Unknown book')


def book_bytes(key):
    source = edition_file(key)
    if not source.is_file():
        raise ValueError('This book is not installed.')
    stat = source.stat()
    return _export(key, source, stat.st_mtime_ns, stat.st_size)


@lru_cache(maxsize=16)
def _export(key, source, modified, size):
    out = []
    if key in reader_english.VOLUMES:
        meta = next(b for b in reader_english.list_books() if b['id'] == key)
        for c in meta['chapters']:
            chapter = reader_english.get_chapter(key, c['number'])
            for section in chapter['sections']:
                roles = english_dialogue.role_starts(chapter['sections'], section)
                if any(r['role'] != 'narrator' for r in roles):
                    section['roles'] = roles
            chapter.pop('episodes', None)
            out.append(chapter)
        credit = 'Eliezer Yudkowsky · hpmor.com · English edition 1.2.16 · Full-cast podcast by Eneasz Brodski and cast'
    else:
        chapters = StoryLibrary.seed(key)
        for n, chapter in chapters.items():
            pages = chapter['sections']
            sections = []
            for s in pages:
                item = {'id': s['id'], 'text': s['text']}
                if key != BOOK_ID:
                    roles = role_starts(pages, s, key)
                    if any(r['role'] != 'narrator' for r in roles):
                        item['roles'] = roles
                sections.append(item)
            out.append({'number': n, 'title': chapter['title'], 'sections': sections,
                        'original_number': chapter.get('original_number', n)})
        info = next(iter(chapters.values()))['source']
        credit = ' · '.join(v for v in (info.get('title'), info.get('translator'), info.get('rights'),
                                          info.get('license_url'), info.get('url')) if v)
    return encode({'id': key, 'chapters': out, 'credit': credit})


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':')).encode()


def _italian_index(book):
    try:
        index = json.loads((config.DATA / 'reader/it' / (book + '.json')).read_bytes())
        if index['book'] == book and index['sha256'] == sha256(book_bytes(book)).hexdigest():
            return index['episodes']
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return []


def audio_path(key):
    """Only serve published chapter IDs. The manifest never supplies paths."""
    if not key.startswith('it-'):
        return reader_english.audio_path(key)
    for book in (*PUBLIC, DIGITAL_GUIDE):
        if key.startswith('it-' + book + '-') and re.fullmatch('[a-z0-9-]+', key):
            if any(ep['id'] == key for ep in _italian_index(book)):
                return config.DATA / 'reader/it/audio' / (key + '.mp3')
    raise ValueError('Unknown chapter recording.')


def _track(key):
    path = audio_path(key).with_suffix('.json')
    if path.is_file():
        raw = path.read_bytes()
        if key.startswith('it-'):
            return raw
        expected = next(e for e in reader_english.list_episodes() if e['id'] == key)
        try:
            index = json.loads(raw)
            if index.get('id') == key and index.get('size') == expected['size']:
                return raw
        except ValueError:
            pass
    return encode({'id': key, 'marks': []})


@lru_cache(maxsize=180)
def _episode_hashes(key, path, modified, timing_modified):
    # Existing alignments already identify the exact recording. Avoid reading
    # several GB on every library refresh, including on slow external disks.
    raw = _track(key)
    digest = json.loads(raw).get('audio')
    if not re.fullmatch('[a-f0-9]{64}', str(digest)):
        digest = sha256(path.read_bytes()).hexdigest()
    return dict(audio=digest, trackHash=sha256(raw).hexdigest(), trackSize=len(raw))


def _recordings(book):
    if book['language'] == 'it':
        folder = config.DATA / 'reader/it/audio'
        for ep in _italian_index(book['id']):
            if not re.fullmatch('it-' + book['id'] + '-[a-z0-9-]+', ep['id']):
                continue
            path = folder / (ep['id'] + '.mp3')
            track = path.with_suffix('.json')
            if (path.is_file() and path.stat().st_size == ep['size']
                    and track.is_file() and track.stat().st_size == ep['trackSize']):
                yield ep
        return
    first = book['first_chapter']
    chapters = range(first, first + book['chapter_count'])
    for ep in reader_english.list_episodes():
        if not any(n in chapters for n in ep['chapters']):
            continue
        path = reader_english.audio_path(ep['id'])
        if not path.is_file() or path.stat().st_size != ep['size']:
            continue
        timing = path.with_suffix('.json')
        ep.pop('url')
        ep.update(_episode_hashes(ep['id'], path, path.stat().st_mtime_ns,
                                 timing.stat().st_mtime_ns if timing.is_file() else None))
        yield ep


@lru_cache(maxsize=len(PUBLIC) + len(reader_english.VOLUMES))
def _page_hash(text):
    """Match phone imports by exact page text, independent of JSON formatting."""
    digest = sha256()
    for chapter in json.loads(text)['chapters']:
        for section in chapter['sections']:
            digest.update(section['text'].encode('utf-8'))
            digest.update(b'\x00')
    return digest.hexdigest()


def download_catalog(personal=True):
    """Describe only files already on this computer. Never start a download."""
    items = []
    for entry in catalog(personal)['books']:
        try:
            text = book_bytes(entry['id'])
            if entry['id'] in PUBLIC or entry['id'] in reader_english.VOLUMES:
                entry['pageHash'] = _page_hash(text)
            items.append(dict(entry, size=len(text), sha256=sha256(text).hexdigest(),
                              episodes=list(_recordings(entry))))
        except (ValueError, OSError):
            # One missing or incomplete local import should not hide other titles.
            continue
    return {'version': 2, 'books': items}


def asset(path):
    if path == '/reader/data/catalog.json':
        return encode(download_catalog())
    match = re.fullmatch(r'/reader/data/([a-z0-9-]+)\.json', path)
    if match:
        return book_bytes(match[1])
    match = re.fullmatch(r'/reader/tracks/([0-9a-z-]+)\.json', path)
    if match:
        return _track(match[1])
    return None


def export_assets(folder: Path, *, personal=False, teacher_url=''):
    """Only a table of contents and the optional teacher's public trust anchor."""
    folder.mkdir(parents=True, exist_ok=True)
    if any(folder.iterdir()):
        raise ValueError('Use an empty output folder for each build.')
    (folder / 'data').mkdir()
    books = download_catalog(personal) if personal else {'version': 2, 'books': []}
    books['teacher'] = teacher_url if personal else ''
    ca = config.DATA / 'tls/phone-ca.crt'
    if personal and ca.is_file():
        public = ca.read_bytes()
        if b'PRIVATE KEY' in public:
            raise ValueError('Expected only the public certificate')
        (folder / 'teacher-ca.crt').write_bytes(public)
    (folder / 'data/catalog.json').write_bytes(encode(books))
    return books
