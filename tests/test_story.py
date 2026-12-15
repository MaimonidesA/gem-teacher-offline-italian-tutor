import base64
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
import wave
from unittest.mock import patch
from teacher import config, engine
from teacher.store import Store
from teacher.story import BOOKS, DIGITAL_GUIDE, StoryLibrary, prepare_chapters, split_sections


class StoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.data = patch.object(config, 'DATA', Path(self.temp.name))
        self.data.start()
        self.addCleanup(self.data.stop)
        self.store = Store(Path(self.temp.name) / 'one.sqlite3')
        self.library = StoryLibrary(self.store)

    def test_complete_source_and_sections_preserve_all_words(self):
        book = json.loads((config.ROOT / 'resources/story/little-prince.json').read_text())
        catalog = self.library.catalog()['books'][0]
        self.assertEqual(catalog['ready_chapters'], 27)
        for original in book['chapters']:
            chapter = self.library.chapter('little-prince', original['number'])
            self.assertEqual(' '.join(s['text'] for s in chapter['sections']).split(), original['text'].split())
            self.assertTrue(all(0 < len(s['text']) <= 900 for s in chapter['sections']))
            self.assertEqual(len(chapter['questions']), 2)
            self.assertTrue(all(len(s['questions']) == 3 for s in chapter['sections']))
        self.assertIn('CC BY-SA', catalog['source']['rights'])

    def test_second_book_has_paper_lessons_without_borrowed_novel_text(self):
        books = self.library.catalog()['books']
        self.assertEqual([book['id'] for book in books], ['little-prince', 'hitchhikers-guide'])
        new = books[1]
        self.assertEqual(new['title'], 'Guida galattica per gli autostoppisti')
        self.assertEqual(new['author'], 'Douglas Adams')
        self.assertEqual((new['chapter_count'], new['ready_chapters'], new['paper_chapters']), (35, 35, 35))
        self.assertEqual(new['status'], 'paper-ready')
        paper = self.library.chapter('hitchhikers-guide', 1)
        self.assertTrue(paper['ready'])
        self.assertEqual(paper['mode'], 'paper')
        self.assertEqual(paper['sections'][0]['text'], '')
        # A chapter outside the supplied curriculum remains unavailable.
        empty = self.library.chapter('hitchhikers-guide', 36)
        self.assertFalse(empty['ready'])
        self.assertEqual((empty['sections'], empty['questions'], empty['source']), ([], [], {}))
        with patch.object(engine, 'model_info', side_effect=AssertionError('No material to discuss')):
            with self.assertRaisesRegex(ValueError, 'Unknown reading section'):
                self.library.help({'book_id': 'hitchhikers-guide', 'chapter': 36})

    def test_local_digital_guide_shares_text_but_never_paper_or_profile_progress(self):
        self.library.save_progress({'book_id': 'hitchhikers-guide', 'chapter': 1, 'notes': 'Paper notes'})
        text = 'Vorrei un caffè. Grazie!'
        path = config.DATA / 'story/editions' / (DIGITAL_GUIDE + '.json')
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({'book_id': DIGITAL_GUIDE, 'language': 'it',
            'chapters': [{'number': i, 'text': text} for i in range(1, 36)],
            'questions': {'c1-s1': {'sha256': hashlib.sha256(text.encode()).hexdigest(),
                                      'prompt': 'Che cosa significa «vorrei»?'}}}))
        book = self.library.catalog()['books'][-1]
        self.assertEqual((book['id'], book['ready_chapters'], book['paper_chapters']), (DIGITAL_GUIDE, 35, 0))
        chapter = self.library.chapter(DIGITAL_GUIDE, 1)
        self.assertEqual(chapter['progress']['notes'], '')
        self.assertEqual(chapter['sections'][0]['questions'][0]['prompt'], 'Che cosa significa «vorrei»?')
        self.assertEqual(len(chapter['questions']), 2)
        self.assertEqual(len(self.library.notebook(DIGITAL_GUIDE)['chapters']), 35)
        self.library.save_progress({'book_id': DIGITAL_GUIDE, 'chapter': 1, 'notes': 'Digital notes'})
        other = StoryLibrary(Store(config.DATA / 'other.sqlite3')).chapter(DIGITAL_GUIDE, 1)
        self.assertEqual(other['sections'], chapter['sections'])
        self.assertEqual(other['progress']['notes'], '')
        self.assertEqual(self.library.chapter('hitchhikers-guide', 1)['progress']['notes'], 'Paper notes')
        self.assertEqual(self.library.chapter(DIGITAL_GUIDE, 1)['progress']['notes'], 'Digital notes')

    def test_damaged_optional_pdf_edition_does_not_hide_the_other_books(self):
        path = config.DATA / 'story/editions' / (DIGITAL_GUIDE + '.json')
        path.parent.mkdir(parents=True)
        path.write_text('{')
        self.assertEqual([book['id'] for book in self.library.catalog()['books']], ['little-prince', 'hitchhikers-guide'])
        with self.assertRaises(ValueError):
            self.library.chapter(DIGITAL_GUIDE, 1)

    def test_imports_and_progress_are_isolated_by_book_and_profile(self):
        before = self.library.chapter('little-prince', 1)
        self.library.save_progress({'chapter': 1, 'answers': {'c1-q1': 'First book answer'}})
        self.library.import_book({'book_id': 'hitchhikers-guide', 'chapters': [{'number': 1, 'text': 'Un breve testo di prova.'}]})
        self.library.save_progress({'book_id': 'hitchhikers-guide', 'chapter': 1,
                                   'section_id': 'c1-s1', 'completed_sections': ['c1-s1'], 'completed': True,
                                   'answers': {'c1-q1': 'Second book answer'}})
        self.assertEqual(self.library.chapter('little-prince', 1)['sections'], before['sections'])
        self.assertEqual(self.library.chapter('little-prince', 1)['progress']['answers'], {'c1-q1': 'First book answer'})
        new = self.library.catalog()['books'][1]
        self.assertEqual((new['chapter_count'], new['ready_chapters'], new['paper_chapters']), (35, 35, 34))
        self.assertTrue(new['chapters'][0]['completed'])
        other = StoryLibrary(Store(Path(self.temp.name) / 'other.sqlite3'))
        self.assertEqual(other.chapter('hitchhikers-guide', 1)['mode'], 'paper')
        self.assertEqual(other.chapter('hitchhikers-guide', 1)['progress']['answers'], {})
        # A first-book replacement must not reset the second book's same-ID answers.
        self.library.import_book({'replace': True, 'chapters': [{'number': 1, 'text': 'Una sostituzione di prova.'}]})
        self.assertEqual(self.library.chapter('hitchhikers-guide', 1)['progress']['answers'], {'c1-q1': 'Second book answer'})
        for book in BOOKS:
            for rows in self.library.export(book).values():
                self.assertTrue(all(row['book'] == book for row in rows))
        with self.assertRaises(ValueError):
            self.library.export('unknown')

    def test_generic_import_accepts_numbered_and_roman_chapters_beyond_twenty_seven(self):
        book = 'hitchhikers-guide'
        self.library.import_book({'book_id': book, 'text': 'Capitolo XXVIII\nTesto del primo esempio.\n\nCapitolo XXIX\nTesto del secondo esempio.'})
        self.assertEqual(self.library.chapter(book, 28)['title'], 'Capitolo 28')
        self.assertIn('Riassumi', self.library.chapter(book, 29)['questions'][0]['prompt'])
        self.assertEqual(self.library.catalog()['books'][1]['chapter_count'], 35)
        self.assertEqual(self.library.catalog()['books'][1]['ready_chapters'], 35)
        self.assertEqual(self.library.catalog()['books'][1]['paper_chapters'], 33)
        self.assertEqual(self.library.catalog()['books'][1]['chapters'][0]['mode'], 'paper')
        self.library.import_book({'book_id': book, 'text': '1000\nUn esempio al limite.'})
        self.assertTrue(self.library.chapter(book, 1000)['ready'])
        before = self.library.export(book)
        for text in ('IIII\nErrore.', 'IC\nErrore.', '1001\nErrore.', 'II\nEsempio.\nI\nEsempio.'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.library.import_book({'book_id': book, 'text': text})
        self.assertEqual(self.library.export(book), before)
        with self.assertRaises(ValueError):
            prepare_chapters([{'number': 28, 'text': 'Esempio.'}], {})
        self.assertEqual(prepare_chapters([{'number': 28, 'text': 'Esempio.'}], {}, book=book)[28]['title'], 'Capitolo 28')
        for invalid in ('unknown', [], None):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.library.import_book({'book_id': invalid, 'chapters': [{'number': 1, 'text': 'Esempio.'}]})

    def test_teacher_history_does_not_cross_books_with_identical_section_ids(self):
        book = 'hitchhikers-guide'
        self.library.import_book({'book_id': book, 'chapters': [{'number': 1, 'text': 'Testo di prova del secondo libro.'}]})
        response = {'message': {'content': json.dumps({'text': 'Risposta di prova.', 'heard': ''})}}
        with patch.object(engine, 'model_info', return_value={}), patch.object(engine, 'query', return_value=response) as query:
            self.library.help({'book_id': book, 'chapter': 1, 'section_id': 'c1-s1', 'text': 'Domanda sul secondo libro.'})
            self.library.help({'chapter': 1, 'section_id': 'c1-s1', 'text': 'Domanda sul primo libro.'})
            self.library.help({'book_id': book, 'chapter': 1, 'section_id': 'c1-s1', 'text': 'Ancora sul secondo.'})
        second, first, followup = [call.args[1]['messages'] for call in query.call_args_list]
        self.assertIn('Testo di prova del secondo libro.', second[-1]['content'])
        self.assertNotIn('Testo di prova del secondo libro.', first[-1]['content'])
        self.assertEqual(len(first), 2)
        self.assertEqual([item['content'] for item in followup[1:-1]], ['Domanda sul secondo libro.', 'Risposta di prova.'])
        other = StoryLibrary(Store(Path(self.temp.name) / 'other.sqlite3'))
        self.assertEqual(other.export(book)['exchanges'], [])

    def test_imported_question_cache_matches_selected_book_and_keeps_generic_remainder(self):
        self.library.save_progress({'chapter': 1, 'answers': {'c1-q1': 'First book answer'}})
        first_before = self.library.export('little-prince')
        first_chapter = self.library.chapter('little-prince', 1)
        text = 'Un gatto riposa vicino alla finestra.'
        prompt = 'Dove riposa il gatto?'
        self.library.import_book({'book_id': 'hitchhikers-guide',
            'chapters': [{'number': 1, 'text': text}, {'number': 2, 'text': 'Un cane gioca in giardino.'}],
            'questions': {'c1-s1': {'sha256': hashlib.sha256(text.encode()).hexdigest(), 'prompt': prompt}}})
        chapter = self.library.chapter('hitchhikers-guide', 1)
        self.assertEqual(chapter['sections'][0]['questions'][0], {'id': 'c1-s1-q1', 'prompt': prompt})
        self.assertEqual(chapter['sections'][0]['questions'][1:], split_sections(text, 1)[0]['questions'][1:])
        self.assertIn('Riassumi', self.library.chapter('hitchhikers-guide', 2)['sections'][0]['questions'][0]['prompt'])
        self.assertEqual(self.library.export('little-prince'), first_before)
        self.assertEqual(self.library.chapter('little-prince', 1), first_chapter)

    def test_invalid_or_stale_question_cache_rejects_replacement_atomically(self):
        book, text = 'hitchhikers-guide', 'Un gatto riposa vicino alla finestra.'
        self.library.import_book({'book_id': book, 'chapters': [{'number': 1, 'text': text}]})
        self.library.save_progress({'book_id': book, 'chapter': 1, 'answers': {'c1-q1': 'Keep this answer'}})
        with self.store.connect() as db:
            db.execute('INSERT INTO story_exchanges(book,chapter,section,role,content,created) VALUES (?,?,?,?,?,?)',
                       (book, 1, 'c1-s1', 'user', 'Keep this conversation', 'now'))
        before = self.library.export()
        valid = {'sha256': hashlib.sha256(text.encode()).hexdigest(), 'prompt': 'Dove riposa il gatto?'}
        bad_caches = [None, [], {'c9-s1': valid}, {'c1-s1': []},
                      {'c1-s1': {**valid, 'sha256': '0' * 64}}, {'c1-s1': {**valid, 'prompt': ''}},
                      {'c1-s1': {**valid, 'prompt': None}}, {'c1-s1': {**valid, 'extra': 'invalid'}},
                      {'c1-s1': valid, 'c2-s1': {**valid, 'sha256': 'stale'}}]
        for questions in bad_caches:
            with self.subTest(questions=questions), self.assertRaises(ValueError):
                self.library.import_book({'book_id': book, 'replace': True,
                    'chapters': [{'number': 1, 'text': text}, {'number': 2, 'text': 'Un nuovo esempio.'}],
                    'questions': questions})
            self.assertEqual(self.library.export(), before)

    def test_progress_persists_and_isolated_between_profiles(self):
        chapter = self.library.chapter('little-prince', 1)
        ids = [s['id'] for s in chapter['sections']]
        payload = {'chapter': 1, 'section_id': ids[-1], 'completed_sections': ids, 'completed': True, 'answers': {'c1-q1': 'Un cappello.'}}
        result = self.library.save_progress(payload)
        self.assertEqual(StoryLibrary(self.store).chapter('little-prince', 1)['progress'], result)
        other = StoryLibrary(Store(Path(self.temp.name) / 'two.sqlite3'))
        self.assertEqual(other.chapter('little-prince', 1)['progress']['answers'], {})
        self.assertFalse(other.catalog()['books'][0]['chapters'][0]['completed'])
        self.assertTrue(self.library.catalog()['books'][0]['chapters'][0]['completed'])

    def test_progress_rejects_unknown_questions_sections_and_early_completion(self):
        for updates in ({'completed': True}, {'section_id': 'c2-s1'}, {'answers': {'bad': 'text'}}, {'completed_sections': [None]}, {'completed': 1}):
            with self.subTest(updates=updates), self.assertRaises(ValueError):
                self.library.save_progress({'chapter': 1, **updates})
        self.assertFalse(self.library.chapter('little-prince', 1)['progress']['completed'])

    def test_import_atomic_replacement_and_heading_detection(self):
        before = self.library.chapter('little-prince', 1)
        with self.assertRaises(ValueError):
            self.library.import_book({'chapters': [{'number': 1, 'text': 'Testo.'}]})
        with self.assertRaises(ValueError):
            self.library.import_book({'replace': True, 'chapters': [{'number': 1, 'text': 'Testo.'}, {'number': 2, 'text': ''}]})
        self.assertEqual(self.library.chapter('little-prince', 1), before)
        self.library.save_progress({'chapter': 1, 'answers': {'c1-q1': 'Old answer'}})
        self.library.import_book({'replace': True, 'text': 'I\nUna storia.\n\nII\nUn altro capitolo.'})
        self.assertEqual(self.library.chapter('little-prince', 1)['sections'][0]['text'], 'Una storia.')
        self.assertEqual(self.library.chapter('little-prince', 1)['progress']['answers'], {})
        self.assertEqual(self.library.chapter('little-prince', 2)['sections'][0]['text'], 'Un altro capitolo.')
        with self.assertRaises(ValueError):
            self.library.import_book({'replace': True, 'text': 'I\nIndice\nI\nRipetizione'})
        with self.assertRaises(ValueError):
            self.library.import_book({'replace': True, 'chapters': [{'number': 1, 'text': 'Testo'}], 'source': {'url': 'javascript:alert(1)'}})

    def test_text_reading_cannot_claim_acoustic_analysis(self):
        with patch.object(engine, 'model_info', return_value={'capabilities': ['audio']}), patch.object(engine, 'query', return_value={'message': {'content': json.dumps({'text': 'Confrontiamo le parole.', 'heard': 'invented'})}}) as query:
            result = self.library.help({'chapter': 1, 'section_id': 'c1-s1', 'action': 'read', 'text': 'Quando avevo sei anni', 'language': 'en'})
        self.assertEqual(result['feedback_kind'], 'transcript')
        self.assertEqual(result['heard'], 'Quando avevo sei anni')
        self.assertIn('pronunciation was not assessed', result['text'])
        payload = query.call_args.args[1]
        self.assertIn('TEXT ONLY', payload['messages'][0]['content'])
        self.assertNotIn('images', payload['messages'][-1])

    def test_native_audio_transmitted_and_never_stored(self):
        out = io.BytesIO()
        with wave.open(out, 'wb') as wav:
            wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(16000); wav.writeframes(b'\0\0' * 4000)
        audio = base64.b64encode(out.getvalue()).decode()
        with patch.object(engine, 'model_info', return_value={'capabilities': ['audio']}), patch.object(engine, 'query', return_value={'message': {'content': json.dumps({'text': 'Try again.', 'heard': 'Quando avevo sei anni'})}}) as query:
            result = self.library.help({'chapter': 1, 'action': 'read', 'audio': audio})
        self.assertEqual(result['feedback_kind'], 'transcript')
        self.assertEqual(query.call_args_list[0].args[1]['messages'][-1]['images'], [audio])
        self.assertNotIn(audio, json.dumps(self.library.export()))

    def test_failed_model_preserves_progress_and_does_not_save_exchange(self):
        before = self.library.export()
        with patch.object(engine, 'model_info', return_value={}), patch.object(engine, 'query', return_value={'message': {'content': 'broken'}}):
            with self.assertRaises(ValueError):
                self.library.help({'chapter': 1, 'action': 'explain'})
        self.assertEqual(self.library.export(), before)

    def test_whisper_is_disclosed_and_never_sent_as_audio(self):
        with patch.object(engine, 'model_info', return_value={'capabilities': []}), patch.object(engine, 'wav_audio', return_value=b'wav'), patch('teacher.speech.transcribe', return_value='Una frase.'), patch.object(engine, 'query', return_value={'message': {'content': '{"text":"Compare words","heard":""}'}}) as query:
            result = self.library.help({'chapter': 1, 'action': 'read', 'audio': 'YQ=='})
        self.assertEqual(result['feedback_kind'], 'transcript')
        self.assertEqual(result['heard'], 'Una frase.')
        self.assertNotIn('images', query.call_args.args[1]['messages'][-1])

    def test_native_sound_observations_only_come_from_listening_pass(self):
        responses = [
            {'message': {'content': json.dumps({'heard': 'Quando avevo sei anni', 'pronunciation': 'Try a clearer double consonant.'})}},
            {'message': {'content': json.dumps({'text': 'A cautious sound suggestion.', 'heard': ''})}},
        ]
        with patch.object(engine, 'model_info', return_value={'capabilities': ['audio']}), patch.object(engine, 'wav_audio', return_value=b'wav'), patch.object(engine, 'query', side_effect=responses) as query:
            result = self.library.help({'chapter': 1, 'action': 'read', 'audio': 'YQ=='})
        self.assertEqual(result['feedback_kind'], 'pronunciation')
        listening, feedback = [call.args[1] for call in query.call_args_list]
        self.assertIn('images', listening['messages'][-1])
        self.assertNotIn('passage', listening['messages'][-1]['content'])
        self.assertNotIn('images', feedback['messages'][-1])
        self.assertIn('Try a clearer double consonant.', feedback['messages'][-1]['content'])

    def test_spoken_teacher_question_keeps_original_language_and_followup_context(self):
        self.store.update_settings({'base': 'fr'})
        responses = [
            {'message': {'content': json.dumps({'heard': 'Que veut dire apprivoiser ?', 'pronunciation': ''})}},
            {'message': {'content': json.dumps({'text': 'Cela signifie créer des liens.', 'heard': ''})}},
            {'message': {'content': json.dumps({'text': 'Voici un exemple en italien.', 'heard': ''})}},
        ]
        with patch.object(engine, 'model_info', return_value={'capabilities': ['audio']}), patch.object(engine, 'wav_audio', return_value=b'wav'), patch.object(engine, 'query', side_effect=responses) as query:
            result = self.library.help({'chapter': 21, 'section_id': 'c21-s1', 'action': 'explain', 'audio': 'YQ=='})
            self.library.help({'chapter': 21, 'section_id': 'c21-s1', 'action': 'explain', 'text': 'Un exemple ?'})
        self.assertEqual(result['heard'], 'Que veut dire apprivoiser ?')
        listening = query.call_args_list[0].args[1]
        self.assertIn('French or English', listening['format']['properties']['heard']['description'])
        history = query.call_args_list[-1].args[1]['messages'][1:-1]
        self.assertEqual([m['content'] for m in history], ['Que veut dire apprivoiser ?', 'Cela signifie créer des liens.'])


if __name__ == '__main__':
    unittest.main()
