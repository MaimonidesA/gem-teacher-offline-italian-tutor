import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from teacher import config, engine
from teacher.spoken_text import speech_text
from teacher.store import Store
from teacher.story import StoryLibrary, explanation_translation


class StorySpeechTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        data = patch.object(config, 'DATA', Path(temporary.name))
        data.start()
        self.addCleanup(data.stop)
        self.store = Store(Path(temporary.name) / 'learner.sqlite3')
        self.library = StoryLibrary(self.store)
        self.library.import_book({'replace': True, 'chapters': [{'number': 1, 'text': 'Avevo sei anni e guardavo le stelle.'}]})

    @staticmethod
    def reply(text):
        return {'message': {'content': json.dumps({'text': text, 'heard': ''})}}

    def assert_complete_speech(self, result):
        self.assertEqual(''.join(segment['text'] for segment in result['speech_segments']), speech_text(result['text']))
        self.assertTrue(all(segment['language'] in ('it', 'fr', 'en') and segment['text'].strip()
                            for segment in result['speech_segments']))

    def test_translate_displayed_explanation_keeps_italian_examples_and_voices(self):
        parts = [{'text': 'Le mot ', 'language': 'fr'}, {'text': 'sbadigliò', 'language': 'it'},
                 {'text': ' vient de ', 'language': 'fr'}, {'text': 'sbadigliare', 'language': 'it'},
                 {'text': ' et signifie « il bâilla ».', 'language': 'fr'}]
        request = {'text': ''.join(s['text'] for s in parts), 'language': 'en', 'speech_segments': parts}
        good = self.reply('The word [[IT1]] comes from [[IT2]] and means “he yawned”.')
        for bad in ('Missing [[IT1]]', 'Wrong order [[IT2]] and [[IT1]]', 'Extra [[IT1]] [[IT2]] [[IT3]]'):
            with self.subTest(bad=bad), patch.object(engine, 'model_info', return_value={}), \
                    patch.object(engine, 'query', side_effect=[self.reply(bad), good]) as query:
                translated = explanation_translation(request, 'test-model')
            self.assertEqual(query.call_count, 2)
            self.assertNotIn('sbadigliare', query.call_args.args[1]['messages'][1]['content'])
            self.assertEqual(translated['text'], 'The word sbadigliò comes from sbadigliare and means “he yawned”.')
            self.assertEqual([s['language'] for s in translated['speech_segments']], ['en', 'it', 'en', 'it', 'en'])
            self.assert_complete_speech(translated)

    def test_explanation_translation_retries_a_copied_french_definition_as_prose(self):
        for quote in ('« il se leva »', '“il se leva”', '"il se leva"', "'il se leva'"):
            source = f'Cela signifie {quote}.'
            replies = [self.reply('This means "il se leva".'), self.reply('This means he got up.')]
            with self.subTest(quote=quote), patch.object(engine, 'model_info', return_value={}), \
                    patch.object(engine, 'query', side_effect=replies) as query:
                translated = explanation_translation({'text': source, 'language': 'en'}, 'test-model')
            self.assertEqual(query.call_args.args[1]['messages'][1]['content'], 'Cela signifie il se leva.')
            self.assertEqual(translated['text'], 'This means he got up.')

    def test_explanation_translation_rejects_repeated_french_or_incomplete_output(self):
        text = 'Cela signifie qu’il a bâillé.'
        for response in (self.reply(text), self.reply('***'), {**self.reply('He'), 'done_reason': 'length'}):
            with self.subTest(response=response), patch.object(engine, 'model_info', return_value={}), \
                    patch.object(engine, 'query', return_value=response) as query, self.assertRaises(ValueError):
                explanation_translation({'text': text, 'language': 'en'}, 'test-model')
            self.assertEqual(query.call_count, 2)

    def test_help_returns_clean_text_and_voice_switches_without_an_additional_model_call(self):
        response = 'La phrase <it>Avevo sei anni</it> signifie j’avais six ans, ou <en>I was six years old.</en>'
        with patch.object(engine, 'model_info', return_value={}), patch.object(engine, 'query', return_value=self.reply(response)) as query:
            result = self.library.help({'chapter': 1, 'action': 'explain', 'selected_text': 'Avevo sei anni'})
        query.assert_called_once()
        self.assertEqual(set(query.call_args.args[1]['format']['properties']), {'text'})
        self.assertNotIn('<it>', result['text'])
        self.assertEqual([segment['language'] for segment in result['speech_segments']], ['fr', 'it', 'fr', 'en'])
        self.assert_complete_speech(result)
        self.assertEqual(self.library.chapter('little-prince', 1)['history'][-1]['content'], result['text'])
        self.assertEqual(self.library.chapter('little-prince', 1)['sections'][0]['text'], 'Avevo sei anni e guardavo le stelle.')

    def test_untagged_selected_italian_quote_uses_italian_but_ordinary_support_words_do_not(self):
        with patch.object(engine, 'model_info', return_value={}), patch.object(engine, 'query', return_value=self.reply('**Avevo sei anni** means I was six years old.')):
            result = self.library.help({'chapter': 1, 'action': 'explain', 'language': 'en', 'selected_text': 'Avevo sei anni'})
        self.assertEqual([segment['language'] for segment in result['speech_segments']], ['it', 'en'])
        self.assertEqual(result['speech_segments'][0]['text'], 'Avevo sei anni')
        self.assert_complete_speech(result)

    def test_early_unclear_audio_fallback_also_has_complete_support_language_speech(self):
        with patch.object(engine, 'model_info', return_value={'capabilities': ['audio']}), \
                patch.object(engine, 'wav_audio', return_value=b'audio'), \
                patch('teacher.story.native_evidence', return_value=('', '', None)), \
                patch.object(engine, 'query', side_effect=AssertionError('Unclear audio should not request feedback')):
            result = self.library.help({'chapter': 1, 'action': 'read', 'audio': 'YQ==', 'language': 'en'})
        self.assertEqual(result['feedback_kind'], 'unclear')
        self.assertEqual([segment['language'] for segment in result['speech_segments']], ['en'])
        self.assert_complete_speech(result)

    def test_paper_echo_retry_disclosure_and_appended_question_keep_their_voices(self):
        words = 'La libreria era chiusa.'
        question = self.library.chapter('hitchhikers-guide', 1)['sections'][0]['questions'][0]['prompt']
        responses = [self.reply('<it>' + words + '</it>'), self.reply('<it>Era chiusa</it> décrit un état passé.')]
        with patch.object(engine, 'model_info', return_value={}), patch.object(engine, 'query', side_effect=responses) as query:
            result = self.library.help({'book_id': 'hitchhikers-guide', 'chapter': 1, 'action': 'read', 'text': words})
        self.assertEqual(query.call_count, 2)
        self.assertEqual(result['heard_language'], 'it')
        self.assertIn('inside its language tag', query.call_args_list[1].args[1]['messages'][0]['content'])
        self.assertEqual(result['text'].count(question), 1)
        self.assertEqual(result['speech_segments'][0]['language'], 'fr')
        self.assertIn('prononciation', result['speech_segments'][0]['text'])
        self.assertEqual(result['speech_segments'][-1], {'text': question, 'language': 'it'})
        self.assert_complete_speech(result)

    def test_empty_normalized_model_output_is_rejected_without_writing_history(self):
        before = self.library.export()
        requests = [{'chapter': 1, 'action': 'explain', 'text': 'Spiega questa frase.'},
                    {'book_id': 'hitchhikers-guide', 'chapter': 1, 'action': 'read', 'text': 'Una frase.'}]
        for request in requests:
            for empty in ('<it></it>', '<fr> \n </fr>', '***', '```\n```'):
                with self.subTest(request=request, empty=empty), patch.object(engine, 'model_info', return_value={}), \
                        patch.object(engine, 'query', return_value=self.reply(empty)), \
                        self.assertRaisesRegex(ValueError, 'Incomplete teacher response'):
                    self.library.help(request)
                self.assertEqual(self.library.export(), before)

    def test_paper_question_already_in_model_response_is_not_duplicated_and_gets_italian_voice(self):
        question = self.library.chapter('hitchhikers-guide', 1)['sections'][0]['questions'][0]['prompt']
        first = question.split()[0]
        variants = [question, question.replace(first, '<it>' + first + '</it>', 1),
                    question.replace(first, '**<it>' + first + '</it>**', 1)]
        for variant in variants:
            with self.subTest(variant=variant), patch.object(engine, 'model_info', return_value={}), \
                    patch.object(engine, 'query', return_value=self.reply('Une remarque.\n\n' + variant)):
                result = self.library.help({'book_id': 'hitchhikers-guide', 'chapter': 1, 'action': 'read', 'text': 'Una frase.'})
            self.assertEqual(speech_text(result['text']).count(question), 1)
            self.assertEqual(result['speech_segments'][-1], {'text': question, 'language': 'it'})
            self.assert_complete_speech(result)

    def test_only_reading_supplies_italian_transcript_for_quoted_phrase_fallback(self):
        response = ('Le verbe <it>Avere</it> est l’auxiliaire. La forme *avere* revient dans la construction '
                    '(*avevo messo*). Les mots avevo messo restent ici sans annotation.')
        with patch.object(engine, 'model_info', return_value={}), patch.object(engine, 'query', return_value=self.reply(response)) as query:
            read = self.library.help({'book_id': 'hitchhikers-guide', 'chapter': 1, 'action': 'read',
                                     'text': 'Avevo messo il libro sul tavolo.'})
            explain = self.library.help({'book_id': 'hitchhikers-guide', 'chapter': 1, 'action': 'explain',
                                        'text': 'Avevo messo il libro sul tavolo.'})
        self.assertEqual(query.call_count, 2)  # No language-identification inference.
        read_italian = [segment['text'] for segment in read['speech_segments'] if segment['language'] == 'it']
        self.assertEqual(read_italian[:3], ['Avere', 'avere', 'avevo messo'])
        explain_italian = [segment['text'] for segment in explain['speech_segments'] if segment['language'] == 'it']
        self.assertEqual(explain_italian, ['Avere', 'avere'])
        for result in (read, explain):
            self.assertTrue(any('Les mots avevo messo restent ici sans annotation.' in segment['text']
                                for segment in result['speech_segments'] if segment['language'] == 'fr'))
            self.assert_complete_speech(result)

    def test_feedback_voice_segments_persist_without_changing_legacy_answer_contract(self):
        chapter = self.library.chapter('little-prince', 1)
        first, second = chapter['sections'][0]['questions'][:2]
        feedback = 'Le mot **avevo** est italien.'
        segments = [{'text': 'Le mot ', 'language': 'fr'}, {'text': 'avevo', 'language': 'it'},
                    {'text': ' est italien.', 'language': 'fr'}]
        answers = {first['id']: {'answer': 'Sei anni.', 'feedback': feedback, 'language': 'fr', 'speech_segments': segments},
                   second['id']: {'answer': 'Una stella.', 'feedback': 'Correct.', 'language': 'en'}}
        saved = self.library.save_progress({'chapter': 1, 'answers': answers})
        self.assertEqual(saved['answers'], answers)
        self.assertEqual(self.library.notebook('little-prince', 1)['chapters'][0]['progress']['answers'], answers)
        self.assertEqual(StoryLibrary(self.store).chapter('little-prince', 1)['progress']['answers'], answers)
        before = self.library.export()
        for invalid in (segments[:-1], [{'text': speech_text(feedback), 'language': 'xx'}], []):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.library.save_progress({'chapter': 1, 'answers': {first['id']: {**answers[first['id']], 'speech_segments': invalid}}})
            self.assertEqual(self.library.export(), before)


if __name__ == '__main__':
    unittest.main()
