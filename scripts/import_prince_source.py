"""Refresh the attributed Italian Wikisource edition (explicit online maintenance).

No images, fonts, site navigation, or third-party narration are downloaded.
The translation's permission record is linked in the resulting source metadata.
"""
import hashlib
import json
import re
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROMANS = 'I II III IV V VI VII VIII IX X XI XII XIII XIV XV XVI XVII XVIII XIX XX XXI XXII XXIII XXIV XXV XXVI XXVII'.split()


class Paragraphs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active = False
        self.paragraph = None
        self.paragraphs = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if 'mw-parser-output' in attrs.get('class', '').split():
            self.active = True
        if tag == 'p' and self.active:
            self.paragraph = []
        if tag == 'br' and self.paragraph is not None:
            self.paragraph.append('\n')
        if tag == 'div' and attrs.get('class') == 'printfooter':
            self.active = False

    def handle_data(self, data):
        if self.paragraph is not None:
            self.paragraph.append(data)

    def handle_endtag(self, tag):
        if tag == 'p' and self.paragraph is not None:
            value = ''.join(self.paragraph).strip()
            if value and '<dc:' not in value:
                self.paragraphs.append(value)
            self.paragraph = None


def main():
    chapters = []
    for number, roman in enumerate(ROMANS, 1):
        url = 'https://it.wikisource.org/wiki/Il_piccolo_principe/' + roman
        request = urllib.request.Request(url, headers={'User-Agent': 'GemTeacher/1.0 (educational reading; attribution preserved)'})
        raw = urllib.request.urlopen(request, timeout=30).read().decode('utf-8')
        parser = Paragraphs()
        parser.feed(raw)
        text = '\n\n'.join(parser.paragraphs)
        if len(text) < 200 or '<dc:' in text:
            raise ValueError(f'Chapter {number}: unexpected source structure')
        revision = re.search(r'"wgRevisionId":(\d+)', raw)
        chapters.append({'number': number, 'text': text, 'url': url,
                         'revision': revision.group(1) if revision else None,
                         'sha256': hashlib.sha256(text.encode()).hexdigest()})
        print(f'Chapter {number}: {len(text)} characters', flush=True)
    book = {'book_id': 'little-prince', 'language': 'it', 'source': {
        'title': 'Il piccolo principe — Franco Perini (2016), Wikisource',
        'author': 'Antoine de Saint-Exupéry', 'translator': 'Franco Perini',
        'url': 'https://it.wikisource.org/wiki/Il_piccolo_principe',
        'rights': 'CC BY-SA 3.0 — translation permission recorded by Wikimedia VRTS #2016111410012419',
        'license_url': 'https://creativecommons.org/licenses/by-sa/3.0/',
        'permission_url': 'https://it.wikisource.org/wiki/Discussione:Il_piccolo_principe',
        'changes': 'Text extracted from chapter paragraphs; images and dedication omitted; divided into reading sections.',
        'notice': 'Original-work rights vary by country. This edition and translation are credited separately from the MIT application.'
    }, 'chapters': chapters}
    destination = ROOT / 'resources/story/little-prince.json'
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(book, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    main()
