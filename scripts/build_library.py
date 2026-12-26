#!/usr/bin/env python3
"""Put the books together for the apps: texts with word times, recordings, and the list of them all.

    python3 scripts/build_library.py

Uses what scripts/narrate has prepared. Every file is kept once in data/library/files, named by its
SHA-256. The list of public books becomes resources/library.json; the files it names are linked in
data/library/release, ready to upload to the GitHub release "library". Books that must stay on this
computer are listed only in data/library/private.json.
"""
from collections import Counter
from datetime import datetime, timezone
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'narrate'))
import cast
import editions

ROOT, NARRATION = editions.ROOT, editions.DATA
LIBRARY = ROOT / 'data/library'
FILES, RELEASE = LIBRARY / 'files', LIBRARY / 'release'
GITHUB = 'https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor/releases/'
PERSONAL = {'little-prince'}             # the text is public, our recording stays on this computer: the original is still protected in some countries
PUBLIC = [f'hpmor-{i}' for i in range(1, 7)] + ['little-prince'] + [f'hpmor-en-{i}' for i in range(1, 7)]

HPMOR = '© 2010–2015 Eliezer Yudkowsky (hpmor.com)'
CREDITS = {                             # French, English, Italian
    'hpmor': (
        f'Récit {HPMOR}, d’après l’univers de J. K. Rowling. Traduction italienne © 2013–2015 Cato Philosophus, licence CC BY-SA 3.0. '
        'Le texte est divisé en six tomes, sans notes ni images. Enregistrements à plusieurs voix de synthèse (Qwen3-TTS) réalisés pour '
        'Parliamo, sous la même licence.',
        f'Story {HPMOR}, based on the world of J. K. Rowling. Italian translation © 2013–2015 Cato Philosophus, licensed under CC BY-SA 3.0. '
        'The text is divided into six volumes, without notes or pictures. Recorded for Parliamo with several synthetic voices (Qwen3-TTS), '
        'under the same licence.',
        f'Storia {HPMOR}, basata sul mondo di J. K. Rowling. Traduzione italiana © 2013–2015 Cato Philosophus, licenza CC BY-SA 3.0. '
        'Il testo è diviso in sei volumi, senza note né immagini. Registrazioni a più voci sintetiche (Qwen3-TTS) realizzate per Parliamo, '
        'con la stessa licenza.'),
    'hpmor-en': (
        f'Récit {HPMOR}, d’après l’univers de J. K. Rowling. Texte : édition 1.2.16 de hpmor-book. Audio : The Methods of Rationality '
        'Podcast, produit par Eneasz Brodski avec de nombreux comédiens, téléchargé directement depuis hpmorpodcast.com.',
        f'Story {HPMOR}, based on the world of J. K. Rowling. Text: hpmor-book edition 1.2.16. Audio: The Methods of Rationality Podcast, '
        'produced by Eneasz Brodski with a large cast, downloaded directly from hpmorpodcast.com.',
        f'Storia {HPMOR}, basata sul mondo di J. K. Rowling. Testo: edizione 1.2.16 di hpmor-book. Audio: The Methods of Rationality '
        'Podcast, prodotto da Eneasz Brodski con molti attori, scaricato direttamente da hpmorpodcast.com.'),
    'little-prince': (
        'Texte d’Antoine de Saint-Exupéry. Traduction italienne de Franco Perini (2016) et des contributeurs de Wikisource, licence CC BY-SA 3.0, '
        'sans la dédicace ni les dessins. Enregistrement à plusieurs voix de synthèse (Qwen3-TTS), sous la même licence.',
        'Text by Antoine de Saint-Exupéry. Italian translation by Franco Perini (2016) and Wikisource contributors, licensed under CC BY-SA 3.0, '
        'without the dedication and drawings. Recorded with several synthetic voices (Qwen3-TTS), under the same licence.',
        'Testo di Antoine de Saint-Exupéry. Traduzione italiana di Franco Perini (2016) e dei contributori di Wikisource, licenza CC BY-SA 3.0, '
        'senza la dedica e i disegni. Registrazione a più voci sintetiche (Qwen3-TTS), con la stessa licenza.')}
# The names shown while a character speaks. Unnamed people have a voice but no label.
NAMES = {
    'hpmor': dict(harry='Harry', hermione='Hermione', draco='Draco', quirrell='Quirrell', dumbledore='Silente', mcgonagall='McGonagall',
                  snape='Snape', neville='Neville', ron='Ron', weasley='Fred e George', moody='Moody', lucius='Lucius', bellatrix='Bellatrix',
                  voldemort='Voldemort', hagrid='Hagrid', hat='Cappello Parlante', daphne='Daphne', tracey='Tracey', zabini='Zabini',
                  flitwick='Flitwick', amelia='Amelia Bones', lupin='Lupin', michael='Papà', petunia='Petunia', rita='Rita Skeeter'),
    'hitchhikers-guide-digital': dict(arthur='Arthur', ford='Ford', zaphod='Zaphod', trillian='Trillian', marvin='Marvin', eddie='Eddie',
                                      jeltz='Jeltz', slartibartfast='Slartibartfast', thought='Pensiero Profondo'),
    'little-prince': dict(prince='Il piccolo principe', fox='La volpe', rose='La rosa', king='Il re', voldemort='Il serpente', lucius='Il vanitoso')}


def keep(source, name):
    """Store a file under its hash, link it for the release, and describe it."""
    sha, kept = editions.digest(source), None
    kept = FILES / sha
    if not kept.exists():
        os.link(source, kept)
    return {'sha': sha, 'size': kept.stat().st_size, 'url': name.format(sha[:8])}


def recorded(book, chapters):
    """Our own recordings: one file per chapter. [(track, {chapter: starts})]"""
    for chapter in chapters:
        path = NARRATION / f'audio/{book}/{chapter["number"]:03}.m4a'
        if path.with_suffix('.json').is_file():
            times = json.loads(path.with_suffix('.json').read_text())
            yield ({'id': str(chapter['number']), 'chapters': [chapter['number']], 'seconds': times['seconds'],
                    **keep(path, f'{book}-{chapter["number"]:03}-{{}}.m4a')}, {chapter['number']: times['starts']})


def podcast(chapters):
    """The official episodes with these chapters. They stay on the publisher's site."""
    numbers = {chapter['label']: chapter['number'] for chapter in chapters}
    for episode in editions.episodes():
        path = NARRATION / f'podcast/{episode["id"]}.json'
        inside = [numbers[label] for label in episode['chapters'] if label in numbers]
        if inside and path.is_file():
            times, audio = json.loads(path.read_text()), editions.podcast(episode)
            yield ({'id': episode['id'], 'chapters': inside, 'seconds': times['seconds'], **keep(audio, episode['url'])},
                   {numbers[int(label)]: starts for label, starts in times['starts'].items() if int(label) in numbers})


def voices(book, chapters):
    """Mark in each chapter where the voice changes, and return the named characters, the most talkative first."""
    path, names = NARRATION / f'cast/{book}.json', NAMES.get('hpmor' if book.startswith('hpmor') else book, {})
    if not path.is_file():
        return {}
    said, lines = json.loads(path.read_text()), Counter()
    for chapter in chapters:
        spoken = [voice for line in cast.words(book, chapter['text'], said[str(chapter['number'])]) for _, voice in line]
        chapter['voices'] = [[i, voice] for i, voice in enumerate(spoken) if i == 0 or voice != spoken[i - 1]]
        lines.update(voice for _, voice in chapter['voices'])
    return {voice: names[voice] for voice, _ in lines.most_common() if voice in names}


def build(book, silent=False):
    """Write a book's text and describe it for the list, `silent` without its recordings."""
    edition = editions.load(book)
    chapters = edition.pop('chapters')
    english = edition['language'] == 'en'
    tracks = [] if silent else list(podcast(chapters) if english else recorded(book, chapters))
    pack = {'cast': voices(book, chapters), 'chapters': [{k: c[k] for k in ('number', 'label', 'title', 'text', 'voices') if k in c} for c in chapters],
            'times': {track['id']: times for track, times in tracks}}
    path = LIBRARY / 'text.tmp'
    path.write_text(json.dumps(pack, ensure_ascii=False, separators=(',', ':')))
    text = keep(path, f'{book}-{{}}.json')
    path.unlink()
    credit = CREDITS.get('hpmor-en' if english and edition.get('series') else edition.get('series') or book)
    if silent:
        credit = [re.sub(r' [^.]*Qwen3-TTS[^.]*\.$', '', line) for line in credit]
    return {'id': book, **edition, **({'voice': edition.get('voice') or ('podcast' if english else 'cast')} if tracks else {}),
            **({'credit': credit} if credit else {}), 'text': text,
            'chapters': [[c['number'], c.get('label') or c['number'], c['title']] for c in chapters], 'tracks': [track for track, _ in tracks]}


def read(path):
    return json.loads(path.read_text()) if path.is_file() else {}


def write(path, **content):
    """Keep the date of a list that has not changed."""
    old = read(path)
    if {**old, 'updated': None} != {**json.loads(json.dumps(content)), 'updated': None}:
        content['updated'] = datetime.now(timezone.utc).isoformat(timespec='seconds')
        path.write_text(json.dumps(content, ensure_ascii=False, separators=(',', ':')) + '\n')


def main():
    for folder in (FILES, RELEASE):
        folder.mkdir(parents=True, exist_ok=True)
    version = re.search(r"versionName '([^']+)'", (ROOT / 'mobile/app/build.gradle').read_text())[1]
    public, lists = [build(book, book in PERSONAL) for book in PUBLIC], [ROOT / 'resources/library.json', LIBRARY / 'public.json', LIBRARY / 'private.json']
    write(lists[0], version=3, app={'version': version, 'url': GITHUB + 'latest/download/Parliamo-Reader.apk'},
          base=GITHUB + 'download/library/', list=GITHUB + 'download/library/library.json', books=public)
    for old in RELEASE.iterdir():
        old.unlink()
    for book in public:
        for item in [book['text'], *book['tracks']]:
            if '/' not in item['url']:
                os.link(FILES / item['sha'], RELEASE / item['url'])
    (RELEASE / 'library.json').write_bytes(lists[0].read_bytes())
    private = [build(book) for book in sorted({*PERSONAL, *(path.stem for path in (NARRATION / 'books').glob('*.json'))})]
    write(lists[2], version=3, books=private + [book for book in read(lists[2]).get('books', []) if book.get('own')])
    named = {item['sha'] for path in lists for book in read(path).get('books', []) for item in [book['text'], *book['tracks']]}
    for path in FILES.iterdir():
        if path.suffix != '.part' and path.name not in named:
            path.unlink()
    for book in public + private:
        print(f"{book['id']}: {len(book['chapters'])} chapters, {len(book['tracks'])} recordings, "
              f"{sum(t['seconds'] for t in book['tracks']) / 3600:.1f} h, {sum(t['size'] for t in book['tracks']) / 1e6:.0f} MB")


if __name__ == '__main__':
    main()
