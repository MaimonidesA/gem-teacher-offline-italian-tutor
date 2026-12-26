"""The books as they are printed, spoken and highlighted: chapters of plain paragraphs.

Harry Potter and the Methods of Rationality comes from its two published EPUBs, downloaded once.
The Little Prince is in resources/. Any other book is data/narration/books/<id>.json, with
{title, author, language, chapters: [{number, title, text}]} and paragraphs separated by blank lines.
"""
from functools import lru_cache
import hashlib
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'data/narration'
AUTHOR = 'Eliezer Yudkowsky'
EPUBS = {
    'it': ('https://www.dropbox.com/s/ua4ueqj4x6f50lx/Harry_Potter_e_i_metodi_della_razionalit%C3%A0-volume_unico.epub?dl=1',
           '3fce271443ea9719ec69aa909cd9a5b588f5ba54df962ecee7de28632fe743ae'),
    'en': ('https://github.com/hpmor-book/hpmor/releases/download/v1.2.16/hpmor.epub',
           'b6348d9da75daf22cba35e72d29d011d81537e50cbbd38e2a2f888a8109a7051')}
SERIES = {'it': 'Harry Potter e i metodi della razionalità', 'en': 'Harry Potter and the Methods of Rationality'}
VOLUMES = (                            # first and last chapter, titles
    (1, 21, 'I metodi della razionalità', 'The Methods of Rationality'), (22, 37, 'La Legione del Caos', 'The Legion of Chaos'),
    (38, 64, 'Le Ombre della Morte', 'The Deathly Shadows'), (65, 85, 'Il Richiamo della Fenice', 'The Call of the Phoenix'),
    (86, 99, 'Il Nemico finale', 'The Last Enemy'), (100, 122, 'La Pietra filosofale', 'The Philosopher’s Stone'))
PRINCE = ('Disegni e sguardi|L’incontro nel deserto|Da dove vieni?|Il pianeta e i numeri|I baobab|I tramonti|'
          'Le spine e ciò che conta|La rosa|La partenza|Il re|Il vanitoso|Il bevitore|L’uomo d’affari|Il lampionaio|'
          'Il geografo|La Terra|Il serpente|Il fiore del deserto|L’eco|Il giardino di rose|La volpe|Il controllore|'
          'Il mercante|Cercare insieme|L’acqua e l’attesa|L’addio|Guardare le stelle')

BLOCKS = {'p', 'div', 'section', 'article', 'blockquote', 'li', 'ul', 'ol', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'table', 'tr', 'hr'}


def digest(path):
    with open(path, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest() if hasattr(hashlib, 'file_digest') else hashlib.sha256(f.read()).hexdigest()


def epub(language):
    path, (url, sha) = DATA / f'sources/hpmor-{language}.epub', EPUBS[language]
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(url, timeout=60) as r:
            path.write_bytes(r.read())
    if digest(path) != sha:
        raise SystemExit(f'{path} is not the expected edition.')
    return zipfile.ZipFile(path)


def text_of(node):
    """The paragraphs of a page, separated by blank lines."""
    def walk(node):
        name = node.tag.rsplit('}', 1)[-1]
        if name in ('head', 'script', 'style', 'nav', 'svg'):
            return ''
        edge = '\n\n' if name in BLOCKS else ' ' if name == 'td' else ''
        return edge + ('\n' if name == 'br' else '') + (node.text or '') + ''.join(walk(c) + (c.tail or '') for c in node) + edge
    return '\n\n'.join(p for p in (' '.join(p.split()) for p in re.split(r'\n\s*\n', walk(node).replace('\u00ad', ''))) if p)


def italian():
    """The translator's EPUB. Two chapters go on over several files, and notes are left out."""
    chapters, book = [], epub('it')
    for i in range(3, 147):
        page = ET.fromstring(book.read(f'ENG_hpmor_perEpub_split_{i:03}.html').replace(b'class="versalitas" class="calibre3"', b''))
        for note in page.findall('.//{*}span'):
            if len(note) == 2 and re.fullmatch(r'\s*\[[A-Z]\]\s*', note[0].text or ''):
                tail = note.tail
                note.clear()
                note.tail = tail
        text, heading = text_of(page), page.find('.//{*}h1')
        if heading is not None:
            if heading.find('{*}a') is None:
                continue                                    # the title of a volume
            title, _, text = text.partition('\n\n')
            title = re.sub(r'\b(parte|conseguenze) ([ivx]+)\b', lambda m: m[1] + ' ' + m[2].upper(), title.split(' ', 1)[1])
            chapters.append([title, []])
        if text:
            chapters[-1][1].append(text)
    texts = [(title, '\n\n'.join(parts)) for title, parts in chapters]
    texts[-1] = (texts[-1][0], texts[-1][1].split('\n\nQuesta è la fine di ')[0])
    return texts


def english():
    chapters, book = [], epub('en')
    for i in [*range(3, 102), *range(103, 127)]:
        body = ET.fromstring(book.read(f'hpmor_split_{i:03}.html')).find('{*}body')
        title = ' '.join(''.join(body.find('{*}h2').itertext()).split()).split('. ', 1)[1]
        for heading in body.findall('{*}h1') + body.findall('{*}h2'):
            body.remove(heading)
        chapters.append((title, text_of(body)))
    scene, exam = chapters[112:114]                        # one chapter of the serial, printed as two
    chapters[112:114] = [(exam[0], scene[1] + '\n\n' + exam[1])]
    return chapters


@lru_cache(maxsize=2)
def original(language):
    """All 122 chapters as [(title, text)]."""
    chapters = italian() if language == 'it' else english()
    assert len(chapters) == 122 and all(text for _, text in chapters)
    return chapters


def load(book):
    """{title, author, language, chapters: [{number, label, title, text}]}, with series and volume if it has them."""
    if book.startswith('hpmor-'):
        language, volume = 'en' if '-en-' in book else 'it', int(book[-1])
        first, last, *titles = VOLUMES[volume - 1]
        return {'title': titles[language == 'en'], 'author': AUTHOR, 'language': language, 'series': 'hpmor', 'volume': volume,
                'seriesTitle': SERIES[language], 'chapters': [{'number': i + 1, 'label': first + i, 'title': title, 'text': text}
                                                              for i, (title, text) in enumerate(original(language)[first - 1:last])]}
    if book == 'little-prince':
        source = json.loads((ROOT / 'resources/story/little-prince.json').read_text())
        return {'title': 'Il piccolo principe', 'author': 'Antoine de Saint-Exupéry', 'language': 'it',
                'chapters': [{**c, 'title': title} for c, title in zip(source['chapters'], PRINCE.split('|'))]}
    return json.loads((DATA / 'books' / (book + '.json')).read_text())


# ----- the official podcast of the English book ---------------------------------------------------

# Chapters in each episode, where the printed book and the episode's name disagree.
PRINTED = {'31': [30, 31], '34': [33], '35a': [34], '35b': [34, 35], '40': [39, 40], '44': [43, 44]}
NAMES = {'32': 'Interlude_xmas', '64a': 'No_Episode-LotR', '64b': 'No_Episode-Hamlet', '64c': 'No_Episode-Matrix'}
EPISODES = ('1 2-3 4-5 6a 6b 7a 7b 8 9 10 12 13 14 15 16 17a 17b 18a 18b 19a 19b 20 21a 21b-22a 22b 23 24 25 26 27a 27b 28a 28b-29a 29b 30 31 '
            '32 33 34 35a 35b 36 37-38 39 40 41-42 43 44 45 46 47a 47b 48 49 50 51 52-53 54 55 56 57 58 59 60 61 62 63a 63b 63c 64a 64b 64c '
            '65 66 67 68 69 70 71 72a 72b 73 74a 74b 75 76 77a 77b 78a 78b 78c 79a 79b 80 81 82 83-84a 84b 84c-85a 85b 86a 86b 86c 86d 86e '
            '87a 87b 88 89 90 91 92-93 94 95 96 97 98 99-100a 100b 101 102 103 104a 104b 105 106-107 108a 108b 108c 109a 109b-110 111a 111b '
            '112 113 114-115a 115b-116 117-118 119a 119b 120-121 122a 122b 122c').split()


def episodes():
    """[{id, url, chapters}] in story order. Chapter 11 has no episode."""
    return [{'id': e, 'chapters': PRINTED.get(e) or [int(n) for n in re.findall(r'\d+', e)],
             'url': f'https://hpmorpodcast.com/wp-content/uploads/episodes/{NAMES.get(e, "HPMoR_Chap_" + e)}.mp3'} for e in EPISODES]


def podcast(episode):
    """The publisher's own file, downloaded once to measure its words."""
    path = DATA / 'podcast' / (episode['id'] + '.mp3')
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix('.part')
        urllib.request.urlretrieve(episode['url'], part)
        part.replace(path)
    return path
