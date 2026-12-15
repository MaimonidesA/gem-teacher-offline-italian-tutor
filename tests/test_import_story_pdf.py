"""Synthetic print layouts only. No private book or learner data required."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts import import_story_pdf as pdf
from teacher.story import split_sections


def layout():
    pages = ['GUIDA GALATTICA PER GLI\n AUTOSTOPPISTI', 'Traduzione di Laura Serra',
             '–\nIntroduzione di prova.\n    3',
             '1\nUn piccolo fram-\n    4',
             'mento di testo.\n    – Vieni! –\ndisse.\n    5',
             '2\nIl treno blu–\nverde.\n            Un inciso\n       su due righe.\n    6',
             '3\nUn segno?1\n    1\n    Nota. (N.d.T.)\n    7']
    pages.extend(f'{n}\nTesto del capitolo {n}.\n    {n + 4}' for n in range(4, 35))
    pages.append('35\nUltima pagina.\n     FINE\n    39')
    return '\f'.join(pages) + '\f'


class GuidaPDFTests(unittest.TestCase):
    def test_group_pages_preserve_intro_and_dialogue_exclude_footers(self):
        chapters = pdf.extract_chapters(layout())
        self.assertEqual([x['number'] for x in chapters], list(range(1, 36)))
        self.assertEqual(chapters[0]['text'], 'Introduzione di prova.\n\nUn piccolo frammento di testo.\n\n– Vieni! – disse.')
        self.assertEqual(chapters[1]['text'], 'Il treno blu–verde.\n\nUn inciso su due righe.')
        self.assertEqual(chapters[2]['text'], 'Un segno?')
        self.assertEqual(chapters[-1]['text'], 'Ultima pagina.')

    def test_oversized_sentence_keeps_every_word_and_finds_clause_boundaries(self):
        sentence = 'Ancora. ' + 'parola ' * 65 + 'bene; ' + 'dopo ' * 129 + 'fine.'
        sections = split_sections(pdf.paragraphs([sentence]), 1)
        self.assertEqual(' '.join(s['text'] for s in sections).split(), sentence.split())
        self.assertEqual(len(sections), 2)
        self.assertTrue(sections[0]['text'].endswith('bene;'))
        self.assertTrue(all(len(s['text']) <= 900 for s in sections))

    def test_reflow_avoids_a_page_with_just_the_last_line(self):
        text = 'Testo. ' * 65 + 'Altro.\n\n' + 'Seguito. ' * 90 + 'Poi.\n\n' + 'Fine. ' * 18
        balanced = pdf.balance_ending(text)
        self.assertEqual(balanced.split(), text.split())
        self.assertEqual(len(split_sections(balanced, 1)), 2)

    def test_fail_closed_on_different_or_incomplete_book(self):
        source = layout()
        for invalid in [source.replace('Laura Serra', 'Altra persona'),
                        source.replace('    5\f', '    4\f'),
                        source.replace('\f2\n', '\f4\n'),
                        source.replace('Un segno?1', 'Un segno?'),
                        source.replace('Ultima pagina.', ''),
                        source.rsplit('\f', 2)[0]]:
            with self.subTest(length=len(invalid)), self.assertRaises(ValueError):
                pdf.extract_chapters(invalid)

    def test_local_conversion_never_overwrites_a_book(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stderr(StringIO()), redirect_stdout(StringIO()):
            source = Path(folder) / 'book.pdf'
            source.write_bytes(b'PDF fixture')
            output = source.with_suffix('.json')
            args = ['--input', str(source), '--output', str(output)]
            process = subprocess.CompletedProcess(['pdftotext'], 0, stdout=layout().encode())
            with patch.object(pdf.subprocess, 'run', return_value=process):
                self.assertEqual(pdf.main(args), 0)
                book = json.loads(output.read_text(encoding='utf-8'))
                self.assertEqual(book['book_id'], 'hitchhikers-guide-digital')
                self.assertEqual(len(book['chapters']), 35)
                self.assertNotIn(str(source), json.dumps(book))
                output.write_text('Earlier edition', encoding='utf-8')
                self.assertEqual(pdf.main(args), 1)
                self.assertEqual(output.read_text(encoding='utf-8'), 'Earlier edition')
                self.assertEqual(source.read_bytes(), b'PDF fixture')
                self.assertEqual(set(Path(folder).iterdir()), {source, output})
