import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from teacher import config, engine
from teacher.store import Store
from teacher.story import StoryLibrary, paper_seed_file


class PaperBookTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.data = patch.object(config, 'DATA', Path(self.folder.name))
        self.data.start()
        self.addCleanup(self.data.stop)
        self.store = Store()
        self.library = StoryLibrary(self.store)
        self.book = 'hitchhikers-guide'

    def request(self, **updates):
        return {'book_id': self.book, 'chapter': 1, 'section_id': 'c1-paper', **updates}

    @staticmethod
    def reply(**content):
        return {'message': {'content': json.dumps(content)}}

    def test_complete_original_curriculum_keeps_teaching_material_out_of_transcript(self):
        book = self.library.catalog()['books'][1]
        self.assertEqual((book['chapter_count'], book['ready_chapters'], book['paper_chapters']), (35, 35, 35))
        self.assertEqual(book['status'], 'paper-ready')
        for n in range(1, 36):
            chapter = self.library.chapter(self.book, n)
            self.assertEqual(chapter['mode'], 'paper')
            self.assertEqual(chapter['level'], 'B1+/B2')
            self.assertEqual(len(chapter['sections']), 1)
            section = chapter['sections'][0]
            self.assertEqual((section['id'], section['text']), (f'c{n}-paper', ''))
            lesson = chapter['paper_lesson']
            for key in ('context', 'pre_read', 'language_focus'):
                self.assertIsInstance(lesson[key], str)
                self.assertTrue(lesson[key].strip())
            self.assertEqual(set(lesson['support']), {'fr', 'en'})
            self.assertTrue(all(url.startswith('https://') for url in lesson['sources']))
            self.assertEqual(section['questions'], lesson['questions'])
            self.assertEqual(len(section['questions']), 4)
            ids = [question['id'] for question in section['questions'] + chapter['questions']]
            self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(self.library.export()['chapters'], [])  # Curriculum is not copied into learner databases.
        self.assertEqual(self.library.catalog()['books'][0]['paper_chapters'], 0)
        original = json.loads((config.ROOT / 'resources/story/hitchhikers-guide-paper.json').read_text())
        fixture = config.DATA / 'invalid-paper-curriculum.json'
        for i, notes in enumerate((None, '', '  ', 'x' * 1501, ['invalid'])):
            with self.subTest(notes=type(notes)):
                original['chapters'][0]['teacher_notes'] = notes
                fixture.write_text(json.dumps(original))
                with self.assertRaisesRegex(ValueError, 'Teacher factual anchors'):
                    paper_seed_file(fixture, i)

    def test_notes_answers_completion_and_history_reopen_in_independent_notebooks(self):
        question = self.library.chapter(self.book, 1)['sections'][0]['questions'][0]
        self.library.save_progress(self.request(notes='Pagina 12; espressione da ricordare.',
            answers={question['id']: {'answer': 'Una mia interpretazione.', 'feedback': 'Feedback salvato.', 'language': 'fr'}},
            completed_sections=['c1-paper'], completed=True))
        with patch.object(engine, 'model_info', return_value={}), patch.object(engine, 'query', return_value=self.reply(text='Une explication.', heard='')):
            self.library.help(self.request(action='explain', text='Una domanda sul capitolo.'))
        reopened = StoryLibrary(self.store)
        before = reopened.export()
        with patch.object(engine, 'query', side_effect=AssertionError('Notebook reads must not use a model')):
            notebook = reopened.notebook(self.book, 1)
            whole = reopened.notebook(self.book)
        chapter = notebook['chapters'][0]
        self.assertEqual(len(whole['chapters']), 35)
        self.assertEqual(chapter['progress']['notes'], 'Pagina 12; espressione da ricordare.')
        self.assertEqual(chapter['progress']['answers'][question['id']]['answer'], 'Una mia interpretazione.')
        self.assertTrue(chapter['progress']['completed'])
        self.assertEqual([row['content'] for row in chapter['history']], ['Una domanda sul capitolo.', 'Une explication.'])
        self.assertEqual(reopened.export(), before)
        other = StoryLibrary(Store(config.DATA / 'other.sqlite3')).notebook(self.book, 1)['chapters'][0]
        self.assertEqual((other['progress']['notes'], other['progress']['answers'], other['history']), ('', {}, []))
        self.assertEqual(reopened.notebook('little-prince', 1)['chapters'][0]['history'], [])

    def test_paper_native_reading_uses_actual_audio_then_asks_a_supplied_question(self):
        chapter = self.library.chapter(self.book, 1)
        question = chapter['sections'][0]['questions'][0]
        heard = 'Una frase letta dalla mia copia.'
        responses = [self.reply(heard=heard, pronunciation='La consonne double pourrait être plus nette.'),
                     self.reply(text='Voici une observation prudente.', heard='invented')]
        with patch.object(engine, 'model_info', return_value={'capabilities': ['audio']}), patch.object(engine, 'wav_audio', return_value=b'fixture audio'), patch.object(engine, 'query', side_effect=responses) as query:
            result = self.library.help(self.request(action='read', audio='YQ=='))
        self.assertEqual((result['heard'], result['feedback_kind'], result['audio_used']), (heard, 'pronunciation', True))
        self.assertTrue(result['text'].endswith(question['prompt']))
        listen, feedback = [call.args[1] for call in query.call_args_list]
        self.assertIn('images', listen['messages'][-1])
        self.assertNotIn(chapter['paper_lesson']['context'], listen['messages'][-1]['content'])
        self.assertNotIn('images', feedback['messages'][-1])
        system, request = feedback['messages'][0]['content'], feedback['messages'][-1]['content']
        self.assertIn('No reference transcript is available', system)
        self.assertIn('Do not grade omissions', system)
        self.assertIn('NOT THE NOVEL TRANSCRIPT', system)
        self.assertIn('Never reconstruct, quote, continue', system)
        self.assertIn('no future-chapter spoilers', system)
        self.assertIn('B1+/B2', system)
        self.assertIn('TEXT ONLY', system)
        self.assertIn(heard, request)
        self.assertIn('La consonne double', request)
        self.assertIn(question['prompt'], request)
        self.assertNotIn('<passage>', request)
        saved = self.library.notebook(self.book, 1)['chapters'][0]['history']
        self.assertEqual(saved[0]['content'], heard)
        self.assertNotIn('YQ==', json.dumps(self.library.export()))

    def test_whisper_and_typed_reading_never_claim_acoustic_or_reference_accuracy(self):
        response = self.reply(text='Spiegazione di una parola.', heard='ignored')
        with patch.object(engine, 'model_info', return_value={'capabilities': []}), patch.object(engine, 'wav_audio', return_value=b'audio'), patch('teacher.speech.transcribe', return_value='Una frase effettivamente letta.'), patch.object(engine, 'query', return_value=response) as query:
            heard = self.library.help(self.request(action='read', audio='YQ==', language='en'))
            typed = self.library.help(self.request(action='read', text='Una frase digitata.', language='en'))
        for result in (heard, typed):
            self.assertEqual(result['feedback_kind'], 'transcript')
            self.assertFalse(result['audio_used'])
            self.assertIn('pronunciation was not assessed', result['text'])
        for call in query.call_args_list:
            messages = call.args[1]['messages']
            self.assertIn('Never infer pronunciation', messages[0]['content'])
            self.assertIn('No reference transcript is available', messages[0]['content'])
            self.assertNotIn('<audio_observation>', messages[-1]['content'])
            self.assertNotIn('images', messages[-1])

    def test_followup_treats_blank_saved_answers_as_unanswered(self):
        questions = self.library.chapter(self.book, 1)['sections'][0]['questions']
        for blank in (' ', {'answer': '', 'feedback': 'Previous feedback', 'language': 'fr'}):
            with self.subTest(blank=blank):
                self.library.save_progress(self.request(answers={questions[0]['id']: blank}))
                with patch.object(engine, 'model_info', return_value={}), patch.object(engine, 'query', return_value=self.reply(text='Une remarque.', heard='')):
                    result = self.library.help(self.request(action='read', text='Una frase di prova.'))
                self.assertTrue(result['text'].endswith(questions[0]['prompt']))
        self.library.save_progress(self.request(answers={questions[0]['id']: 'Una risposta effettiva.'}))
        with patch.object(engine, 'model_info', return_value={}), patch.object(engine, 'query', return_value=self.reply(text='Une remarque.', heard='')):
            result = self.library.help(self.request(action='read', text='Una frase di prova.'))
        self.assertTrue(result['text'].endswith(questions[1]['prompt']))

    def test_extra_reading_after_all_answers_does_not_repeat_a_question(self):
        questions = self.library.chapter(self.book, 1)['sections'][0]['questions']
        self.library.save_progress(self.request(answers={q['id']: 'Una risposta personale.' for q in questions}))
        words = 'La libreria era chiusa.'
        comment = '« Era chiusa » décrit un état passé.'
        # Both the normal response and the echo retry work without a follow-up question.
        for responses in ([self.reply(text=comment)], [self.reply(text=words), self.reply(text=comment)],
                          [self.reply(text=words), self.reply(text=words)]):
            with self.subTest(responses=len(responses)):
                with patch.object(engine, 'model_info', return_value={}), patch.object(engine, 'query', side_effect=responses) as query:
                    result = self.library.help(self.request(action='read', text=words))
                initial = query.call_args_list[0].args[1]['messages']
                self.assertIn('All prepared reading questions have already been answered', initial[0]['content'])
                self.assertNotIn('<follow_up_question>', initial[-1]['content'])
                self.assertEqual(result['heard'], words)
                for question in questions:
                    self.assertNotIn(question['prompt'], result['text'])
                self.assertNotIn('Passons à une question', result['text'])
                self.assertEqual(query.call_count, len(responses))
        # Clearing an answer makes that exact question available for the next reading pause again.
        self.library.save_progress(self.request(answers={questions[2]['id']: ''}))
        with patch.object(engine, 'model_info', return_value={}), patch.object(engine, 'query', return_value=self.reply(text=comment)):
            result = self.library.help(self.request(action='read', text=words))
        self.assertTrue(result['text'].endswith(questions[2]['prompt']))

    def test_paper_reading_echo_retries_once_for_a_real_language_comment(self):
        words = 'Sono uscito, ma la libreria era chiusa.'
        question = self.library.chapter(self.book, 1)['sections'][0]['questions'][0]['prompt']
        comment = '« Sono uscito » exprime une action achevée. « Era chiusa » décrit l’état de la librairie à ce moment-là.'
        responses = [self.reply(text='“' + words.upper() + '”\n\n' + question), self.reply(text=comment)]
        with patch.object(engine, 'model_info', return_value={}), patch.object(engine, 'query', side_effect=responses) as query:
            result = self.library.help(self.request(action='read', text=words))
        self.assertEqual(query.call_count, 2)
        self.assertIn(comment, result['text'])
        self.assertTrue(result['text'].endswith(question))
        self.assertEqual(result['feedback_kind'], 'transcript')
        self.assertEqual(result['heard'], words)
        initial, retry = [call.args[1] for call in query.call_args_list]
        self.assertEqual(set(initial['format']['properties']), {'text'})
        self.assertIn('actual teaching COMMENT in French', initial['messages'][0]['content'])
        self.assertIn('maximum of TWO short sentences in French', retry['messages'][0]['content'])
        self.assertIn('never claim to hear pronunciation', retry['messages'][0]['content'])
        for payload in (initial, retry):
            instructions = payload['messages'][0]['content']
            self.assertIn('EXACT existing learner words', instructions)
            self.assertIn('Identify the tense actually used and recognize it when correctly used', instructions)
            self.assertIn('Do not propose replacements unless there is a clear actual grammatical error', instructions)
        self.assertIn('Do not invent an unrelated example from the chapter', initial['messages'][0]['content'])
        self.assertNotIn('images', retry['messages'][-1])
        self.assertEqual(query.call_args.kwargs['timeout'], 60)
        history = self.library.chapter(self.book, 1)['history']
        self.assertEqual(len(history), 2)
        self.assertEqual(history[0]['content'], words)
        self.assertIn(comment, history[1]['content'])

    def test_repeated_echo_is_a_discussion_fallback_without_invented_pronunciation(self):
        words = 'La libreria era chiusa.'
        question = self.library.chapter(self.book, 1)['sections'][0]['questions'][0]['prompt']
        responses = [self.reply(heard=words, pronunciation='« ' + words.upper() + ' »'),
                     self.reply(text=words), self.reply(text=words + '\n' + question)]
        with patch.object(engine, 'model_info', return_value={'capabilities': ['audio']}), patch.object(engine, 'wav_audio', return_value=b'audio fixture'), patch.object(engine, 'query', side_effect=responses) as query:
            result = self.library.help(self.request(action='read', audio='YQ==', language='en'))
        self.assertEqual(query.call_count, 3)  # Listening, initial comment, one retry.
        self.assertEqual(result['feedback_kind'], 'discussion')
        self.assertEqual(result['heard'], words)
        self.assertIn('could not obtain a reliable language comment', result['text'])
        self.assertNotIn(words, result['text'])
        self.assertNotIn('pronunciation', result['text'])
        self.assertTrue(result['text'].endswith(question))
        self.assertEqual(len(self.library.chapter(self.book, 1)['history']), 2)

    def test_answer_grading_acknowledges_sparse_context_and_translation_uses_supplied_phrase(self):
        chapter = self.library.chapter(self.book, 1)
        question = chapter['sections'][0]['questions'][0]
        response = self.reply(text='Une réponse prudente.', heard='')
        with patch.object(engine, 'model_info', return_value={}), patch.object(engine, 'query', return_value=response) as query:
            self.library.help(self.request(action='answer', question_id=question['id'], text='Un dettaglio della mia copia.'))
            self.library.help(self.request(action='translate', text='una breve espressione', language='en'))
        answer = query.call_args_list[0].args[1]['messages']
        self.assertIn('instead of marking them wrong', answer[0]['content'])
        self.assertIn('If factual details are not supplied', answer[0]['content'])
        self.assertIn('Editions can differ in chapter numbering or translation', answer[0]['content'])
        self.assertIn('ask for their chapter/page number or a brief phrase before declaring it incorrect', answer[0]['content'])
        self.assertIn(chapter['paper_lesson']['context'], answer[-1]['content'])
        self.assertIn('<factual_anchors>', answer[-1]['content'])
        self.assertIn(chapter['paper_lesson']['teacher_notes'], answer[-1]['content'])
        next_lesson = self.library.chapter(self.book, 2)['paper_lesson']
        self.assertNotIn(next_lesson['context'], answer[-1]['content'])
        self.assertNotIn(next_lesson['teacher_notes'], answer[-1]['content'])
        translation = query.call_args_list[1].args[1]['messages']
        self.assertEqual(translation[-1]['content'], 'una breve espressione')
        with patch.object(engine, 'model_info', side_effect=AssertionError('Empty translation must be rejected first')):
            with self.assertRaises(ValueError):
                self.library.help(self.request(action='translate'))

    def test_notes_validation_is_atomic_and_digital_import_protects_used_paper_lessons(self):
        self.library.import_book({'book_id': self.book, 'chapters': [{'number': 1, 'text': 'Testo fornito dal lettore.'}]})
        self.assertEqual(self.library.chapter(self.book, 1)['mode'], 'reading')
        self.assertEqual(self.library.catalog()['books'][1]['paper_chapters'], 34)
        self.library.save_progress(self.request(chapter=2, section_id='c2-paper', notes='Preservare queste note.'))
        before = self.library.export()
        for notes in (None, 42, 'x' * 12001, 'bad\0note'):
            with self.subTest(notes=type(notes)), self.assertRaises(ValueError):
                self.library.save_progress(self.request(chapter=2, section_id='c2-paper', notes=notes, completed=True,
                                                         completed_sections=['c2-paper']))
            self.assertEqual(self.library.export(), before)
        payload = {'book_id': self.book, 'chapters': [{'number': 2, 'text': 'Testo sostitutivo fornito dal lettore.'}]}
        with self.assertRaisesRegex(ValueError, 'learning records'):
            self.library.import_book(payload)
        self.assertEqual(self.library.export(), before)
        # A discussion without a progress row also counts as learner work.
        with self.store.connect() as db:
            db.execute('INSERT INTO story_exchanges(book,chapter,section,role,content,created) VALUES (?,?,?,?,?,?)',
                       (self.book, 3, 'c3-paper', 'user', 'Una domanda da conservare.', 'now'))
        with self.assertRaises(ValueError):
            self.library.import_book({'book_id': self.book, 'chapters': [{'number': 3, 'text': 'Un testo diverso.'}]})
        self.library.import_book({**payload, 'replace': True})
        self.assertEqual(self.library.chapter(self.book, 2)['mode'], 'reading')
        self.assertEqual(self.library.chapter(self.book, 2)['progress']['notes'], '')
        self.assertEqual(self.library.chapter(self.book, 3)['history'][0]['content'], 'Una domanda da conservare.')


if __name__ == '__main__':
    unittest.main()
