import http.client
import io
from pathlib import Path
import tempfile
import threading
import unittest
import wave
from unittest.mock import patch

from teacher import config
from teacher.server import AppServer


class AudioHTTPRangeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        data = patch.object(config, 'DATA', Path(temporary.name))
        data.start()
        self.addCleanup(data.stop)
        output = io.BytesIO()
        with wave.open(output, 'wb') as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(16000)
            audio.writeframes(bytes(range(256)) * 750)
        self.audio = output.getvalue()
        self.paths = []
        self.files = []
        for route, folder in (('audio', 'speech'), ('story-audio', 'story/audio')):
            file = config.DATA / folder / ('a' * 64 + '.wav')
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(self.audio)
            self.paths.append('/' + route + '/' + file.name)
            self.files.append(file)
        self.server = AppServer(('127.0.0.1', 0))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.close_server)

    def close_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def get(self, path, headers=None):
        connection = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        try:
            connection.request('GET', path, headers=headers or {})
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    def test_full_wav_streams_with_bounded_reads_and_advertises_seeking(self):
        original_open = Path.open
        reads = []

        class Reader:
            def __init__(inner, source):
                inner.source = source

            def __enter__(inner):
                return inner

            def __exit__(inner, *args):
                inner.source.close()

            def fileno(inner):
                return inner.source.fileno()

            def seek(inner, position):
                return inner.source.seek(position)

            def read(inner, size=-1):
                self.assertGreater(size, 0)
                self.assertLessEqual(size, 64 * 1024)
                reads.append(size)
                return inner.source.read(size)

        def guarded_open(file, *args, **kwargs):
            source = original_open(file, *args, **kwargs)
            return Reader(source) if file in self.files and args == ('rb',) else source

        with patch.object(Path, 'read_bytes', side_effect=AssertionError('Audio must not be loaded wholly into memory')), \
                patch.object(Path, 'open', guarded_open):
            for path in self.paths:
                with self.subTest(path=path):
                    status, headers, body = self.get(path)
                    self.assertEqual(status, 200)
                    self.assertEqual(headers['Accept-Ranges'], 'bytes')
                    self.assertEqual(headers['Content-Type'], 'audio/wav')
                    self.assertEqual(int(headers['Content-Length']), len(self.audio))
                    self.assertNotIn('Content-Range', headers)
                    self.assertEqual(body, self.audio)
        self.assertGreater(len(reads), 2)

    def test_single_ranges_return_exact_bytes_and_complete_length_metadata(self):
        size = len(self.audio)
        examples = [('bytes=0-43', 0, 43), ('bytes=64000-131100', 64000, 131100),
                    ('bytes=160000-', 160000, size - 1), ('bytes=-37', size - 37, size - 1),
                    ('bytes=0-999999', 0, size - 1), ('bytes=-999999', 0, size - 1),
                    ('bytes=1-1', 1, 1), ('BYTES=10-20', 10, 20)]
        for path in self.paths:
            for requested, start, end in examples:
                with self.subTest(path=path, requested=requested):
                    status, headers, body = self.get(path, {'Range': requested})
                    self.assertEqual(status, 206)
                    self.assertEqual(headers['Accept-Ranges'], 'bytes')
                    self.assertEqual(headers['Content-Range'], f'bytes {start}-{end}/{size}')
                    self.assertEqual(int(headers['Content-Length']), end - start + 1)
                    self.assertEqual(body, self.audio[start:end + 1])
                    self.assertEqual(headers['X-Content-Type-Options'], 'nosniff')

    def test_unsatisfiable_malformed_and_multiple_ranges_are_empty_416(self):
        requests = [f'bytes={len(self.audio)}-', 'bytes=999999-', 'bytes=12-3', 'bytes=-0',
                    'bytes=-', 'bytes=abc-def', 'bytes=0-1,4-5', 'items=0-1',
                    'bytes=' + '9' * 200 + '-', 'bytes=+1-3']
        for path in self.paths:
            for requested in requests:
                with self.subTest(path=path, requested=requested):
                    status, headers, body = self.get(path, {'Range': requested})
                    self.assertEqual(status, 416)
                    self.assertEqual(headers['Content-Range'], f'bytes */{len(self.audio)}')
                    self.assertEqual(headers['Accept-Ranges'], 'bytes')
                    self.assertEqual(headers['Content-Length'], '0')
                    self.assertEqual(body, b'')

    def test_zero_length_file_and_unverifiable_if_range(self):
        empty = self.files[0].with_name('b' * 64 + '.wav')
        empty.write_bytes(b'')
        status, headers, body = self.get('/audio/' + empty.name, {'Range': 'bytes=0-'})
        self.assertEqual((status, headers['Content-Range'], body), (416, 'bytes */0', b''))
        status, headers, body = self.get('/audio/' + empty.name)
        self.assertEqual((status, headers['Content-Length'], body), (200, '0', b''))
        for path in self.paths:
            # There is no ETag or Last-Modified validator to compare, so send all bytes.
            status, headers, body = self.get(path, {'Range': 'bytes=0-1', 'If-Range': '"old-version"'})
            self.assertEqual(status, 200)
            self.assertNotIn('Content-Range', headers)
            self.assertEqual(body, self.audio)

    def test_duplicate_range_headers_are_rejected(self):
        connection = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        try:
            connection.putrequest('GET', self.paths[0])
            connection.putheader('Range', 'bytes=0-1')
            connection.putheader('Range', 'bytes=4-5')
            connection.endheaders()
            response = connection.getresponse()
            self.assertEqual(response.status, 416)
            self.assertEqual(response.read(), b'')
        finally:
            connection.close()

    def test_ranges_preserve_local_access_and_file_boundaries(self):
        for headers in ({'Host': 'evil.example'}, {'Origin': 'http://evil.example'}, {'Sec-Fetch-Site': 'cross-site'}):
            for path in self.paths:
                self.assertEqual(self.get(path, {**headers, 'Range': 'bytes=0-1'})[0], 403)
        for path in ('/audio/../teacher/config.py', '/story-audio/../../tls/ca.key',
                     '/audio/nested/' + self.files[0].name, '/story-audio/../' + self.files[1].name,
                     '/audio/' + 'c' * 64 + '.wav', '/story-audio/not-a-hash.wav'):
            with self.subTest(path=path):
                self.assertEqual(self.get(path, {'Range': 'bytes=0-1'})[0], 404)
        status, headers, body = self.get('/story.js', {'Range': 'bytes=0-1'})
        self.assertEqual(status, 200)
        self.assertNotIn('Accept-Ranges', headers)
        self.assertEqual(body, (config.ROOT / 'web/story.js').read_bytes())


if __name__ == '__main__':
    unittest.main()
