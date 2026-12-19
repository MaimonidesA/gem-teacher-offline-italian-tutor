#!/usr/bin/env python3
"""Install Cato Philosophus's Italian HPMOR omnibus and six Story Time volumes."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile
import urllib.request
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.import_story_epub import EpubArchive, clean_text, document_text
from scripts import install_story_narrator
from teacher import config
from teacher.hpmor import FILES, SERIES, VOLUMES

HOME = 'https://sites.google.com/site/hpeimdr/'
RIGHTS = ('Harry Potter © 1997 Joanne Rowling. Harry Potter and the Methods of Rationality '
          '© 2010–2015 Eliezer Yudkowsky. Traduzione italiana © 2013–2015 Cato Philosophus, '
          'CC BY-SA 3.0. Testo adattato per la lettura in sezioni, senza note e illustrazioni.')


def fetch(ext, cache, local):
    share, size, digest = FILES[ext]
    name = f'italiano.{ext}'
    path = (local or cache) / name
    url = f'https://www.dropbox.com/s/{share}/Harry_Potter_e_i_metodi_della_razionalit%C3%A0-volume_unico.{ext}?dl=1'
    with (path.open('rb') if local or path.exists() else urllib.request.urlopen(url, timeout=60)) as stream:
        content = stream.read(size + 1)
    if len(content) != size or hashlib.sha256(content).hexdigest() != digest:
        raise ValueError(f'Unexpected {name} size or SHA-256. Check the edition at {HOME}')
    return content


def chapter_document(content):
    # This Calibre export includes duplicate class attributes on small caps.
    root = ET.fromstring(content.replace(b'class="versalitas" class="calibre3"', b'class="versalitas"'))
    for node in root.findall('.//{*}span'):
        # Translator notes contain a nested duplicate of the bracketed reference.
        if len(node) == 2 and re.fullmatch(r'\s*\[[A-Z]\]\s*', node[0].text or ''):
            if ''.join(node[1].itertext()).lstrip().startswith(node[0].text.strip()):
                tail = node.tail
                node.clear()
                node.tail = tail
    paragraphs = clean_text(document_text(root)[0]).split('\n\n')
    heading = root.find('.//{*}h1')
    if heading is None:
        return None, paragraphs
    marker = heading.find('{*}a')
    if marker is None:
        if len(paragraphs) != 1:
            raise ValueError('Unexpected text on an HPMOR volume divider.')
        return None, []
    number, title = paragraphs.pop(0).split(' ', 1)
    if marker.get('id') != 'toc-Chapter-' + number or not title:
        raise ValueError('Invalid HPMOR chapter heading.')
    title = re.sub(r'\b(parte|conseguenze) ([ivx]+)\b', lambda m: m[1] + ' ' + m[2].upper(), title)
    return (int(number), title), paragraphs


def extract_chapters(path):
    """Use chapter anchors. The EPUB places one volume divider early and omits another."""
    chapters = []
    archive = EpubArchive(path)
    try:
        # Skip the title, preface and author's introduction. The two Omake
        # chapters continue across multiple consecutive XHTML documents.
        for i in range(3, 147):
            part = archive.read(f'ENG_hpmor_perEpub_split_{i:03}.html')
            heading, paragraphs = chapter_document(part)
            if heading:
                number, title = heading
                if number != len(chapters) + 1:
                    raise ValueError(f'Unexpected HPMOR chapter {number}.')
                chapters.append((title, []))
            elif paragraphs and len(chapters) not in (11, 64):
                raise ValueError('Unexpected HPMOR continuation.')
            if paragraphs:
                chapters[-1][1].extend(paragraphs)
    finally:
        archive.close()
    if len(chapters) != 122:
        raise ValueError('Expected all 122 HPMOR chapters.')
    # The final story paragraph is followed by the author and translator credits.
    last = chapters[-1][1]
    ending = 'Questa è la fine di ' + SERIES + '.'
    if ending not in last:
        raise ValueError('Missing HPMOR end marker.')
    del last[last.index(ending):]
    if any(not any(body) for _, body in chapters):
        raise ValueError('An HPMOR chapter is empty.')
    return [(title, '\n\n'.join(body)) for title, body in chapters]


def editions(chapters):
    for key, volume in VOLUMES.items():
        start = volume['first_chapter'] - 1
        items = chapters[start:start + volume['chapter_count']]
        source = {'title': f"{SERIES} · Vol. {volume['volume']} · {volume['title']}",
                  'url': HOME, 'rights': RIGHTS, 'license_url': 'https://creativecommons.org/licenses/by-sa/3.0/'}
        yield key, {'book_id': key, 'language': 'it', 'source': source, 'chapters': [
            {'number': i, 'title': title, 'text': text} for i, (title, text) in enumerate(items, 1)]}


def install(local=None):
    story = config.DATA / 'story'
    cache = story / 'downloads' / 'hpmor'
    library = story / 'editions'
    cache.mkdir(parents=True, exist_ok=True)
    library.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=story) as temp:
        pending = {}
        for ext in FILES:
            path = Path(temp) / f'italiano.{ext}'
            path.write_bytes(fetch(ext, cache, local))
            pending[cache / path.name] = path
        for key, volume in editions(extract_chapters(Path(temp) / 'italiano.epub')):
            path = Path(temp) / f'{key}.json'
            path.write_text(json.dumps(volume, ensure_ascii=False) + '\n', encoding='utf-8')
            pending[library / path.name] = path
        # Verify the whole set before publishing any file. Keep existing edits.
        for target, path in pending.items():
            if target.exists() and (target.stat().st_size != path.stat().st_size
                                    or target.read_bytes() != path.read_bytes()):
                raise ValueError(f'Existing file differs from the verified edition: {target}')
        for target, path in pending.items():
            if not target.exists():
                path.replace(target)
    print(f'Installed all six Italian HPMOR volumes in {library}. PDF and EPUB in {cache}.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--local', type=Path, help='Offline directory containing italiano.epub and italiano.pdf')
    parser.add_argument('--voice', choices=('nicola', 'giorgio'),
                        help='Also install a narrator with Italian word timing (internet required once)')
    args = parser.parse_args()
    try:
        install(args.local)
        if args.voice == 'nicola':
            install_story_narrator.install_nicola(config.RUNTIME / 'voices/nicola')
        elif args.voice == 'giorgio':
            install_story_narrator.install(config.RUNTIME / 'voices')
    except (OSError, ValueError, ET.ParseError) as error:
        parser.exit(1, f'{error}\n')
