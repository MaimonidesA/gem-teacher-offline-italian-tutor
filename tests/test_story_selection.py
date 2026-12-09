import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from teacher import config, engine
from teacher.store import Store
from teacher.story import StoryLibrary


class StorySelectionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        data = patch.object(config, 'DATA', Path(temporary.name))
        data.start()
        self.addCleanup(data.stop)
        self.store = Store(Path(temporary.name) / 'reader.sqlite3')
        self.library = StoryLibrary(self.store)
        self.passage = '«Caffè», disse l’astronauta 🚀. La parola indica la bevanda.\n\nPoi si sedette vicino alla finestra.'
        first = 'La volpe osservava il cielo. ' + 'Il pianeta era lontano. ' * 25
        second = 'Il pilota aspettava nel deserto. ' + 'La sabbia era dorata. ' * 25
        self.library.import_book({'replace': True, 'chapters': [
            {'number': 1, 'text': self.passage},
            {'number': 2, 'text': first + '\n\n' + second},
        ]})

    def request(self, **updates):
        return {'book_id': 'little-prince', 'chapter': 1, 'section_id': 'c1-s1',
                'action': 'explain', 'selected_text': 'Caffè', **updates}

    def reply(self, text='Une explication précise.'):
        return {'message': {'content': json.dumps({'text': text, 'heard': ''})}}

    def test_selected_translation_uses_only_quote_with_current_section_context_in_french_and_english(self):
        progress = self.library.chapter('little-prince', 1)['progress']
        for language, support in [('fr', 'French'), ('en', 'English')]:
            with self.subTest(language=language), patch.object(engine, 'model_info', return_value={}), \
                    patch.object(engine, 'query', return_value=self.reply()) as query:
                result = self.library.help(self.request(action='translate', language=language))
            messages = query.call_args.args[1]['messages']
            self.assertEqual(len(messages), 2)  # Previous exchanges cannot change the translation target.
            self.assertIn(f'into {support}', messages[0]['content'])
            self.assertIn('Translate ONLY selected_text', messages[0]['content'])
            self.assertIn('do not translate or summarize section_context', messages[0]['content'])
            self.assertEqual(json.loads(messages[-1]['content']), {
                'selected_text': 'Caffè', 'section_context': self.passage})
            self.assertEqual(result['selected_text'], 'Caffè')
            self.assertEqual((result['language'], result['heard'], result['feedback_kind'], result['audio_used']),
                             (language, '', 'text', False))
        chapter = self.library.chapter('little-prince', 1)
        self.assertEqual(chapter['progress'], progress)
        self.assertEqual(chapter['history'][0]['content'], '[translate selection]\nCaffè')

    def test_custom_question_is_separate_from_quote_and_never_graded_as_an_answer(self):
        for language, support, question in [('fr', 'French', 'Pourquoi cet accent ?'),
                                             ('en', 'English', 'Why is this accent used?')]:
            with self.subTest(language=language), patch.object(engine, 'model_info', return_value={}), \
                    patch.object(engine, 'query', return_value=self.reply()) as query:
                result = self.library.help(self.request(language=language, text=question))
            messages = query.call_args.args[1]['messages']
            self.assertEqual(len(messages), 2)
            self.assertIn(f'feedback in {support}', messages[0]['content'])
            self.assertIn('not a learner answer or reading attempt', messages[0]['content'])
            self.assertEqual(json.loads(messages[-1]['content']), {
                'selected_text': 'Caffè', 'section_context': self.passage, 'learner_question': question})
            self.assertEqual(result['selected_text'], 'Caffè')
            chapter = self.library.chapter('little-prince', 1)
            self.assertEqual(chapter['history'][-2]['content'], '[explain selection]\nCaffè\n\n' + question)
            self.assertEqual(chapter['progress']['answers'], {})
            self.assertEqual(chapter['progress']['completed_sections'], [])

    def test_exact_unicode_and_paragraph_selection_preserve_text_and_default_support_language(self):
        self.store.update_settings({'base': 'en'})
        selected = 'l’astronauta 🚀. La parola indica la bevanda.\n\nPoi'
        with patch.object(engine, 'model_info', return_value={}), \
                patch.object(engine, 'query', return_value=self.reply()) as query:
            result = self.library.help(self.request(selected_text='  ' + selected + '  '))
        self.assertEqual(result['selected_text'], selected)
        self.assertEqual(result['language'], 'en')
        self.assertEqual(json.loads(query.call_args.args[1]['messages'][-1]['content'])['selected_text'], selected)

    def test_invalid_selection_rejected_before_model_without_progress_or_history_changes(self):
        before = self.library.export()
        invalid = [None, False, 4, [], {}, '', ' \n ', 'x' * 1501, 'Caffè\0',
                   'caffè', 'Caffe\u0300', 'non presente', 'bevanda. Poi',
                   'Caffè Poi', 'La volpe']
        with patch.object(engine, 'model_info', side_effect=AssertionError('Invalid input must not reach model')):
            for selected in invalid:
                with self.subTest(selected=repr(selected)[:70]), self.assertRaises(ValueError):
                    self.library.help(self.request(selected_text=selected))
                self.assertEqual(self.library.export(), before)

    def test_selection_rejects_cross_section_cross_chapter_and_cross_book_text(self):
        sections = self.library.chapter('little-prince', 2)['sections']
        self.assertEqual(len(sections), 2)
        invalid = [self.request(chapter=2, section_id='c2-s1'),
                   self.request(chapter=2, section_id='c2-s1', selected_text='Il pilota'),
                   self.request(chapter=2, section_id='c2-s2', selected_text='La volpe'),
                   self.request(section_id='c2-s1'),
                   self.request(book_id='hitchhikers-guide', section_id='c1-paper')]
        before = self.library.export()
        with patch.object(engine, 'model_info', side_effect=AssertionError('Invalid selection must not reach model')):
            for request in invalid:
                with self.subTest(request=request), self.assertRaises(ValueError):
                    self.library.help(request)
        self.assertEqual(self.library.export(), before)

    def test_selection_rejects_incompatible_actions_recordings_and_exercise_questions(self):
        invalid = [{'action': action} for action in ('answer', 'read', 'discuss', 'unknown')]
        invalid += [{'audio': 'YQ=='}, {'audio': ''}, {'question_id': 'c1-q1'},
                    {'action': 'translate', 'text': 'Why is this word used?'}, {'language': 'it'}]
        with patch.object(engine, 'model_info', side_effect=AssertionError('Invalid combination must not reach model')):
            for update in invalid:
                with self.subTest(update=update), self.assertRaises(ValueError):
                    self.library.help(self.request(**update))
        self.assertEqual(self.library.chapter('little-prince', 1)['history'], [])

    def test_failed_selected_help_does_not_save_exchange_or_advance_reading(self):
        before = self.library.export()
        with patch.object(engine, 'model_info', return_value={}), \
                patch.object(engine, 'query', return_value={'message': {'content': 'broken'}}):
            with self.assertRaises(ValueError):
                self.library.help(self.request())
        self.assertEqual(self.library.export(), before)


if __name__ == '__main__':
    unittest.main()
