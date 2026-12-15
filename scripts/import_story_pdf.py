#!/usr/bin/env python3
"""Prepare the local Italian Guida, Laura Serra's numbered Urania edition.

Requires Poppler's pdftotext. Reads the PDF locally, keeps the introduction in
chapter one and leaves paper lessons and all learner databases untouched.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from teacher import config
from teacher.story import DIGITAL_GUIDE as BOOK, prepare_chapters, split_sections

DEFAULT_OUTPUT = config.DATA / 'story' / 'editions' / f'{BOOK}.json'


def page_paragraphs(text):
    """Keep long print paragraphs from being cut in the middle of a word."""
    while len(text) > 900:
        target = min(len(text) // 2, 750)
        for boundary in (r'[.!?][»”"]?\s+', r'[;:,]\s+', r'\s+'):
            cuts = [m.end() for m in re.finditer(boundary, text[:900])
                    if 300 <= m.end() <= len(text) - 200]
            if cuts:
                cut = min(cuts, key=lambda offset: abs(target - offset))
                break
        else:
            raise ValueError('No usable word boundary in an oversized paragraph.')
        yield text[:cut].strip()
        text = text[cut:].strip()
    yield text


def paragraphs(lines):
    """Reflow justified print lines, including indented reference entries."""
    result = []
    for line in lines:
        content = line.strip()
        if not content:
            continue
        # Body first lines are indented 3–6 spaces. Inset entries have a
        # seven-space hanging margin, with deeper indents for new paragraphs.
        indent = len(line) - len(line.lstrip())
        if not result or (indent and indent != 7):
            result.append(content)
        elif re.search(r'\w-$', result[-1]):
            result[-1] = result[-1][:-1] + content
        elif re.search(r'\w–$', result[-1]):
            # The printer uses an en dash in compounds. Retain the dash but
            # never run a dialogue dash (preceded by a space) into the next word.
            result[-1] += content
        else:
            result[-1] += ' ' + content
    return '\n\n'.join(piece for text in result for piece in page_paragraphs(text))


def balance_ending(text):
    """Avoid a page with only a closing line by reflowing a nearby sentence."""
    pages = split_sections(text, 1)
    if len(pages[-1]['text']) < 150:
        for match in reversed(list(re.finditer(r'[.!?][»”"]? (?=\S)', text[-2400:]))):
            at = len(text) - min(len(text), 2400) + match.end()
            candidate = text[:at - 1] + '\n\n' + text[at:]
            revised = split_sections(candidate, 1)
            if len(revised) < len(pages) and len(revised[-1]['text']) >= 150:
                return candidate
    return text


def extract_chapters(layout):
    pages = layout.rstrip('\f').split('\f')
    if (len(pages) < 3 or 'guida galattica per gli autostoppisti' not in
            ' '.join(pages[0].lower().split()) or 'laura serra' not in pages[1].lower()):
        raise ValueError('Expected the Italian Guida with the Laura Serra translation and a text layer.')
    groups = [[]]  # The unnumbered opening is part of the novel.
    for page_number, page in enumerate(pages[2:], 3):
        lines = [line.rstrip() for line in page.splitlines() if line.strip()]
        if len(lines) < 2 or lines.pop().strip() != str(page_number):
            raise ValueError(f'Unexpected page footer or missing text on PDF page {page_number}.')
        if page_number == 3 and lines[0].strip() == '–':
            lines.pop(0)
        elif lines[0].isdigit():
            if int(lines.pop(0)) != len(groups):
                raise ValueError(f'Chapter out of sequence on PDF page {page_number}.')
            groups.append([])
        if lines and page_number == len(pages) and lines[-1].strip() == 'FINE':
            lines.pop()
        # This edition has one translator's note below the text. Do not speak
        # the superscript marker or insert the note in the middle of a scene.
        if lines and lines[-1].endswith('(N.d.T.)'):
            start = next((i for i, line in enumerate(lines) if line.strip() == '1'), None)
            if not start or not any(line.endswith('?1') for line in lines[:start]):
                raise ValueError('Unrecognized translator note.')
            lines = [re.sub(r'\?1$', '?', line) for line in lines[:start]]
        if not lines:
            raise ValueError(f'Missing text on PDF page {page_number}.')
        groups[-1].extend(lines)
    if len(groups) != 36 or not all(groups):
        raise ValueError('Expected the introduction and all 35 numbered chapters.')
    intro = paragraphs(groups[0])
    return [{'number': i, 'text': balance_ending((intro + '\n\n' if i == 1 else '') + paragraphs(lines))}
            for i, lines in enumerate(groups[1:], 1)]


def convert_pdf(path):
    path = Path(path).resolve()
    if path.stat().st_size > 64 * 1024 * 1024:
        raise ValueError('PDF exceeds 64 MiB.')
    result = subprocess.run(['pdftotext', '-layout', '-enc', 'UTF-8', str(path), '-'],
                            check=True, capture_output=True, timeout=60)
    chapters = extract_chapters(result.stdout.decode('utf-8'))
    lessons = json.loads((config.ROOT / 'resources/story/hitchhikers-guide-paper.json').read_text(encoding='utf-8'))
    for chapter, lesson in zip(chapters, lessons['chapters'], strict=True):
        if chapter['number'] != lesson['number']:
            raise ValueError('Paper lesson numbering does not match the PDF chapters.')
        chapter['title'] = lesson['title']
    source = {'title': lessons['title'], 'format': 'PDF', 'translator': 'Laura Serra',
              'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'transcript_kind': 'reference',
              'rights': 'Private user-provided edition. Rights remain with their holders.',
              'edition_note': 'Il primo capitolo include il prologo. Sono esclusi il frontespizio, i crediti e la nota della traduttrice.'}
    prepare_chapters(chapters, source, book=BOOK)
    return {'book_id': BOOK, 'language': 'it', 'source': source, 'chapters': chapters}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True, help='Local Italian PDF')
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT, help='Default: shared private Story Time edition')
    args = parser.parse_args(argv)
    try:
        book = convert_pdf(args.input)
        output = args.output
        output.parent.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(dir=output.parent) as folder:
            temporary = Path(folder) / 'edition.json'
            with temporary.open('w', encoding='utf-8') as handle:
                json.dump(book, handle, ensure_ascii=False, indent=2)
            temporary.chmod(0o600)
            output.hardlink_to(temporary)  # Atomic, and never replace an existing edition.
        print(f'Prepared {len(book["chapters"])} chapters in {output}')
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f'PDF conversion failed: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
