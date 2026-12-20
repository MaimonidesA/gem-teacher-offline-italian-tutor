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
        for language, support, word in [('fr', 'French', 'Café'), ('en', 'English', 'Coffee')]:
            with self.subTest(language=language), patch.object(engine, 'model_info', return_value={}), \
                    patch.object(engine, 'query', return_value=self.reply(word)) as query:
                result = self.library.help(self.request(action='translate', language=language))
            messages = query.call_args.args[1]['messages']
            self.assertEqual(len(messages), 2)  # Previous exchanges cannot change the translation target.
            self.assertIn(f'into {support}', messages[0]['content'])
            self.assertIn('Translate ONLY selected_text', messages[0]['content'])
            self.assertIn('do not translate or summarize section_context', messages[0]['content'])
            self.assertNotIn('<it>', json.dumps(query.call_args.args[1]))
            self.assertEqual(result['speech_segments'], [{'text': word, 'language': language}])
            self.assertEqual(json.loads(messages[-1]['content']), {
                'selected_text': 'Caffè', 'section_context': self.passage})
            self.assertEqual(result['selected_text'], 'Caffè')
            self.assertEqual((result['language'], result['heard'], result['feedback_kind'], result['audio_used']),
                             (language, '', 'text', False))
        chapter = self.library.chapter('little-prince', 1)
        self.assertEqual(chapter['progress'], progress)
        self.assertEqual(chapter['history'][0]['content'], '[translate selection]\nCaffè')

    def test_translation_retries_source_pairs_or_whole_context_for_short_selections(self):
        for first in ('<it>Caffè</it> means <en>coffee</en>.', 'Coffee (<it>Caffè</it>)', 'Coffee</text>,',
                      '“Coffee,” said the astronaut. The word indicates the drink. Then he sat by the window.'):
            with self.subTest(first=first), patch.object(engine, 'model_info', return_value={}), \
                    patch.object(engine, 'query', side_effect=[self.reply(first), self.reply('Coffee')]) as query:
                result = self.library.help(self.request(action='translate', language='en'))
            self.assertEqual(query.call_count, 2)
            self.assertEqual(query.call_args.args[1]['messages'][-1]['content'], 'Caffè')
            self.assertEqual(result['text'], 'Coffee')
            self.assertEqual(result['speech_segments'], [{'text': 'Coffee', 'language': 'en'}])
        history = self.library.chapter('little-prince', 1)['history']
        self.assertEqual([row['content'] for row in history if row['role'] == 'assistant'], ['Coffee'] * 4)

    def test_translation_and_explanation_do_not_save_a_bare_phrase_echo(self):
        for action in ('translate', 'explain'):
            with self.subTest(action=action), patch.object(engine, 'model_info', return_value={}), \
                    patch.object(engine, 'query', return_value=self.reply('<it>La parola indica la bevanda.</it>')) as query, \
                    self.assertRaises(ValueError):
                self.library.help(self.request(action=action, selected_text='La parola indica la bevanda.'))
            self.assertEqual(query.call_count, 2)
        self.assertEqual(self.library.chapter('little-prince', 1)['history'], [])

    def test_selected_explanation_rephrases_echo_and_saves_only_the_real_answer(self):
        question = 'Que signifie ce mot ici ?'
        rejected = ('**<it>CAFFÈ</it>** !', question, self.passage,
                    'Le mot « selected_text » signifie…', 'Ici, <caffè> désigne la boisson.')
        for first in rejected:
            with self.subTest(first=first), patch.object(engine, 'model_info', return_value={}), \
                    patch.object(engine, 'query', side_effect=[
                        self.reply(first), self.reply('Ici, <it>caffè</it> désigne la boisson.')]) as query:
                result = self.library.help(self.request(text=question))
            initial, retry = [call.args[1] for call in query.call_args_list]
            for payload in (initial, retry):
                self.assertEqual(payload['format']['required'], ['text'])
                self.assertEqual(set(payload['format']['properties']), {'text'})
                self.assertFalse(payload['format']['additionalProperties'])
                self.assertEqual(len(payload['messages']), 2)
                self.assertIn(question, payload['messages'][1]['content'])
                self.assertIn('Caffè', payload['messages'][1]['content'])
                self.assertIn('astronauta', payload['messages'][1]['content'])
            self.assertNotEqual(initial['messages'][0], retry['messages'][0])
            self.assertNotEqual(initial['messages'][1], retry['messages'][1])
            self.assertEqual(result['text'], 'Ici, caffè désigne la boisson.')
            self.assertEqual([s['language'] for s in result['speech_segments']], ['fr', 'it', 'fr'])
        history = self.library.chapter('little-prince', 1)['history']
        self.assertEqual([r['content'] for r in history if r['role'] == 'assistant'], [result['text']] * len(rejected))

    def test_bad_explanation_retries_once_but_transport_failure_does_not(self):
        for first in (self.reply('***'), self.reply(''), {'message': {'content': '{'}},
                      {**self.reply('Cut off'), 'done_reason': 'length'}):
            with self.subTest(first=first), patch.object(engine, 'model_info', return_value={}), \
                    patch.object(engine, 'query', side_effect=[first, self.reply('It means coffee here.')]) as query:
                result = self.library.help(self.request(language='en'))
                self.assertEqual(query.call_count, 2)
                self.assertEqual(result['speech_segments'], [{'text': 'It means coffee here.', 'language': 'en'}])
        before = self.library.export()
        with patch.object(engine, 'model_info', return_value={}), \
                patch.object(engine, 'query', side_effect=TimeoutError('offline')) as query, \
                self.assertRaises(TimeoutError):
            self.library.help(self.request())
        query.assert_called_once()
        self.assertEqual(self.library.export(), before)

    def test_spoken_selection_retry_never_retranscribes_or_uses_generated_heard(self):
        question = 'Come si pronuncia questa parola?'
        responses = [
            {'message': {'content': json.dumps({'heard': question, 'heard_language': 'it'})}},
            {'message': {'content': json.dumps({'text': 'Caffè', 'heard': 'Misplaced explanation.'})}},
            self.reply('The last syllable carries the stress.')]
        with patch.object(engine, 'model_info', return_value={'capabilities': ['audio']}), \
                patch.object(engine, 'wav_audio', return_value=b'a'), \
                patch.object(engine, 'query', side_effect=responses) as query:
            result = self.library.help(self.request(audio='YQ==', language='en'))
        listener, initial, retry = [call.args[1] for call in query.call_args_list]
        self.assertIn('images', listener['messages'][1])
        for payload in (initial, retry):
            self.assertNotIn('images', payload['messages'][1])
            self.assertIn(question, payload['messages'][1]['content'])
            self.assertNotIn('heard', payload['format']['properties'])
        self.assertEqual(result['heard'], question)
        self.assertEqual(result['heard_language'], 'it')
        self.assertEqual(result['text'], 'The last syllable carries the stress.')
        self.assertEqual(len(self.library.chapter('little-prince', 1)['history']), 2)

    def test_section_and_question_translations_ignore_accidental_voice_labels(self):
        question = self.library.chapter('little-prince', 1)['questions'][0]
        for extra, source in [({}, self.passage), ({'question_id': question['id']}, question['prompt'])]:
            with self.subTest(extra=extra), patch.object(engine, 'model_info', return_value={}), \
                    patch.object(engine, 'query', return_value=self.reply('Voici **<it>le café</it>**.\n\n<en>Bonjour !</en>')) as query:
                result = self.library.help({'chapter': 1, 'action': 'translate', 'language': 'fr', **extra})
            query.assert_called_once()
            self.assertEqual(query.call_args.args[1]['messages'][-1]['content'], source)
            self.assertEqual(result['text'], 'Voici le café.\n\nBonjour !')
            self.assertEqual(result['speech_segments'], [{'text': result['text'], 'language': 'fr'}])

    def test_transcript_translation_is_separate_from_book_question_and_previous_conversation(self):
        transcript = 'Je veux répéter cette phrase.'
        for book, language, translation in [('little-prince', 'en', 'I want to repeat that sentence.'),
                                            ('hitchhikers-guide', 'fr', transcript)]:
            with self.subTest(book=book), patch.object(engine, 'model_info', return_value={}), \
                    patch.object(engine, 'query', return_value=self.reply(translation)) as query:
                result = self.library.help({'book_id': book, 'chapter': 1, 'action': 'translate',
                                            'transcript': transcript, 'language': language})
            query.assert_called_once()
            messages = query.call_args.args[1]['messages']
            self.assertEqual(len(messages), 2)
            self.assertEqual(messages[-1]['content'], transcript)
            self.assertEqual(result['speech_segments'], [{'text': translation, 'language': language}])
            self.assertEqual(result['heard'], '')
            history = self.library.chapter(book, 1)['history']
            self.assertEqual(history[-2]['content'], '[translate transcript]\n' + transcript)
            self.assertEqual(history[-1]['content'], translation)

    def test_invalid_or_ambiguous_transcript_rejected_before_model(self):
        request = {'chapter': 1, 'action': 'translate', 'transcript': 'Una frase nuova.'}
        invalid = [{'transcript': value} for value in (None, '', '  ', 'a' * 3501, 'a\0b', {}, 3)]
        invalid += [{'selected_text': 'Caffè'}, {'question_id': 'c1-q1'}, {'text': 'Caffè'}, {'action': 'read'},
                    {'action': 'explain'}, {'audio': 'YQ=='}, {'teacher_context': {'text': 'Une phrase.', 'language': 'fr'}}]
        with patch.object(engine, 'model_info', side_effect=AssertionError('Invalid requests must not reach model')):
            for extra in invalid:
                with self.subTest(extra=repr(extra)[:80]), self.assertRaises(ValueError):
                    self.library.help({**request, **extra})
        self.assertEqual(self.library.chapter('little-prince', 1)['history'], [])

    def test_custom_question_is_separate_from_quote_and_never_graded_as_an_answer(self):
        for language, support, question in [('fr', 'French', 'Pourquoi cet accent ?'),
                                             ('en', 'English', 'Why is this accent used?')]:
            with self.subTest(language=language), patch.object(engine, 'model_info', return_value={}), \
                    patch.object(engine, 'query', return_value=self.reply()) as query:
                result = self.library.help(self.request(language=language, text=question))
            messages = query.call_args.args[1]['messages']
            self.assertEqual(len(messages), 2)
            self.assertIn(f'in simple {support}', messages[0]['content'])
            self.assertIn('not a learner answer or reading attempt', messages[0]['content'])
            self.assertEqual(json.loads(messages[-1]['content']), {
                'selected_text': 'Caffè', 'section_context': self.passage, 'learner_question': question})
            self.assertEqual(result['selected_text'], 'Caffè')
            chapter = self.library.chapter('little-prince', 1)
            self.assertEqual(chapter['history'][-2]['content'], '[explain selection]\nCaffè\n\n' + question)
            self.assertEqual(chapter['progress']['answers'], {})
            self.assertEqual(chapter['progress']['completed_sections'], [])

    def test_recorded_question_transcribed_without_quote_then_explained_in_context(self):
        progress = self.library.chapter('little-prince', 1)['progress']
        for spoken, question, target in [('fr', 'Pourquoi cet accent ?', 'en'),
                                         ('it', 'Perché c’è questo accento?', 'fr'),
                                         ('en', 'Why is this accent used?', 'fr')]:
            listening = {'heard': question, 'heard_language': spoken, 'pronunciation': ''}
            responses = [{'message': {'content': json.dumps(listening)}}, self.reply()]
            with self.subTest(spoken=spoken), patch.object(engine, 'model_info', return_value={'capabilities': ['audio']}), \
                    patch.object(engine, 'wav_audio', return_value=b'a'), \
                    patch.object(engine, 'query', side_effect=responses) as query:
                result = self.library.help(self.request(language=target, audio='YQ=='))
            listener, teacher = [call.args[1] for call in query.call_args_list]
            self.assertEqual(listener['options']['num_ctx'], teacher['options']['num_ctx'])
            self.assertEqual(listener['messages'][-1]['images'], ['YQ=='])
            self.assertNotIn('Caffè', json.dumps(listener, ensure_ascii=False))
            self.assertNotIn('astronauta', json.dumps(listener))
            self.assertIn('Italian, French or English', listener['format']['properties']['heard']['description'])
            self.assertIn(spoken, listener['format']['properties']['heard_language']['enum'])
            self.assertEqual(len(teacher['messages']), 2)
            self.assertNotIn('images', teacher['messages'][-1])
            self.assertEqual(json.loads(teacher['messages'][-1]['content']), {
                'selected_text': 'Caffè', 'section_context': self.passage, 'learner_question': question})
            self.assertEqual((result['selected_text'], result['heard'], result['heard_language'], result['language']),
                             ('Caffè', question, spoken, target))
            chapter = self.library.chapter('little-prince', 1)
            self.assertEqual(chapter['history'][-2]['content'], '[explain selection]\nCaffè\n\n' + question)
            self.assertEqual(chapter['progress'], progress)

    def test_whisper_selection_preserves_the_question_without_assuming_italian(self):
        question = 'Can I use this word on its own?'
        with patch.object(engine, 'model_info', return_value={}), patch.object(engine, 'wav_audio', return_value=b'a'), \
                patch('teacher.speech.transcribe', return_value=question) as transcribe, \
                patch.object(engine, 'query', return_value=self.reply()) as query:
            result = self.library.help(self.request(audio='YQ=='))
        transcribe.assert_called_once_with(b'a', 'auto')
        query.assert_called_once()
        self.assertEqual(json.loads(query.call_args.args[1]['messages'][-1]['content'])['learner_question'], question)
        self.assertEqual(result['heard'], question)
        self.assertNotIn('heard_language', result)

    def test_unclear_spoken_question_preserves_selection_without_saving_or_guessing(self):
        before = self.library.export()
        with patch.object(engine, 'model_info', return_value={'capabilities': ['audio']}), \
                patch.object(engine, 'wav_audio', return_value=b'a'), \
                patch.object(engine, 'query', return_value=self.reply()) as query:
            result = self.library.help(self.request(audio='YQ=='))
        query.assert_called_once()
        self.assertEqual((result['feedback_kind'], result['heard'], result['selected_text']), ('unclear', '', 'Caffè'))
        self.assertNotIn('heard_language', result)
        self.assertEqual(self.library.export(), before)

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
        invalid += [{'audio': value} for value in (None, '', '  ', 1, {})]
        invalid += [{'audio': 'YQ==', 'action': 'translate'}, {'audio': 'YQ==', 'text': 'Why?'},
                    {'audio': 'YQ==', 'teacher_context': {'text': 'Bonjour.', 'language': 'fr'}},
                    {'audio': 'YQ==', 'selected_text': 'La volpe'}, {'audio': 'YQ==', 'question_id': 'c1-q1'},
                    {'question_id': 'c1-q1'},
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
