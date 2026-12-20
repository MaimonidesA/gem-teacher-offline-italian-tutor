import base64
import hashlib
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import wave
from unittest.mock import patch
from teacher import config, engine, hpmor
from teacher.server import AppServer, TURN_LOCK
from teacher.store import Store


class StoryHTTPTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.data = patch.object(config, 'DATA', Path(self.temp.name))
        self.data.start()
        self.store = Store()
        self.server = AppServer(('127.0.0.1', 0), self.store)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f'http://127.0.0.1:{self.server.server_port}'
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join()
        self.data.stop(); self.temp.cleanup()

    def call(self, path, body=None, profile='default', headers=None):
        req = urllib.request.Request(self.url + path, data=json.dumps(body).encode() if body is not None else None,
            headers={'Content-Type': 'application/json', 'X-Parliamo-Profile': profile, **(headers or {})})
        with self.opener.open(req) as response:
            return json.load(response)

    def test_local_omnibus_links_only_serve_exact_verified_files(self):
        folder = config.DATA / 'story/downloads/hpmor'
        folder.mkdir(parents=True)
        for ext, mime in [('pdf', 'application/pdf'), ('epub', 'application/epub+zip')]:
            content = b'A test document'
            path = folder / ('italiano.' + ext)
            path.write_bytes(content)
            url = self.url + '/story/hpmor.' + ext
            with patch.dict(hpmor.FILES, {ext: ('id', len(content), hashlib.sha256(content).hexdigest())}):
                with self.opener.open(url) as response:
                    self.assertEqual(response.headers['Content-Type'], mime)
                    self.assertEqual(response.read(), content)
                path.write_bytes(b'X' * len(content))
                with self.assertRaises(urllib.error.HTTPError) as error:
                    self.opener.open(url)
                self.assertEqual(error.exception.code, 404)

    def test_teacher_speech_removes_formatting_and_keeps_requested_voice(self):
        output = config.DATA / ('a' * 64 + '.wav')
        for language, text, expected in (
                ('fr', '**Remis**', 'Remis'),
                ('fr', '**Voici** le sens de `cette expression`.', 'Voici le sens de cette expression.'),
                ('it', '*Avevo* sei anni.', 'Avevo sei anni.'),
                ('en', '## Meaning\n- Read [this phrase](https://example.test).', 'Meaning\nRead this phrase.')):
            with self.subTest(language=language), patch.object(self.server.speech, 'synthesize', return_value=output) as synthesize:
                result = self.call('/api/speech', {'text': text, 'language': language, 'teacher': 'sofia'})
                self.assertEqual(result['url'], '/audio/' + output.name)
                synthesize.assert_called_once_with(expected, language, self.store.settings()['speech_rate'], teacher='sofia')
        with patch.object(self.server.speech, 'synthesize', side_effect=AssertionError('Empty speech must not synthesize')):
            with self.assertRaises(urllib.error.HTTPError) as error:
                self.call('/api/speech', {'text': '***', 'language': 'fr'})
            self.assertEqual(error.exception.code, 400)

    def test_routes_profile_isolation_and_export(self):
        self.assertEqual(self.call('/api/story')['books'][0]['ready_chapters'], 27)
        with patch.object(self.server.speech, 'synthesize', side_effect=AssertionError('Status must not synthesize')):
            offline = self.call('/api/story/offline')
        self.assertEqual(offline['sections'], 112)
        self.assertEqual(offline['audio_ready'], 0)
        self.assertFalse(offline['ready'])
        self.assertTrue(self.call('/api/story/chapter?number=27')['sections'])
        self.call('/api/story/progress', {'chapter': 1, 'answers': {'c1-q1': {'answer': 'Un cappello.', 'feedback': 'Correct.', 'language': 'en'}}})
        other = self.call('/api/profiles', {'name': 'Another reader', 'base': 'en'})
        self.assertEqual(self.call('/api/story/chapter?number=1', profile=other['id'])['progress']['answers'], {})
        exported = self.call('/api/export')['story']
        self.assertEqual(exported['progress'][0]['content']['answers']['c1-q1']['answer'], 'Un cappello.')
        for path in ['/api/story/chapter?number=28', '/api/story/chapter?number=bad', '/api/story/chapter?book_id=missing']:
            with self.assertRaises(urllib.error.HTTPError) as error:
                self.call(path)
            self.assertEqual(error.exception.code, 400)
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.call('/api/story', headers={'Origin': 'http://evil.example'})
        self.assertEqual(error.exception.code, 403)

    def test_model_busy_and_failed_response_recover_without_losing_answers(self):
        TURN_LOCK.acquire()
        try:
            with self.assertRaises(urllib.error.HTTPError) as error:
                self.call('/api/story/help', {'chapter': 1, 'action': 'explain'})
            self.assertEqual(error.exception.code, 409)
        finally:
            TURN_LOCK.release()
        with patch.object(engine, 'model_info', return_value={}), patch.object(engine, 'query', return_value={'message': {'content': 'broken'}}):
            with self.assertRaises(urllib.error.HTTPError):
                self.call('/api/story/help', {'chapter': 1, 'action': 'explain'})
        self.assertFalse(TURN_LOCK.locked())
        self.assertEqual(self.call('/api/export')['story']['exchanges'], [])

    def test_live_turn_is_local_read_only_and_rejects_stale_or_extra_input(self):
        output = io.BytesIO()
        with wave.open(output, 'wb') as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(16000)
            audio.writeframes(b'\x00\x10\x00\xf0' * 8000)
        endpoint = '/api/story/live'
        chapter = self.call('/api/story/chapter?number=1')
        request = {'book_id': 'little-prince', 'chapter': 1, 'section_id': chapter['sections'][0]['id'],
                   'audio': base64.b64encode(output.getvalue()).decode()}
        before = self.call('/api/export')['story']
        with patch.object(engine, 'model_info', side_effect=AssertionError('Reject before listening')):
            for extra in ({'section_id': 'c2-s1'}, {'question_id': chapter['sections'][1]['questions'][0]['id']},
                          {'audio': 'YQ=='}, {'audio': None}, {'action': 'next'}, {'text': 'continue'}):
                with self.subTest(extra=extra), self.assertRaises(urllib.error.HTTPError) as error:
                    self.call(endpoint, {**request, **extra})
                self.assertEqual(error.exception.code, 400)
                self.assertFalse(TURN_LOCK.locked())
        with TURN_LOCK, self.assertRaises(urllib.error.HTTPError) as busy:
            self.call(endpoint, request)
        self.assertEqual(busy.exception.code, 409)

        # A spurious model-supplied action must be ignored, even when it conflicts with the transcript.
        heard = {'heard': 'Un cappello.', 'action': 'next', 'heard_language': 'it'}
        with patch.object(engine, 'model_info', return_value={'capabilities': ['audio']}), \
                patch.object(engine, 'story_query', return_value={'message': {'content': json.dumps(heard)}}) as query:
            result = self.call(endpoint, {**request, 'question_id': chapter['questions'][0]['id']})
        query.assert_called_once()
        self.assertEqual(result, {'action': 'answer', 'text': 'Un cappello.'})
        self.store.update_settings({'audio_mode': 'whisper'})
        with patch.object(engine, 'model_info', side_effect=AssertionError('No model required')), \
                patch('teacher.speech.transcribe', return_value='Pagina precedente.') as listen:
            self.assertEqual(self.call(endpoint, request), {'action': 'previous', 'text': 'Pagina precedente.'})
        listen.assert_called_once_with(output.getvalue(), 'auto')
        self.assertEqual(self.call('/api/export')['story'], before)
        self.assertFalse(TURN_LOCK.locked())

    def test_selected_phrase_help_returns_attribution_and_rejects_stale_selection(self):
        self.call('/api/story/import', {'replace': True, 'chapters': [
            {'number': 1, 'text': 'Il gatto osservava la luna.'}]})
        request = {'chapter': 1, 'section_id': 'c1-s1', 'action': 'explain',
                   'selected_text': 'osservava', 'text': 'Which tense is this?', 'language': 'en'}
        response = {'message': {'content': '{"text":"It is the imperfect tense.","heard":""}'}}
        with patch.object(engine, 'model_info', return_value={}), patch.object(engine, 'query', return_value=response):
            result = self.call('/api/story/help', request)
        self.assertEqual(result['selected_text'], 'osservava')
        self.assertEqual(result['language'], 'en')
        before = self.call('/api/export')['story']
        with patch.object(engine, 'model_info', side_effect=AssertionError('Reject before model')):
            with self.assertRaises(urllib.error.HTTPError) as error:
                self.call('/api/story/help', {**request, 'selected_text': 'un altro capitolo'})
        self.assertEqual(error.exception.code, 400)
        self.assertFalse(TURN_LOCK.locked())
        self.assertEqual(self.call('/api/export')['story'], before)
        self.assertEqual(self.call('/api/story/chapter?number=1')['progress']['answers'], {})

    def test_explanation_translation_uses_only_the_displayed_reply_without_saving_a_turn(self):
        self.call('/api/story/import', {'replace': True, 'chapters': [
            {'number': 1, 'text': 'Il ragazzo sbadigliò vicino alla finestra.'}]})
        source, english = "Cela signifie qu'il a bâillé.", 'This means he yawned.'
        question = 'What did the boy do?'
        with patch.object(engine, 'model_info', return_value={}), patch.object(engine, 'query') as query:
            query.return_value = {'message': {'content': json.dumps({'text': source})}}
            reply = self.call('/api/story/help', {'chapter': 1, 'action': 'explain', 'language': 'fr',
                                                  'selected_text': 'sbadigliò', 'text': question})
            before = self.call('/api/export')['story']
            query.reset_mock()
            query.return_value = {'message': {'content': json.dumps({'text': english})}}
            result = self.call('/api/story/explanation-translation', {
                'text': reply['text'], 'speech_segments': reply['speech_segments'], 'language': 'en'})
        query.assert_called_once()
        messages = json.dumps(query.call_args.args[1]['messages'], ensure_ascii=False)
        self.assertIn(source, messages)
        self.assertNotIn(question, messages)
        self.assertNotIn('sbadigliò', messages)
        self.assertNotIn('finestra', messages)
        self.assertEqual(result, {'text': english, 'language': 'en',
                                  'speech_segments': [{'text': english, 'language': 'en'}]})
        self.assertEqual(self.call('/api/export')['story'], before)
        self.assertFalse(TURN_LOCK.locked())

    def test_explanation_translation_rejects_bad_input_and_respects_the_teacher_lock(self):
        endpoint = '/api/story/explanation-translation'
        request = {'text': 'Voici le sens du mot.', 'language': 'en'}
        invalid = ({'language': 'en'}, {**request, 'language': 'it'}, {**request, 'selected_text': 'parola'},
                   {**request, 'speech_segments': [{'text': 'Autre phrase.', 'language': 'fr'}]})
        with patch.object(engine, 'model_info', side_effect=AssertionError('Reject before model')):
            for body in invalid:
                with self.subTest(body=body), self.assertRaises(urllib.error.HTTPError) as error:
                    self.call(endpoint, body)
                self.assertEqual(error.exception.code, 400)
                self.assertFalse(TURN_LOCK.locked())
            with TURN_LOCK, self.assertRaises(urllib.error.HTTPError) as busy:
                self.call(endpoint, request)
            self.assertEqual(busy.exception.code, 409)

    def test_book_selection_import_audio_progress_and_export_are_isolated(self):
        book = 'hitchhikers-guide'
        catalog = self.call('/api/story')['books']
        self.assertEqual([entry['id'] for entry in catalog], ['little-prince', book])
        self.assertEqual(catalog[1]['paper_chapters'], 35)
        empty = self.call('/api/story/offline?book_id=' + book)
        self.assertEqual((empty['sections'], empty['audio_ready'], empty['ready']), (0, 0, False))
        self.call('/api/story/import', {'book_id': book, 'text': 'I\nCiao amico.\n\nXXVIII\nUn altro esempio.'})
        self.assertEqual(self.call('/api/story/chapter?book_id=' + book + '&number=28')['title'], 'Capitolo 28')
        self.call('/api/story/progress', {'book_id': book, 'chapter': 1, 'answers': {'c1-q1': 'Second book response'}})
        self.assertEqual(self.call('/api/story/chapter?number=1')['progress']['answers'], {})
        other = self.call('/api/profiles', {'name': 'Independent reader', 'base': 'fr'})
        self.assertEqual(self.call('/api/story/chapter?book_id=' + book, profile=other['id'])['mode'], 'paper')
        output = io.BytesIO()
        with wave.open(output, 'wb') as audio:
            audio.setnchannels(1); audio.setsampwidth(2); audio.setframerate(16000); audio.writeframes(b'\0\0' * 16000)
        uploaded = self.call('/api/story/audio', {'book_id': book, 'chapter': 1, 'section_id': 'c1-s1',
            'audio': base64.b64encode(output.getvalue()).decode(),
            'timings': [{'text': 'Ciao', 'index': 0, 'start': 0, 'end': .4}, {'text': 'amico.', 'index': 1, 'start': .4, 'end': .9}]})
        with patch.object(self.server.speech, 'synthesize', side_effect=AssertionError('Must use selected-book audio')):
            spoken = self.call('/api/story/speech', {'book_id': book, 'chapter': 1, 'section_id': 'c1-s1'})
        self.assertEqual(spoken['url'], uploaded['url'])
        self.assertEqual(self.call('/api/story/offline?book_id=' + book)['audio_ready'], 1)
        self.assertEqual(self.call('/api/story/offline?book_id=little-prince')['audio_ready'], 0)
        self.assertEqual(self.call('/api/story/offline?book_id=' + book, profile=other['id'])['audio_ready'], 0)
        exported = self.call('/api/export?book_id=' + book)['story']
        self.assertEqual(exported['progress'][0]['content']['answers']['c1-q1'], 'Second book response')
        self.assertTrue(all(row['book'] == book for rows in exported.values() for row in rows))
        self.assertEqual(self.call('/api/export?book_id=little-prince')['story']['progress'], [])
        for path in ('/api/story/offline?book_id=unknown', '/api/export?book_id=unknown'):
            with self.assertRaises(urllib.error.HTTPError) as error:
                self.call(path)
            self.assertEqual(error.exception.code, 400)

    def test_paper_notebook_is_profile_local_and_persists_without_a_model(self):
        book = 'hitchhikers-guide'
        chapter = self.call('/api/story/chapter?book_id=' + book + '&number=1')
        qid = chapter['sections'][0]['questions'][0]['id']
        with patch.object(engine, 'query', side_effect=AssertionError('Notebook must not use a model')):
            self.call('/api/story/progress', {'book_id': book, 'chapter': 1, 'notes': 'Pagina 14: una parola da rivedere.',
                'answers': {qid: {'answer': 'Una mia osservazione.', 'feedback': 'Saved feedback.', 'language': 'en'}},
                'section_id': 'c1-paper', 'completed_sections': ['c1-paper'], 'completed': True})
            notebook = self.call('/api/story/notebook?book_id=' + book + '&chapter=1')
            whole = self.call('/api/story/notebook?book_id=' + book)
        self.assertEqual(len(notebook['chapters']), 1)
        self.assertEqual(len(whole['chapters']), 35)
        saved = notebook['chapters'][0]
        self.assertTrue(saved['progress']['completed'])
        self.assertEqual(saved['progress']['notes'], 'Pagina 14: una parola da rivedere.')
        self.assertEqual(saved['progress']['answers'][qid]['answer'], 'Una mia osservazione.')
        self.assertEqual(saved['history'], [])
        other = self.call('/api/profiles', {'name': 'Another notebook', 'base': 'fr'})
        fresh = self.call('/api/story/notebook?book_id=' + book + '&chapter=1', profile=other['id'])['chapters'][0]
        self.assertEqual((fresh['progress']['notes'], fresh['progress']['answers'], fresh['history']), ('', {}, []))
        for path in ('/api/story/notebook?book_id=unknown', '/api/story/notebook?book_id=' + book + '&chapter=0',
                     '/api/story/notebook?book_id=' + book + '&chapter=36'):
            with self.assertRaises(urllib.error.HTTPError) as error:
                self.call(path)
            self.assertEqual(error.exception.code, 400)

    def test_section_audio_import_timing_validation_playback_and_text_change(self):
        # Short authorized test fixture, with actual WAV decoding and explicit timings.
        self.call('/api/story/import', {'replace': True, 'chapters': [{'number': 1, 'text': 'Ciao amico.'}]})
        output = io.BytesIO()
        with wave.open(output, 'wb') as audio:
            audio.setnchannels(1); audio.setsampwidth(2); audio.setframerate(16000); audio.writeframes(b'\0\0' * 16000)
        payload = {'chapter': 1, 'section_id': 'c1-s1', 'audio': base64.b64encode(output.getvalue()).decode(),
                   'timings': [{'text': 'Ciao', 'index': 0, 'start': 0, 'end': .4}, {'text': 'amico.', 'index': 1, 'start': .4, 'end': .9}]}
        uploaded = self.call('/api/story/audio', payload)
        spoken = self.call('/api/story/speech', {'chapter': 1, 'section_id': 'c1-s1', 'slow': True})
        self.assertEqual(spoken['url'], uploaded['url'])
        self.assertEqual(spoken['playback_rate'], .8)
        offline = self.call('/api/story/offline')
        self.assertEqual((offline['audio_ready'], offline['timings_ready']), (1, 1))
        with self.opener.open(self.url + spoken['url']) as response:
            self.assertTrue(response.read().startswith(b'RIFF'))
        self.call('/api/story/import', {'replace': True, 'chapters': [{'number': 1, 'text': 'Testo diverso.'}]})
        with patch.object(self.server.speech, 'synthesize', side_effect=ValueError('Teacher voice selected')) as synth:
            with self.assertRaises(urllib.error.HTTPError):
                self.call('/api/story/speech', {'chapter': 1, 'section_id': 'c1-s1'})
            self.assertEqual(synth.call_args.args[0], 'Testo diverso.')
        payload['audio'] = base64.b64encode(b'#EXTM3U\nfile:///etc/passwd').decode()
        with self.assertRaises(urllib.error.HTTPError):
            self.call('/api/story/audio', payload)


if __name__ == '__main__':
    unittest.main()
