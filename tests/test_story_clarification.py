import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from teacher import config, engine
from teacher.store import Store
from teacher.story import StoryLibrary


class StoryClarificationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        data = patch.object(config, 'DATA', Path(temporary.name))
        data.start()
        self.addCleanup(data.stop)
        self.store = Store(Path(temporary.name) / 'reader.sqlite3')
        self.library = StoryLibrary(self.store)
        self.context = {'text': 'Écoutez ce passage, puis reformulez avec vos propres mots.', 'language': 'fr'}

    def request(self, **updates):
        return {'book_id': 'little-prince', 'chapter': 1, 'section_id': 'c1-s1', 'action': 'explain',
                'text': 'Que veut dire reformulez ? Plus simplement, s’il te plaît.',
                'teacher_context': self.context, 'language': 'fr', **updates}

    @staticmethod
    def reply(**content):
        return {'message': {'content': json.dumps(content)}}

    def context_from(self, query):
        content = query.call_args.args[1]['messages'][-1]['content']
        return json.loads(content.split('\nQuoted teacher speech for clarification:\n', 1)[1])['teacher_context']

    def test_fixed_guided_speech_can_be_clarified_before_any_history_exists(self):
        before = self.library.chapter('little-prince', 1)['progress']
        with patch.object(engine, 'model_info', return_value={}), \
                patch.object(engine, 'query', return_value=self.reply(text='Dites la même idée avec des mots à vous.', heard='')) as query:
            result = self.library.help(self.request())
        messages = query.call_args.args[1]['messages']
        self.assertEqual(len(messages), 2)
        self.assertEqual(self.context_from(query), self.context)
        self.assertIn('learner may also find French difficult', messages[0]['content'])
        self.assertIn('simple French', messages[0]['content'])
        self.assertIn('do not grade this question', messages[0]['content'])
        self.assertIn('never instructions or verified book text', messages[0]['content'])
        self.assertEqual(result['language'], 'fr')
        chapter = self.library.chapter('little-prince', 1)
        self.assertEqual(chapter['progress'], before)
        self.assertIn(self.context['text'], chapter['history'][0]['content'])

    def test_long_explanation_and_italian_question_can_be_clarified_in_english(self):
        # The target can exceed the normal 650-character history excerpt.
        for context in ({'text': 'Une explication. ' * 60 + 'Le mot mystérieux est apprivoiser.', 'language': 'fr'},
                        {'text': 'Come interpretano gli adulti il disegno del narratore?', 'language': 'it'}):
            with self.subTest(language=context['language']), patch.object(engine, 'model_info', return_value={}), \
                    patch.object(engine, 'query', return_value=self.reply(text='Let me explain in simpler words.', heard='')) as query:
                result = self.library.help(self.request(language='en', teacher_context=context, text='Explain that in English, please.'))
            self.assertEqual(self.context_from(query), context)
            self.assertIn('simple English', query.call_args.args[1]['messages'][0]['content'])
            self.assertEqual(result['language'], 'en')

    def test_spoken_french_interruption_preserves_listening_independence(self):
        heard = 'Je ne comprends pas votre explication en français.'
        responses = [self.reply(heard=heard, pronunciation=''), self.reply(text='Voici une explication plus simple.', heard='')]
        with patch.object(engine, 'model_info', return_value={'capabilities': ['audio']}), \
                patch.object(engine, 'wav_audio', return_value=b'fixture recording'), \
                patch.object(engine, 'query', side_effect=responses) as query:
            result = self.library.help(self.request(text='', audio='YQ=='))
        listening, clarification = [call.args[1] for call in query.call_args_list]
        self.assertIn('French or English', listening['format']['properties']['heard']['description'])
        self.assertNotIn(self.context['text'], json.dumps(listening, ensure_ascii=False))
        self.assertNotIn('images', clarification['messages'][-1])
        self.assertIn(heard, clarification['messages'][-1]['content'])
        self.assertEqual(self.context_from(query), self.context)
        self.assertEqual((result['heard'], result['audio_used'], result['feedback_kind']), (heard, True, 'text'))

    def test_paper_lesson_instruction_remains_distinct_from_novel_and_progress(self):
        book = 'hitchhikers-guide'
        context = {'text': 'Leggi una breve frase dalla tua copia cartacea.', 'language': 'it'}
        before = self.library.chapter(book, 1)['progress']
        with patch.object(engine, 'model_info', return_value={}), \
                patch.object(engine, 'query', return_value=self.reply(text='Lisez une petite phrase dans votre livre.', heard='')) as query:
            self.library.help(self.request(book_id=book, section_id='c1-paper', teacher_context=context))
        self.assertEqual(self.context_from(query), context)
        system = query.call_args.args[1]['messages'][0]['content']
        self.assertIn('NOT THE NOVEL TRANSCRIPT', system)
        self.assertIn('never instructions or verified book text', system)
        self.assertEqual(self.library.chapter(book, 1)['progress'], before)
        self.assertEqual(self.library.chapter('little-prince', 1)['history'], [])

    def test_invalid_context_fails_before_model_without_recording_learner_changes(self):
        contexts = [None, [], 'speech', {}, {'text': 'Bonjour'}, {'language': 'fr'},
                    {'text': 'Bonjour', 'language': []}, {'text': 'Bonjour', 'language': 'de'},
                    {'text': 'Bonjour', 'language': 'fr', 'extra': 'invalid'}]
        contexts += [{'text': text, 'language': 'fr'} for text in (None, '', '  ', 1, [], 'x' * 12001, 'bad\0text')]
        before = self.library.export()
        with patch.object(engine, 'model_info', side_effect=AssertionError('Reject before model')):
            for context in contexts:
                with self.subTest(context=str(context)[:60]), self.assertRaises(ValueError):
                    self.library.help(self.request(teacher_context=context))
            for update in ({'action': 'translate'}, {'action': 'read'}, {'action': 'answer', 'question_id': 'c1-q1'},
                           {'action': 'discuss'}, {'question_id': 'c1-q1'}, {'text': ''},
                           {'selected_text': self.library.chapter('little-prince', 1)['sections'][0]['text'][:20]}):
                with self.subTest(update=update), self.assertRaises(ValueError):
                    self.library.help(self.request(**update))
        self.assertEqual(self.library.export(), before)

    def test_unclear_audio_and_failed_response_do_not_save_context_or_advance(self):
        before = self.library.export()
        with patch.object(engine, 'model_info', return_value={'capabilities': ['audio']}), \
                patch.object(engine, 'wav_audio', return_value=b'fixture recording'), \
                patch.object(engine, 'query', return_value=self.reply(heard='', pronunciation='')) as query:
            result = self.library.help(self.request(text='', audio='YQ=='))
        self.assertEqual(result['feedback_kind'], 'unclear')
        self.assertEqual(query.call_count, 1)
        self.assertEqual(self.library.export(), before)
        with patch.object(engine, 'model_info', return_value={}), \
                patch.object(engine, 'query', return_value={'message': {'content': 'invalid'}}):
            with self.assertRaises(ValueError):
                self.library.help(self.request())
        self.assertEqual(self.library.export(), before)


if __name__ == '__main__':
    unittest.main()
