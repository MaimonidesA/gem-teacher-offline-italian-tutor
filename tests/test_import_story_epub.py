"""Synthetic EPUBs exercise navigation, fidelity, and hostile-input rejection."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from teacher import config
from teacher.story import prepare_chapters

spec = importlib.util.spec_from_file_location('import_story_epub', config.ROOT / 'scripts/import_story_epub.py')
epub = importlib.util.module_from_spec(spec)
spec.loader.exec_module(epub)


class EpubImportTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.path = self.root / 'reader.epub'

    def write(self, documents=None, nav=None, ncx=None, spine=None, extra=None, language='it', manifest_extra=''):
        documents = documents or {'first.xhtml': '<h1>I</h1><p>Una barca attraversa il lago.</p>',
                                  'second.xhtml': '<h1>II</h1><p>La barca torna al porto.</p>'}
        names = list(documents)
        ids = {name: f'd{i}' for i, name in enumerate(names)}
        items = ''.join(f'<item id="{ids[name]}" href="{name}" media-type="application/xhtml+xml"/>' for name in names)
        if nav is not None:
            items += '<item id="nav" href="navigation.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
        if ncx is not None:
            items += '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>'
        refs = ''.join(f'<itemref idref="{ids[name]}"/>' for name in (spine or names))
        package = ('<package xmlns="http://www.idpf.org/2007/opf" version="3.0">'
                   '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
                   f'<dc:title>La barca di prova</dc:title><dc:language>{language}</dc:language>'
                   '<dc:creator>Test Writer</dc:creator></metadata>'
                   f'<manifest>{items}{manifest_extra}</manifest><spine toc="ncx">{refs}</spine></package>')
        entries = {'mimetype': 'application/epub+zip',
                   'META-INF/container.xml': '<container><rootfiles><rootfile full-path="OPS/package.opf"/></rootfiles></container>',
                   'OPS/package.opf': package}
        for name, body in documents.items():
            entries['OPS/' + name] = '<html xmlns="http://www.w3.org/1999/xhtml"><body>' + body + '</body></html>'
        if nav is not None:
            entries['OPS/navigation.xhtml'] = ('<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">'
                                               f'<body><nav epub:type="toc"><ol>{nav}</ol></nav></body></html>')
        if ncx is not None:
            entries['OPS/toc.ncx'] = '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/"><navMap>' + ncx + '</navMap></ncx>'
        entries.update(extra or {})
        with zipfile.ZipFile(self.path, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
            for name, data in entries.items():
                archive.writestr(name, data)
        return self.path

    def test_epub3_fragment_navigation_preserves_words_and_excludes_front_and_back_matter(self):
        self.write(documents={'all.xhtml': '<section id="cover"><h1>Copertina</h1><p>Titolo.</p></section>'
                   '<section id="c1"><h1>Capitolo I</h1><p>Una <em>piccola</em> barca &amp; due remi.</p>'
                   '<p>Il vento soffia.</p></section><section id="c2"><h1>Capitolo II</h1>'
                   '<p>Arriviamo al porto.</p></section><section id="end"><h1>Altri libri</h1><p>Pubblicità.</p></section>'},
                   nav='<li><a href="all.xhtml#cover">Copertina</a></li>'
                       '<li><a href="all.xhtml#c1">Capitolo I</a></li><li><a href="all.xhtml#c2">Capitolo II</a></li>'
                       '<li><a href="all.xhtml#end">Altri libri</a></li>')
        with patch('urllib.request.urlopen', side_effect=AssertionError('No network is allowed')):
            result = epub.convert_epub(self.path)
        self.assertEqual(result['book_id'], 'hitchhikers-guide')
        self.assertEqual(result['chapters'], [
            {'number': 1, 'title': 'Capitolo I', 'text': 'Una piccola barca & due remi.\n\nIl vento soffia.'},
            {'number': 2, 'title': 'Capitolo II', 'text': 'Arriviamo al porto.'}])
        self.assertEqual(result['source']['chapter_structure'], 'epub3_navigation')
        self.assertEqual(result['source']['sha256'], hashlib.sha256(self.path.read_bytes()).hexdigest())
        self.assertEqual(result['source']['excluded_navigation_titles'], ['Copertina', 'Altri libri'])
        self.assertGreater(result['source']['excluded_prefix_characters'], 0)
        self.assertGreater(result['source']['excluded_suffix_characters'], 0)
        self.assertEqual(len(prepare_chapters(result['chapters'], result['source'], book='hitchhikers-guide')), 2)

    def test_ncx_and_spine_order_not_zip_or_manifest_order(self):
        self.write(documents={'z.xhtml': '<h1>Un viaggio</h1><p>Si parte oggi.</p>',
                              'a.xhtml': '<h1>Il ritorno</h1><p>Si torna domani.</p>'},
                   ncx='<navPoint><navLabel><text>Un viaggio</text></navLabel><content src="z.xhtml"/></navPoint>'
                       '<navPoint><navLabel><text>Il ritorno</text></navLabel><content src="a.xhtml"/></navPoint>')
        result = epub.convert_epub(self.path)
        self.assertEqual([x['text'] for x in result['chapters']], ['Si parte oggi.', 'Si torna domani.'])
        self.assertEqual(result['source']['chapter_structure'], 'epub2_ncx')

    def test_heading_fallback_and_cli_write_only_reviewable_json(self):
        self.write()
        output = self.root / 'converted' / 'book.json'
        with patch('sys.stdout', new=io.StringIO()):
            self.assertEqual(epub.main(['--book', 'hitchhikers-guide', '--input', str(self.path), '--output', str(output)]), 0)
        result = json.loads(output.read_text())
        self.assertEqual(result['source']['chapter_structure'], 'numbered_headings')
        self.assertEqual([x['number'] for x in result['chapters']], [1, 2])
        self.assertEqual(result['chapters'][1]['text'], 'La barca torna al porto.')
        self.assertEqual(set(x.name for x in self.root.iterdir()), {'reader.epub', 'converted'})

    def test_missing_ambiguous_or_out_of_order_boundaries_fail(self):
        cases = [({'one.xhtml': '<p>Una storia senza capitoli.</p>'}, None, 'No clear chapter'),
                 ({'one.xhtml': '<h1>II</h1><p>Una storia.</p>'}, None, 'consecutively'),
                 ({'one.xhtml': '<h1>I</h1><p>Uno.</p><h1>I</h1><p>Due.</p>'}, None, 'consecutively'),
                 ({'one.xhtml': '<h1>I</h1><p>Uno.</p>', 'two.xhtml': '<h1>II</h1><p>Due.</p>'},
                  '<li><a href="two.xhtml">II</a></li><li><a href="one.xhtml">I</a></li>', 'spine')]
        for docs, nav, expected in cases:
            with self.subTest(expected=expected, docs=docs):
                self.write(documents=docs, nav=nav)
                with self.assertRaisesRegex(ValueError, expected):
                    epub.convert_epub(self.path)

    def test_missing_anchor_and_external_navigation_rejected(self):
        for target, expected in [('first.xhtml#missing', 'missing'), ('https://example.test/book', 'external'),
                                 ('../../outside.xhtml', 'leaves'), ('%2fetc/passwd', 'external')]:
            with self.subTest(target=target):
                self.write(nav=f'<li><a href="{target}">I</a></li><li><a href="second.xhtml">II</a></li>')
                with self.assertRaisesRegex(ValueError, expected):
                    epub.convert_epub(self.path)

    def test_unsafe_duplicate_and_symlink_archive_members_rejected(self):
        for name in ('../outside', '/absolute', 'folder\\escape', 'folder/../escape'):
            with self.subTest(name=name):
                self.write(extra={name: 'bad'})
                with self.assertRaisesRegex(ValueError, 'ZIP member'):
                    epub.convert_epub(self.path)
        self.write()
        with zipfile.ZipFile(self.path, 'a') as archive:
            item = zipfile.ZipInfo('link')
            item.create_system = 3
            item.external_attr = (stat.S_IFLNK | 0o777) << 16
            archive.writestr(item, '/tmp/elsewhere')
        with self.assertRaisesRegex(ValueError, 'symlinks'):
            epub.convert_epub(self.path)
        self.write()
        with zipfile.ZipFile(self.path, 'a') as archive, self.assertWarns(UserWarning):
            archive.writestr('mimetype', 'application/epub+zip')
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            epub.convert_epub(self.path)

    def test_encrypted_book_and_entity_definitions_rejected(self):
        self.write(extra={'META-INF/encryption.xml': '<encryption xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                           '<EncryptedData xmlns="http://www.w3.org/2001/04/xmlenc#"/></encryption>'})
        with self.assertRaisesRegex(ValueError, 'Encrypted'):
            epub.convert_epub(self.path)
        for encoding in ('utf-8', 'utf-16'):
            self.write(extra={'OPS/first.xhtml': ('<?xml version="1.0" encoding="' + encoding + '"?>'
                       '<!DOCTYPE html [<!ENTITY x SYSTEM "file:///etc/passwd">]>'
                       '<html><body><h1>I</h1><p>&x;</p></body></html>').encode(encoding)})
            with self.subTest(encoding=encoding), self.assertRaisesRegex(ValueError, 'entities'):
                epub.convert_epub(self.path)

    def test_external_doctype_is_never_fetched_and_scripts_are_not_imported(self):
        self.write(extra={'OPS/first.xhtml': '<!DOCTYPE html SYSTEM "https://example.test/external.dtd">'
                   '<html><body><h1>I</h1><p>Testo&nbsp;visibile &mdash; oggi.</p><script>window.evil()</script>'
                   '<style>p{display:none}</style></body></html>'})
        with patch('urllib.request.urlopen', side_effect=AssertionError('External DTD fetch')):
            result = epub.convert_epub(self.path)
        self.assertEqual(result['chapters'][0]['text'], 'Testo visibile — oggi.')

    def test_size_compression_and_language_limits(self):
        self.write(extra={'large.txt': 'a' * (2 * 1024 * 1024)})
        with self.assertRaisesRegex(ValueError, 'compression ratio'):
            epub.convert_epub(self.path)
        self.write()
        for setting, value, message in [('MAX_MEMBER', 200, 'expanded size'), ('MAX_ENTRIES', 2, 'too many'),
                                        ('MAX_ARCHIVE', 10, 'too large')]:
            with self.subTest(setting=setting), patch.object(epub, setting, value), self.assertRaisesRegex(ValueError, message):
                epub.convert_epub(self.path)
        self.write(language='en')
        with self.assertRaisesRegex(ValueError, 'Italian'):
            epub.convert_epub(self.path)

    def test_failure_leaves_existing_output_untouched_and_input_cannot_be_overwritten(self):
        self.write(documents={'bad.xhtml': '<p>No headings.</p>'})
        output = self.root / 'book.json'
        output.write_text('existing data')
        with patch('sys.stderr', new=io.StringIO()):
            self.assertEqual(epub.main(['--book', 'hitchhikers-guide', '--input', str(self.path), '--output', str(output)]), 1)
        self.assertEqual(output.read_text(), 'existing data')
        self.write()
        before = self.path.read_bytes()
        with patch('sys.stderr', new=io.StringIO()):
            self.assertEqual(epub.main(['--book', 'hitchhikers-guide', '--input', str(self.path), '--output', str(self.path)]), 1)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.root.glob('.story-epub-*')), [])


if __name__ == '__main__':
    unittest.main()
