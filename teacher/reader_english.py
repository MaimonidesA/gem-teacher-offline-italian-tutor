"""English HPMOR reader. Only verified local text and publisher URLs enter the library."""
from functools import lru_cache
import hashlib
import os
from pathlib import Path
import re
import tempfile
import threading
import urllib.request

from . import config, hpmor
from .story import split_sections

SERIES = 'Harry Potter and the Methods of Rationality'
EDITION = 'https://github.com/hpmor-book/hpmor/releases/download/v1.2.16/hpmor.epub'
EPUB_SIZE = 1726610
EPUB_HASH = 'b6348d9da75daf22cba35e72d29d011d81537e50cbbd38e2a2f888a8109a7051'
TITLES = (SERIES, 'Harry Potter and the Legion of Chaos', 'Harry Potter and the Deathly Shadows',
          'Harry Potter and the Call of the Phoenix', 'Harry Potter and the Last Enemy',
          'Harry Potter and the Philosopher’s Stone')
VOLUMES = {f'hpmor-en-{v["volume"]}': v for v in hpmor.VOLUMES.values()}


def _folder():
    return config.DATA / 'reader/en'


def _epub_path():
    return _folder() / 'hpmor.epub'


def _read_epub(path):
    from scripts.import_story_epub import EpubArchive, clean_text, document_text

    if path.stat().st_size != EPUB_SIZE or hashlib.sha256(path.read_bytes()).hexdigest() != EPUB_HASH:
        raise ValueError('Wrong English HPMOR edition. Run scripts/install_english_books.py.')
    archive = EpubArchive(path)
    parsed = []
    try:
        # This pinned edition has a preface, a separate volume 6 title page and
        # 123 numbered headings. Use only chapter bodies for synchronization.
        for index in range(3, 127):
            root = archive.xml(f'hpmor_split_{index:03d}.html')
            body = root.find('{*}body')
            if index == 102:
                continue
            for heading in body.findall('{*}h1'):
                body.remove(heading)
            heading = body.find('{*}h2')
            number, title = clean_text(''.join(heading.itertext())).split('. ', 1)
            body.remove(heading)
            for cell in body.iterfind('.//{*}td'):
                cell.tail = ' ' + (cell.tail or '')
            text = clean_text(document_text(root)[0]).replace('\u00ad', '')
            if not text or int(number) != len(parsed) + 1:
                raise ValueError('Missing or out-of-order English HPMOR chapter.')
            parsed.append((title, text))
    finally:
        archive.close()
    # Chapter 113 in the original serial contains both the narrated scene
    # and the exam for readers, printed as separate chapters in the EPUB.
    scene, exam = parsed[112:114]
    parsed[112:114] = [(exam[0], scene[1] + '\n\n' + exam[1])]
    if len(parsed) != 122:
        raise ValueError('Incomplete English HPMOR edition.')
    return parsed


@lru_cache(maxsize=1)
def _cached_edition(path, size, modified, changed):
    return _read_epub(path)


def _edition():
    path = _epub_path()
    stat = path.stat()
    return _cached_edition(path, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)


def list_books():
    """Return lightweight metadata. A missing optional edition never needs the network."""
    if not _epub_path().is_file():
        return []
    chapters = _edition()
    books = []
    for book_id, volume in VOLUMES.items():
        first = volume['first_chapter']
        books.append({
            'id': book_id, 'volume': volume['volume'], 'series': SERIES,
            'title': TITLES[volume['volume'] - 1], 'language': 'en', 'author': 'Eliezer Yudkowsky',
            'chapters': [{'number': i + 1, 'title': chapters[first - 1 + i][0], 'original_number': first + i}
                         for i in range(volume['chapter_count'])],
        })
    return books


def get_chapter(book_id, number):
    if not isinstance(book_id, str) or book_id not in VOLUMES:
        raise ValueError('Unknown English book.')
    volume = VOLUMES[book_id]
    if type(number) is not int or not 1 <= number <= volume['chapter_count']:
        raise ValueError('Unknown chapter.')
    original = volume['first_chapter'] + number - 1
    title, text = _edition()[original - 1]
    return {
        'book_id': book_id, 'number': number, 'title': title, 'language': 'en', 'original_number': original,
        'sections': [{'id': s['id'], 'text': s['text']} for s in split_sections(text, number)],
        'episodes': [ep for ep in list_episodes() if original in ep['chapters']],
    }


# Episode enclosure names from https://hpmorpodcast.com/?feed=podcast.
# The publisher replaced some recordings without changing the RSS lengths.
# Sizes are the direct HTTPS responses checked on 24 December 2026.
MEDIA = 'https://hpmorpodcast.com/wp-content/uploads/episodes/'
_SPECIAL = {'32': 'Interlude_xmas', '64a': 'No_Episode-LotR',
            '64b': 'No_Episode-Hamlet', '64c': 'No_Episode-Matrix'}
_SIZES = {
    '1': 23092833, '2-3': 23316101, '4-5': 32665376, '6a': 27014168, '6b': 36148616,
    '7a': 36070498, '7b': 33586528, '8': 34950406, '9': 15628503, '10': 21840197,
    '12': 23355097, '13': 38845314, '14': 28181525, '15': 21891970, '16': 36046692,
    '17a': 30212403, '17b': 47538690, '18a': 24961116, '18b': 30843084, '19a': 23501194,
    '19b': 25277078, '20': 36450024, '21a': 26064123, '21b-22a': 27556240, '22b': 32923303,
    '23': 38552188, '24': 24970099, '25': 29272071, '26': 32771948, '27a': 26444050,
    '27b': 28251283, '28a': 31019537, '28b-29a': 27668286, '29b': 22033296, '30': 25784092,
    '31': 25039406, '32': 11316533, '33': 26610382, '34': 33744797, '35a': 33033131,
    '35b': 31141911, '36': 26794864, '37-38': 34138843, '39': 30615491, '40': 37626024,
    '41-42': 34415033, '43': 41752478, '44': 21030338, '45': 22470177, '46': 26567467,
    '47a': 45074067, '47b': 45575941, '48': 22126975, '49': 29817146, '50': 26670654,
    '51': 21129023, '52-53': 32313850, '54': 35524693, '55': 41220655, '56': 24676376,
    '57': 28836279, '58': 29724262, '59': 28869304, '60': 27679094, '61': 41184893,
    '62': 33942219, '63a': 29464739, '63b': 25095021, '63c': 42506629, '64a': 11952598,
    '64b': 5181232, '64c': 2349956, '65': 31157453, '66': 12190507, '67': 23492145,
    '68': 31486705, '69': 21851535, '70': 33688220, '71': 29116988, '72a': 28198297,
    '72b': 38360027, '73': 32991876, '74a': 28480017, '74b': 35477382, '75': 36273180,
    '76': 18326847, '77a': 33334916, '77b': 36905128, '78a': 35791081, '78b': 36603358,
    '78c': 30002938, '79a': 30603979, '79b': 21944810, '80': 38666830, '81': 34980436,
    '82': 27610128, '83-84a': 27661224, '84b': 26079156, '84c-85a': 34686188, '85b': 29268609,
    '86a': 31176258, '86b': 28390901, '86c': 27089777, '86d': 30148828, '86e': 20950070,
    '87a': 23712662, '87b': 16503705, '88': 38285350, '89': 17898880, '90': 35485724,
    '91': 29608393, '92-93': 47966108, '94': 26354617, '95': 29719677, '96': 24383056,
    '97': 42810045, '98': 21181914, '99-100a': 23899939, '100b': 18279695, '101': 20547450,
    '102': 35697747, '103': 20304620, '104a': 32535746, '104b': 36812342, '105': 23767837,
    '106-107': 39469329, '108a': 29182063, '108b': 36468355, '108c': 37717633, '109a': 28046104,
    '109b-110': 25355252, '111a': 30715568, '111b': 29227231, '112': 11487777, '113': 25151685,
    '114-115a': 32173836, '115b-116': 22786054, '117-118': 24910947, '119a': 26153220, '119b': 40219998,
    '120-121': 26822725, '122a': 23976830, '122b': 25314279, '122c': 27249194,
}


# The serial was re-edited for print. Audio IDs follow the original feed,
# while the chapter picker and word indexes follow the pinned EPUB.
_PRINT_COVERAGE = {
    '31': ([30, 31], '30b–31'),
    '33': ([33], '33a'),
    '34': ([33], '33b'),
    '35a': ([34], '34a'),
    '35b': ([34, 35], '34b–35'),
    '40': ([39, 40], '39b–40'),
    '44': ([43, 44], '43b–44'),
}


def _episode(episode_id):
    if not isinstance(episode_id, str) or episode_id not in _SIZES:
        raise ValueError('Unknown podcast episode.')
    chapters = [int(n) for n in re.findall(r'\d+', episode_id)]
    filename = _SPECIAL.get(episode_id, 'HPMoR_Chap_' + episode_id)
    chapters, number = _PRINT_COVERAGE.get(episode_id, (chapters, episode_id.replace('-', '–')))
    label = ('Chapters ' if len(chapters) > 1 else 'Chapter ') + number
    partial = chapters == [64]
    if partial:
        label = {'64a': 'Lord of the Rationality', '64b': 'Prince Hamlet and the Philosopher’s Stone',
                 '64c': 'Welcome to the Real World'}[episode_id]
    return {'id': episode_id, 'label': label, 'chapters': chapters, 'size': _SIZES[episode_id],
            'url': MEDIA + filename + '.mp3', 'partial': partial}


def list_episodes():
    """Each shared episode occurs once, in story order. Chapter 11 has no episode."""
    return [_episode(key) for key in _SIZES]


def audio_path(episode_id):
    return _folder() / 'audio' / (_episode(episode_id)['id'] + '.mp3')


class _DownloadRedirect(urllib.request.HTTPRedirectHandler):
    """Only the fixed GitHub release URL needs an external redirect."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if req.full_url != EDITION or not newurl.startswith('https://release-assets.githubusercontent.com/'):
            raise ValueError('Unexpected redirect while downloading English books.')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_downloader = urllib.request.build_opener(_DownloadRedirect())
_downloads = threading.BoundedSemaphore(2)
_locks = {key: threading.Lock() for key in _SIZES}


def _download(url, size, path, *, partial=None):
    """Resume a stable recording only if the publisher confirms its ETag and range."""
    offset, request, tag = 0, url, ''
    if partial is not None:
        validator = partial.with_suffix('.etag')
        if (partial.is_file() and not partial.is_symlink() and validator.is_file()
                and not validator.is_symlink() and validator.stat().st_size <= 200):
            tag = validator.read_text()
            if re.fullmatch(r'"[a-zA-Z0-9._:-]+"', tag) and 0 < partial.stat().st_size < size:
                offset = partial.stat().st_size
                request = urllib.request.Request(url, headers={'Range': f'bytes={offset}-', 'If-Range': tag})
    with _downloads, _downloader.open(request, timeout=60) as response:
        if response.status == 200:
            offset = 0
        elif not (response.status == 206 and offset and response.headers.get('ETag') == tag
                  and response.headers.get('Content-Range') == f'bytes {offset}-{size - 1}/{size}'):
            raise ValueError('Unexpected recording range.')
        if int(response.headers.get('Content-Length', size - offset)) != size - offset:
            raise ValueError('The publisher changed this file. Update the reading library.')
        if url.startswith(MEDIA) and response.headers.get_content_type() != 'audio/mpeg':
            raise ValueError('Unexpected podcast audio format.')
        if partial is not None:
            if offset:
                partial.replace(path)
            else:
                partial.unlink(missing_ok=True)
            validator.unlink(missing_ok=True)
        try:
            _copy_response(response, path, size, offset)
        except (OSError, ValueError):
            etag = response.headers.get('ETag', '')
            if (partial is not None and path.is_file() and 0 < path.stat().st_size < size
                    and re.fullmatch(r'"[a-zA-Z0-9._:-]{1,190}"', etag)):
                with validator.open('x') as out:
                    out.write(etag)
                path.replace(partial)
            raise


def _copy_response(response, path, size, offset):
    with path.open('ab' if offset else 'xb') as output:
        remaining = size - offset
        while remaining:
            data = response.read(min(remaining, 256 * 1024))
            if not data:
                raise ValueError('Download interrupted. Try again.')
            output.write(data)
            remaining -= len(data)
        if response.read(1):
            raise ValueError('The downloaded file is larger than expected.')


def _valid_mp3(path, size):
    if path.is_symlink() or not path.is_file() or path.stat().st_size != size:
        return False
    with path.open('rb') as stream:
        header = stream.read(3)
    return header == b'ID3' or (len(header) == 3 and header[0] == 255 and header[1] & 0xe0 == 0xe0)


def fetch_episode(episode_id):
    """Download once on explicit request. Caller input is an ID, never a URL or path."""
    episode = _episode(episode_id)
    path = audio_path(episode_id)
    with _locks[episode_id]:
        if _valid_mp3(path, episode['size']):
            return path
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=path.parent) as temp:
            stage = Path(temp) / path.name
            _download(episode['url'], episode['size'], stage, partial=path.with_suffix('.part'))
            if not _valid_mp3(stage, episode['size']):
                raise ValueError('Invalid podcast MP3. Try again.')
            stage.replace(path)
        return path


def install():
    """Verify all 122 chapters before publishing the local English edition."""
    path = _epub_path()
    if path.exists():
        _edition()
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        stage = Path(temp) / path.name
        _download(EDITION, EPUB_SIZE, stage)
        _read_epub(stage)
        os.link(stage, path)
    return path
