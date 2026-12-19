"""Use a synthetic omnibus with the same chapter and continuation structure."""
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from scripts import install_hpmor as installer


def omnibus(missing=False):
    docs = []
    for number in range(1, 123):
        if number in (1, 22, 38, 65, 71):
            docs.append('<h1>Frontespizio</h1>')
        n = 6 if missing and number == 7 else number
        docs.append(f'<h1><a id="toc-Chapter-{n}">{n}</a> Testo {n}</h1>'
                    f'<div>Racconto <i>numero</i> {n}.</div>')
        if number in (11, 64):
            for i in range(2 if number == 11 else 15):
                docs.append(f'<h2>Intermezzo {i}</h2><p>Una barca.</p>')
    docs[-1] += f'<div>Questa è la fine di {installer.SERIES}.</div><div>Crediti</div>'
    output = io.BytesIO()
    with ZipFile(output, 'w') as archive:
        archive.writestr('mimetype', 'application/epub+zip')
        for i, body in enumerate(docs, 3):
            archive.writestr(f'ENG_hpmor_perEpub_split_{i:03}.html',
                             f'<html xmlns="http://www.w3.org/1999/xhtml"><body>{body}</body></html>')
    return output.getvalue()


class HpmorInstallTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / 'input'
        self.source.mkdir()
        self.story = self.root / 'story'
        self.cache = self.story / 'downloads' / 'hpmor'
        self.editions = self.story / 'editions'
        self.files = {'epub': omnibus(), 'pdf': b'%PDF-1.5\nTest'}
        pins = {}
        for ext, data in self.files.items():
            (self.source / f'italiano.{ext}').write_bytes(data)
            pins[ext] = ('test', len(data), hashlib.sha256(data).hexdigest())
        for change in (patch.object(installer.config, 'DATA', self.root), patch.object(installer, 'FILES', pins)):
            change.start()
            self.addCleanup(change.stop)

    def test_six_volumes_follow_numbered_chapters_and_reuse_local_files(self):
        with patch.object(installer.urllib.request, 'urlopen', side_effect=AssertionError('unexpected network')):
            installer.install(self.source)
            original = {p: p.stat().st_mtime_ns for p in self.editions.glob('*.json')}
            installer.install()
        self.assertEqual(len(original), 6)
        self.assertTrue(all(path.stat().st_mtime_ns == stamp for path, stamp in original.items()))
        for ext, data in self.files.items():
            self.assertEqual((self.cache / f'italiano.{ext}').read_bytes(), data)
        start = 1
        for volume, count in enumerate([21, 16, 27, 21, 14, 23], 1):
            key = f'hpmor-{volume}'
            data = json.loads((self.editions / f'{key}.json').read_bytes())
            self.assertEqual(data['book_id'], key)
            self.assertEqual(data['language'], 'it')
            self.assertIn('CC BY-SA 3.0', data['source']['rights'])
            self.assertEqual(len(data['chapters']), count)
            for local, chapter in enumerate(data['chapters'], 1):
                self.assertEqual(chapter['number'], local)
                self.assertEqual(chapter['title'], f'Testo {start}')
                expected = f'Racconto numero {start}.'
                for i in range({11: 2, 64: 15}.get(start, 0)):
                    expected += f'\n\nIntermezzo {i}\n\nUna barca.'
                self.assertEqual(chapter['text'], expected)
                start += 1
        self.assertEqual(start, 123)

    def test_footnote_removal_preserves_following_text_and_small_caps(self):
        html = (b'<html><body><h1><a id="toc-Chapter-8">8</a> Prova, parte '
                b'<span class="versalitas" class="calibre3">ii</span></h1>'
                b'<p><span>U</span>na parola<span><span>[A]</span><span><span>[A]</span>'
                b'<span>Nota</span></span></span>, poi un\'altra.</p></body></html>')
        self.assertEqual(installer.chapter_document(html), ((8, 'Prova, parte II'), ["Una parola, poi un'altra."]))

    def test_unexpected_chapter_order_is_rejected(self):
        path = self.source / 'italiano.epub'
        path.write_bytes(omnibus(missing=True))
        with self.assertRaisesRegex(ValueError, 'chapter 6'):
            installer.extract_chapters(path)

    def test_bad_second_download_leaves_no_partially_installed_files(self):
        for data in [b'X' * len(self.files['pdf']), self.files['pdf'] + b'overflow']:
            with patch.object(installer.urllib.request, 'urlopen',
                              side_effect=[io.BytesIO(self.files['epub']), io.BytesIO(data)]):
                with self.assertRaisesRegex(ValueError, 'SHA-256'):
                    installer.install()
            self.assertFalse(any(self.cache.iterdir()))
            self.assertFalse(any(self.editions.iterdir()))

    def test_existing_edition_is_preserved_and_prevents_partial_replacement(self):
        self.editions.mkdir(parents=True)
        edited = self.editions / 'hpmor-6.json'
        edited.write_text('custom')
        with self.assertRaisesRegex(ValueError, 'Existing file differs'):
            installer.install(self.source)
        self.assertEqual(list(self.editions.iterdir()), [edited])
        self.assertEqual(edited.read_text(), 'custom')
        self.assertFalse(any(self.cache.iterdir()))
