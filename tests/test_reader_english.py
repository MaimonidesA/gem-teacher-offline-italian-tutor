import hashlib
import io
from email.message import Message
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.request import Request
import zipfile

from teacher import config, reader_english as books


def fixture_epub():
    """Original, minimal fixture with the split numbering of the pinned release."""
    data = io.BytesIO()
    with zipfile.ZipFile(data, 'w') as archive:
        archive.writestr('mimetype', 'application/epub+zip')
        for index in range(3, 127):
            number = index - (2 if index < 102 else 3)
            body = ('<h1>Volume heading</h1>' if index == 102 else
                    f'<h2>{number}. Lesson {number}</h2><p>Section {number}.</p>')
            if index == 3:
                body += '<p>' + 'This is a longer sentence. ' * 60 + '</p>'
            archive.writestr(f'hpmor_split_{index:03d}.html', f'<html><body>{body}</body></html>')
    return data.getvalue()


def response(data, content_type='audio/mpeg'):
    stream = io.BytesIO(data)
    stream.status = 200
    stream.headers = Message()
    stream.headers['Content-Type'] = content_type
    return stream


class EnglishReaderTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        patcher = patch.object(config, 'DATA', Path(temp.name))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(books._cached_edition.cache_clear)

    def test_import_six_books_uses_original_numbers_and_no_network_after_install(self):
        epub = fixture_epub()
        with patch.object(books, 'EPUB_SIZE', len(epub)), \
                patch.object(books, 'EPUB_HASH', hashlib.sha256(epub).hexdigest()), \
                patch.object(books._downloader, 'open', return_value=response(epub)) as get:
            self.assertEqual(books.list_books(), [])
            get.assert_not_called()
            path = books.install()
            self.assertEqual(path, books.install())
            catalog = books.list_books()
            self.assertEqual([len(b['chapters']) for b in catalog], [21, 16, 27, 21, 14, 23])
            self.assertEqual([c['original_number'] for b in catalog for c in b['chapters']], list(range(1, 123)))
            first = books.get_chapter('hpmor-en-1', 1)
            self.assertGreater(len(first['sections']), 1)
            self.assertTrue(all(0 < len(s['text']) <= 900 for s in first['sections']))
            self.assertEqual(first['sections'][0]['id'], 'c1-s1')
            self.assertEqual(first['episodes'][0]['id'], '1')
            exam = books.get_chapter('hpmor-en-6', 14)
            self.assertEqual(exam['original_number'], 113)
            self.assertEqual(exam['sections'][0]['text'], 'Section 113.\n\nSection 114.')
            self.assertEqual(books.get_chapter('hpmor-en-6', 23)['title'], 'Lesson 123')
            get.assert_called_once_with(books.EDITION, timeout=60)

    def test_unverified_or_interrupted_edition_is_not_published_over_a_local_copy(self):
        with patch.object(books, 'EPUB_SIZE', 4), \
                patch.object(books._downloader, 'open', return_value=response(b'fake')) as get:
            with self.assertRaisesRegex(ValueError, 'Wrong English'):
                books.install()
            path = books._epub_path()
            self.assertFalse(path.exists())
            path.write_bytes(b'local')
            with self.assertRaises(ValueError):
                books.install()
            self.assertEqual(path.read_bytes(), b'local')
            self.assertEqual(get.call_count, 1)

    def test_podcast_index_keeps_combined_split_and_bonus_episodes_separate(self):
        episodes = books.list_episodes()
        self.assertEqual(len({e['id'] for e in episodes}), 144)
        self.assertEqual({n for e in episodes for n in e['chapters']}, set(range(1, 123)) - {11})
        self.assertTrue(all(e['url'].startswith(books.MEDIA) and e['size'] > 0 for e in episodes))
        self.assertEqual([e['id'] for e in episodes if 21 in e['chapters']], ['21a', '21b-22a'])
        self.assertEqual([e['id'] for e in episodes if 22 in e['chapters']], ['21b-22a', '22b'])
        self.assertEqual([e['id'] for e in episodes if e['partial']], ['64a', '64b', '64c'])
        self.assertTrue(books._episode('32')['url'].endswith('/Interlude_xmas.mp3'))
        self.assertEqual([e['id'] for e in episodes if 122 in e['chapters']], ['122a', '122b', '122c'])

    def test_ids_are_allowlisted_and_redirects_cannot_switch_podcast_servers(self):
        with patch.object(books._downloader, 'open') as get:
            for key in ('../1', 'http://example.org/', '1.mp3', '', '11', 1, None, ['1']):
                with self.assertRaises(ValueError):
                    books.fetch_episode(key)
            for key, number in [('fake', 1), ('hpmor-en-2', True), ('hpmor-en-1', 22), ('hpmor-en-6', 0)]:
                with self.assertRaises(ValueError):
                    books.get_chapter(key, number)
            get.assert_not_called()
        with self.assertRaises(ValueError):
            books._DownloadRedirect().redirect_request(Request(books._episode('1')['url']), None,
                                                       302, 'Found', {}, 'https://other.invalid/')

    def test_recordings_follow_verified_print_boundaries(self):
        episodes = {e['id']:e['chapters'] for e in books.list_episodes()}
        self.assertEqual(episodes['31'], [30, 31])
        self.assertEqual(episodes['34'], [33])
        self.assertEqual(episodes['35a'], [34])
        self.assertEqual(episodes['35b'], [34, 35])
        self.assertEqual(episodes['40'], [39, 40])
        self.assertEqual(episodes['44'], [43, 44])

    def test_resume_only_for_matching_media_and_byte_range(self):
        cut = response(b'ID3')
        cut.headers['ETag'] = '"one"'
        other = response(b'xy')
        other.status = 206
        other.headers['Content-Range'] = 'bytes 3-4/5'
        other.headers['ETag'] = '"two"'
        rest = response(b'yz')
        rest.status = 206
        rest.headers['Content-Range'] = 'bytes 3-4/5'
        rest.headers['ETag'] = '"one"'
        with patch.dict(books._SIZES, {'1':5}), patch.object(books._downloader, 'open', side_effect=[cut,other,rest]) as get:
            with self.assertRaisesRegex(ValueError, 'interrupted'):
                books.fetch_episode('1')
            self.assertFalse(books.audio_path('1').exists())
            with self.assertRaisesRegex(ValueError, 'range'):
                books.fetch_episode('1')
            self.assertEqual(books.fetch_episode('1').read_bytes(), b'ID3yz')
            req = get.call_args.args[0]
            self.assertEqual(req.get_header('Range'), 'bytes=3-')
            self.assertEqual(req.get_header('If-range'), '"one"')
            self.assertEqual(list(books.audio_path('1').parent.glob('*.part')), [])

    def test_download_is_bounded_atomic_and_cached_without_an_internet_connection(self):
        with patch.dict(books._SIZES, {'1': 5}), patch.object(books._downloader, 'open') as get:
            for data in (b'ID3', b'ID3xxx', b'html!'):
                get.return_value = response(data)
                with self.assertRaises(ValueError):
                    books.fetch_episode('1')
                self.assertFalse(books.audio_path('1').exists())
            get.return_value = response(b'ID3xx', 'text/html')
            with self.assertRaises(ValueError):
                books.fetch_episode('1')
            get.return_value = response(b'ID3xx')
            path = books.fetch_episode('1')
            self.assertEqual(path.read_bytes(), b'ID3xx')
            get.reset_mock()
            self.assertEqual(books.fetch_episode('1'), path)
            get.assert_not_called()
