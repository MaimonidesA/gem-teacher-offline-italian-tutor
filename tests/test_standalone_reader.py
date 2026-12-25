"""Exercise the phone reader with temporary editions, profiles and synthetic audio."""
import hashlib
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
import zipfile
from unittest.mock import patch

from scripts import align_english_podcast as aligner
from teacher import config, english_dialogue, reader, reader_english
from teacher.server import AppServer
from teacher.store import Store
from teacher.story import BOOK_ID, BOOKS, DIGITAL_GUIDE, StoryLibrary


class ReaderTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        paths = patch.multiple(config, DATA=self.root / 'data', RUNTIME=self.root / 'runtime')
        paths.start()
        self.addCleanup(paths.stop)
        self.addCleanup(reader._export.cache_clear)

    def install(self, key=DIGITAL_GUIDE):
        path = reader.edition_file(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        text = '– Ciao! – disse Ford.\n\n– Partiamo? – rispose Arthur.' if key == DIGITAL_GUIDE else '«Pronti?» disse Harry.'
        path.write_bytes(reader.encode({
            'book_id': key, 'language': 'it',
            'source': {'title': 'Test edition', 'translator': 'Test translator', 'rights': 'Test rights'},
            'chapters': [{'number': n, 'text': text} for n in range(1, BOOKS[key]['chapter_count'] + 1)],
        }))

    def test_only_installed_editions_are_exported_without_learner_overrides(self):
        def ids(personal=False):
            return {b['id'] for b in reader.catalog(personal)['books']}

        self.assertEqual(ids(True), {BOOK_ID})
        self.install()
        self.install('hpmor-1')
        self.assertEqual(ids(), {BOOK_ID, 'hpmor-1'})
        self.assertEqual(ids(True), ids() | {DIGITAL_GUIDE})
        library = StoryLibrary(Store())
        library.import_book({'book_id': DIGITAL_GUIDE, 'replace': True,
                             'chapters': [{'number': 1, 'text': 'Private learner copy'}]})
        library.save_progress({'book_id': DIGITAL_GUIDE, 'chapter': 1, 'notes': 'Private learner note'})
        self.assertEqual(library.chapter(DIGITAL_GUIDE, 1)['sections'][0]['text'], 'Private learner copy')
        data = reader.book_bytes(DIGITAL_GUIDE)
        self.assertNotIn(b'Private learner', data)
        book = json.loads(data)
        self.assertIn('Test translator', book['credit'])
        self.assertEqual(len(book['chapters']), 35)
        first = book['chapters'][0]['sections'][0]
        self.assertEqual(set(first), {'id', 'text', 'roles'})
        self.assertEqual([x['role'] for x in first['roles']], ['ford', 'narrator', 'arthur', 'narrator'])
        manifest = {b['id']: b for b in reader.download_catalog()['books']}
        self.assertNotIn('pageHash', manifest[DIGITAL_GUIDE])
        self.assertRegex(manifest[BOOK_ID]['pageHash'], '^[a-f0-9]{64}$')
        pages = json.loads(reader.book_bytes('hpmor-1'))['chapters']
        expected = hashlib.sha256(b''.join(
            section['text'].encode() + b'\0' for chapter in pages for section in chapter['sections']))
        self.assertEqual(manifest['hpmor-1']['pageHash'], expected.hexdigest())
        page = pages[0]['sections'][0]
        self.assertEqual(page['roles'][0], {'index': 0, 'role': 'harry'})

    def test_installer_contains_only_catalog_and_optional_public_certificate(self):
        self.install()
        epub = reader.edition_file('hpmor-en-1')
        epub.parent.mkdir(parents=True)
        epub.touch()
        audio = b'ID3-example'
        mp3 = reader_english.audio_path('1')
        mp3.parent.mkdir(parents=True)
        mp3.write_bytes(audio)
        timing = {'id': '1', 'size': len(audio), 'audio': hashlib.sha256(audio).hexdigest(),
                  'version': 1, 'marks': [[0, 100, 1, 0, 0]]}
        mp3.with_suffix('.json').write_bytes(reader.encode(timing))
        reader_english.audio_path('2-3').with_suffix('.json').write_bytes(reader.encode(timing))
        public, personal = self.root / 'public', self.root / 'personal'
        teacher = 'https://192.168.1.50:8123'
        certificate = config.DATA / 'tls/phone-ca.crt'
        certificate.parent.mkdir(parents=True)
        certificate.write_bytes(b'public certificate')
        certificate.with_suffix('.key').write_bytes(b'private test data')
        edition = [('Example', '“Come along,” Hermione said.')] * 122
        with patch.object(reader_english, '_edition', return_value=edition), \
                patch.dict(reader_english._SIZES, {'1': len(audio)}), \
                patch.object(reader_english, 'fetch_episode', side_effect=AssertionError('Unexpected download')):
            reader.export_assets(public, teacher_url=teacher)
            reader.export_assets(personal, personal=True, teacher_url=teacher)
            final = json.loads(reader.book_bytes('hpmor-en-6'))['chapters'][-1]
            self.assertEqual(final['original_number'], 122)
            self.assertEqual(final['sections'][0]['text'], edition[-1][1])
            self.assertEqual(final['sections'][0]['roles'][0], {'index': 0, 'role': 'girl'})
        for folder in (personal, public):
            raw = (folder / 'data/catalog.json').read_bytes()
            catalog = json.loads(raw)
            self.assertNotIn(edition[-1][1].encode(), raw)
            self.assertNotIn(b'private test data', raw)
            self.assertEqual(catalog['version'], 2)
            self.assertEqual(catalog['teacher'], teacher if folder == personal else '')
            files = {f.relative_to(folder).as_posix() for f in folder.rglob('*') if f.is_file()}
            if folder == public:
                self.assertEqual(files, {'data/catalog.json'})
                self.assertEqual(catalog['books'], [])
                continue
            self.assertEqual(files, {'data/catalog.json', 'teacher-ca.crt'})
            self.assertEqual((folder / 'teacher-ca.crt').read_bytes(), certificate.read_bytes())
            books = {b['id']: b for b in catalog['books']}
            self.assertTrue(reader_english.VOLUMES.keys() <= books.keys())
            self.assertTrue(books[DIGITAL_GUIDE]['private'])
            for key in reader_english.VOLUMES:
                self.assertRegex(books[key]['pageHash'], '^[a-f0-9]{64}$')
            episodes = books['hpmor-en-1']['episodes']
            self.assertEqual([e['id'] for e in episodes], ['1'])
            self.assertNotIn('url', episodes[0])
            self.assertEqual(episodes[0]['audio'], timing['audio'])
            self.assertEqual(episodes[0]['trackHash'], hashlib.sha256(reader.encode(timing)).hexdigest())
        with self.assertRaises(ValueError):
            reader.export_assets(personal, personal=False)
        certificate.write_bytes(b'-----BEGIN PRIVATE KEY-----')
        with self.assertRaises(ValueError):
            reader.export_assets(self.root / 'bad-certificate', personal=True)

    def test_italian_media_requires_both_files_and_matching_book_fingerprint(self):
        self.install()
        book = DIGITAL_GUIDE
        key = 'it-' + book + '-1-0-123456abcdef'
        folder = config.DATA / 'reader/it/audio'
        folder.mkdir(parents=True)
        track = folder / (key + '.json')
        mp3 = folder / (key + '.mp3')
        audio = b'ID3-audio'
        digest = hashlib.sha256(audio).hexdigest()
        timing = reader.encode(dict(version=1, id=key, size=len(audio), audio=digest, marks=[[100, 250, 1, 0, 1]]))
        episode = dict(id=key, voice='cast', audio=digest, size=len(audio), trackSize=len(timing),
                       trackHash=hashlib.sha256(timing).hexdigest(), chapters=[1], firstPage=0,
                       lastPage=0, label='Chapter 1', partial=False)
        manifest = folder.parent / (book + '.json')
        expected = hashlib.sha256(reader.book_bytes(book)).hexdigest()
        manifest.write_bytes(reader.encode(dict(book=book, sha256=expected, episodes=[episode])))
        self.start_server()

        def episodes():
            catalog = json.loads(self.request('/reader/data/catalog.json')[2])
            return next(b for b in catalog['books'] if b['id'] == book)['episodes']

        self.assertEqual(episodes(), [])
        mp3.write_bytes(audio)
        self.assertEqual(episodes(), [])
        track.write_bytes(timing)
        self.assertEqual(episodes(), [episode])
        self.assertEqual(self.request('/reader/audio/' + key + '.mp3', Range='bytes=4-8')[2], b'audio')
        self.assertEqual(self.request('/reader/tracks/' + key + '.json')[2], timing)
        manifest.write_bytes(reader.encode(dict(book=book, sha256='0' * 64, episodes=[episode])))
        self.assertEqual(episodes(), [])
        self.assertIn(self.request('/reader/audio/' + key + '.mp3')[0], (400, 404))
        self.assertIn(self.request('/reader/tracks/' + key + '.json')[0], (400, 404))

    def start_server(self):
        server = AppServer(('127.0.0.1', 0))
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port = server.server_port

    def request(self, route, payload=None, **headers):
        connection = http.client.HTTPConnection('127.0.0.1', self.port, timeout=5)
        try:
            if payload is None:
                connection.request('GET', route, headers=headers)
            else:
                headers['Content-Type'] = 'application/json'
                connection.request('POST', route, reader.encode(payload), headers)
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    def test_lan_routes_serve_local_editions_and_seekable_recording(self):
        self.install()
        self.start_server()
        self.assertEqual(self.request('/reader/')[0], 200)
        catalog = json.loads(self.request('/reader/data/catalog.json')[2])
        self.assertIn(DIGITAL_GUIDE, [b['id'] for b in catalog['books']])
        self.assertEqual(self.request('/reader/data/' + DIGITAL_GUIDE + '.json')[2], reader.book_bytes(DIGITAL_GUIDE))
        self.assertEqual(json.loads(self.request('/reader/tracks/1.json')[2])['marks'], [])
        self.assertEqual(self.request('/reader/audio/1.mp3')[0], 404)
        audio = reader_english.audio_path('1')
        audio.parent.mkdir(parents=True, exist_ok=True)
        audio.write_bytes(b'ID3abcde')
        timing = {'id': '1', 'size': reader_english.list_episodes()[0]['size'], 'marks': [[0, 100, 1, 0, 0]]}
        for stale in (dict(timing, id='2-3'), dict(timing, size=1), timing):
            audio.with_suffix('.json').write_bytes(reader.encode(stale))
            marks = json.loads(self.request('/reader/tracks/1.json')[2])['marks']
            self.assertEqual(marks, timing['marks'] if stale == timing else [])
        status, headers, body = self.request('/reader/audio/1.mp3', Range='bytes=3-5')
        self.assertEqual((status, headers['Content-Type'], body), (206, 'audio/mpeg', b'abc'))
        self.assertEqual(headers['Content-Range'], 'bytes 3-5/8')
        with patch.object(reader_english, 'fetch_episode', return_value=audio) as fetch:
            status, _, body = self.request('/api/reader/download', {'id': '1'})
            self.assertEqual((status, json.loads(body)['size']), (200, 8))
            fetch.assert_called_once_with('1')

    def test_public_installer_contains_only_current_reader_assets_and_an_empty_catalog(self):
        root = Path(__file__).resolve().parents[1]
        public = root / 'resources/reader/Parliamo-Reader.apk'
        source = root / 'web/reader'
        expected = {'assets/reader/' + f.name: f.read_bytes() for f in source.iterdir()
                    if f.suffix in ('.html', '.js', '.css', '.webmanifest', '.svg')
                    and f.stem not in ('sw', 'install')}
        with zipfile.ZipFile(public) as apk:
            catalog = 'assets/reader/data/catalog.json'
            self.assertEqual(json.loads(apk.read(catalog)), {'version': 2, 'teacher': '', 'books': []})
            self.assertEqual(set(f for f in apk.namelist() if f.startswith('assets/')),
                             set(expected) | {catalog})
            for name, body in expected.items():
                self.assertEqual(hashlib.sha256(apk.read(name)).digest(), hashlib.sha256(body).digest(), name)
            self.assertFalse(any(f.lower().endswith(('.key', '.crt', '.p12', '.jks', '.keystore',
                                                     '.mp3', '.epub', '.wav', '.pdf')) for f in apk.namelist()))

    def test_installer_prefers_paired_apk_and_falls_back_to_generic_build(self):
        self.start_server()
        generic = self.root / 'resources/reader/Parliamo-Reader.apk'
        paired = config.DATA / 'reader' / reader.PERSONAL_APK
        with patch.object(config, 'ROOT', self.root):
            self.assertEqual(self.request('/reader/android.apk')[0], 404)
            self.assertEqual(json.loads(self.request('/reader/install.json')[2]), {'android': False, 'paired': False})
            for path, body in ((generic, b'generic apk'), (paired, b'paired apk')):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(body)
                self.assertEqual(reader.installer(), path)
                self.assertEqual(json.loads(self.request('/reader/install.json')[2]),
                                 {'android': True, 'paired': path == paired})
                code, headers, data = self.request('/reader/android.apk')
                self.assertEqual((code, data), (200, body))
                self.assertEqual(headers['Content-Type'], 'application/vnd.android.package-archive')

    def test_lan_routes_reject_unlisted_assets_and_cross_origin_requests(self):
        self.start_server()
        with patch.object(reader_english, '_download') as network:
            for path in ('/reader/data/profiles.json', '/reader/data/hpmor-1.json',
                         '/reader/audio/unknown.mp3', '/reader/tracks/unknown.json'):
                with self.subTest(path=path):
                    status, _, body = self.request(path)
                    self.assertIn(status, (400, 404))
                    self.assertNotIn(str(config.DATA).encode(), body)
            self.assertEqual(self.request('/api/reader/download', {'id': 'unknown'})[0], 400)
            origin = 'https://example.invalid'
            self.assertEqual(self.request('/reader/data/catalog.json', Origin=origin)[0], 403)
            self.assertEqual(self.request('/api/reader/download', {'id': '1'}, Origin=origin)[0], 403)
            network.assert_not_called()


class EnglishDialogueTests(unittest.TestCase):
    def test_speaker_in_the_last_sentence_and_recipient_after_the_verb(self):
        page = {'text': 'Harry was late. Hermione sighed. “Again?”\n“Sorry,” Harry said.\n“Sit,” she said to Harry.'}
        roles = [c['role'] for c in english_dialogue.role_starts([page], page)]
        self.assertEqual(roles, ['narrator', 'girl', 'harry', 'narrator', 'girl', 'narrator'])

    def test_parent_conversation_and_alternation_across_pages(self):
        pages = [{'text': '“Ready?” Michael asked Petunia.\n“Almost,” said his mother.\n“Dad! Mum!”'},
                 {'text': 'Harry smiled. “Wait.”\n“Why?”\n“Look,” he said, “there!”'}]
        def roles(page):
            return [(c['index'], c['role']) for c in english_dialogue.role_starts(pages, page)]
        self.assertEqual(roles(pages[1]), [(0, 'narrator'), (2, 'harry'), (3, 'woman'), (4, 'harry'),
                                          (5, 'narrator'), (7, 'harry')])
        self.assertEqual(roles(pages[0]), [(0, 'man'), (1, 'narrator'), (4, 'woman'), (5, 'narrator'), (8, 'harry')])

    def test_speaker_beats_addressee_and_continues_across_split_quote(self):
        pages = [{'text': '“Harry,” Hermione said, “this is a'},
                 {'text': 'very long sentence.”\n“Go on,” said Harry’s father.'},
                 {'text': 'An ordinary “quoted term” stays in narration.'}]
        self.assertEqual(english_dialogue.role_starts(pages, pages[1]),
                         [{'index': 0, 'role': 'girl'}, {'index': 3, 'role': 'man'}, {'index': 5, 'role': 'narrator'}])
        self.assertEqual(english_dialogue.role_starts(pages, pages[2]), [{'index': 0, 'role': 'narrator'}])


class PodcastAlignmentTests(unittest.TestCase):
    def test_ctc_collapses_repeated_frames_and_respects_blanks_and_silence(self):
        def recognize(frames):
            return list(aligner.recognize(aligner.VOCAB.index(c) for c in frames))
        self.assertEqual(recognize('bbo_ok||cat'), [('book', 0, 120), ('cat', 160, 220)])
        self.assertEqual(recognize('a' + '_' * 35 + 'b'), [('a', 0, 20), ('b', 720, 740)])
        self.assertEqual(recognize('__|||__'), [])

    def test_shared_episode_keeps_chapter_page_and_original_token_offsets(self):
        books = [{'id': 'one', 'chapters': [{'number': 1, 'original_number': 1}, {'number': 2, 'original_number': 2}]},
                 {'id': 'two', 'chapters': [{'number': 1, 'original_number': 3}]}]
        chapters = [{'sections': [{'text': 'One — two!'}, {'text': 'Three'}]}, {'sections': [{'text': 'Four five'}]}]
        with patch.object(reader_english, 'list_books', return_value=books), \
                patch.object(reader_english, 'get_chapter', side_effect=chapters) as get:
            words = list(aligner.chapter_words({'chapters': [2, 3]}))
        self.assertEqual([c.args for c in get.call_args_list], [('one', 2), ('two', 1)])
        self.assertEqual(words, [('one', 2, 0, 0), ('two', 2, 0, 2), ('three', 2, 1, 0),
                                 ('four', 3, 0, 0), ('five', 3, 0, 1)])
        marks = aligner.align(words, self.heard('credits one two three four five music'))
        self.assertEqual([m[2:] for m in marks], [list(w[1:]) for w in words])
        self.assertTrue(all(0 <= a[0] < a[1] <= b[0] < b[1] for a, b in zip(marks, marks[1:])))

    @staticmethod
    def heard(text):
        return [(word, 300 * i, 300 * i + 180) for i, word in enumerate(text.split())]

    def test_split_episode_marks_only_verified_words_and_skips_coincidences(self):
        text = 'intro a b c d lost gap extra e f g h outro'
        words = [(word, 1, 0, i) for i, word in enumerate(text.split())]
        self.assertEqual(aligner.align(words, self.heard('credits a b c title')), [])
        marks = aligner.align(words, self.heard('credits a b c d other gap noise e f g h music'))
        self.assertEqual([m[-1] for m in marks], [1, 2, 3, 4, 6, 8, 9, 10, 11])
        self.assertEqual([m[-1] for m in aligner.align(words, self.heard('e f g h'))], [8, 9, 10, 11])

    def test_index_requires_enough_matches_and_refreshes_when_text_or_audio_changes(self):
        words = [(f'word{i}', 1, 0, i) for i in range(21)]
        heard = self.heard(' '.join(w[0] for w in words))
        with tempfile.TemporaryDirectory() as temp, patch.object(aligner, 'chapter_words', return_value=words), \
                patch.object(aligner, 'frames') as frames, patch.object(aligner, 'recognize', return_value=heard):
            mp3 = Path(temp) / '1.mp3'
            mp3.write_bytes(b'audio')
            def prepare():
                aligner.prepare(None, {'id': '1'}, mp3)
                return json.loads(mp3.with_suffix('.json').read_bytes())
            first = prepare()
            self.assertEqual(len(first['marks']), 21)
            self.assertEqual(prepare(), first)
            self.assertEqual(frames.call_count, 1)
            for stale in (dict(first, id='2-3'), dict(first, size=1)):
                mp3.with_suffix('.json').write_bytes(reader.encode(stale))
                self.assertEqual(prepare(), first)
            words.pop()
            words.pop()
            self.assertEqual(prepare()['marks'], [])
            mp3.write_bytes(b'changed audio')
            self.assertNotEqual(prepare()['audio'], first['audio'])
            self.assertEqual(frames.call_count, 5)
