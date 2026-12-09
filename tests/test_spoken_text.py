import unittest

from teacher.spoken_text import MAX_SEGMENTS, speech_text, spoken_response, validate_speech_segments


class SpokenTextTests(unittest.TestCase):
    def test_explicit_three_language_spans_keep_every_word_and_clean_metadata(self):
        display, segments = spoken_response('En italien, <it>avevo sei anni</it> signifie '
                                            '<fr>j’avais six ans</fr>, ou <en>I was six years old.</en>', 'fr')
        self.assertEqual(display, 'En italien, avevo sei anni signifie j’avais six ans, ou I was six years old.')
        self.assertEqual([segment['language'] for segment in segments], ['fr', 'it', 'fr', 'en'])
        self.assertEqual(segments[1]['text'], 'avevo sei anni')
        self.assertEqual(''.join(segment['text'] for segment in segments), speech_text(display))
        self.assertEqual(validate_speech_segments(display, segments), segments)

    def test_markdown_is_preserved_for_display_but_never_sent_to_the_voice(self):
        original = '## Sens\n- **<it>Avevo</it>** signifie `j’avais`.\n- [Un exemple](https://example.test).'
        display, segments = spoken_response(original, 'fr')
        self.assertEqual(display, original.replace('<it>', '').replace('</it>', ''))
        self.assertEqual(speech_text(display), 'Sens\nAvevo signifie j’avais.\nUn exemple.')
        self.assertEqual(''.join(segment['text'] for segment in segments), speech_text(display))
        self.assertEqual(next(segment['text'] for segment in segments if segment['language'] == 'it'), 'Avevo')
        self.assertEqual(speech_text('Mot* et **texte**. ***'), 'Mot et texte.')
        self.assertEqual(speech_text('***'), '')

    def test_only_exact_selected_text_in_quotes_or_emphasis_gets_fallback_italian(self):
        display, segments = spoken_response('La sélection **avevo sei anni** signifie j’avais six ans. '
                                            'Le mot avevo reste sans annotation.', 'fr', ('avevo sei anni', 'avevo'))
        self.assertEqual([segment['language'] for segment in segments], ['fr', 'it', 'fr'])
        self.assertEqual(segments[1]['text'], 'avevo sei anni')
        self.assertIn('Le mot avevo reste sans annotation.', segments[-1]['text'])
        for marked in ('«avevo sei anni»', '“avevo sei anni”', '"avevo sei anni"', '`avevo sei anni`'):
            with self.subTest(marked=marked):
                _, pieces = spoken_response('Voici ' + marked + '.', 'fr', ('avevo sei anni',))
                self.assertIn('it', [piece['language'] for piece in pieces])
        _, explicit = spoken_response('Le mot <fr>«culture»</fr> reste français.', 'fr', ('culture',))
        self.assertEqual([piece['language'] for piece in explicit], ['fr'])
        self.assertEqual(''.join(segment['text'] for segment in segments), speech_text(display))

    def test_malformed_tags_cannot_silently_change_the_rest_of_the_response_voice(self):
        for source in ('Avant <it>la suite sans fermeture.', 'Avant </it>une fermeture isolée.'):
            with self.subTest(source=source):
                display, segments = spoken_response(source, 'fr')
                self.assertNotIn('<it>', display)
                self.assertNotIn('</it>', display)
                self.assertEqual([segment['language'] for segment in segments], ['fr'])
                self.assertEqual(''.join(segment['text'] for segment in segments), speech_text(display))
        display, segments = spoken_response('<fr>Voici <it>ciao</it>, en italien.</fr>', 'en')
        self.assertEqual([segment['language'] for segment in segments], ['fr', 'it', 'fr'])
        self.assertEqual(display, 'Voici ciao, en italien.')

    def test_paper_comment_reuses_known_italian_only_inside_quotes_or_emphasis(self):
        source = ('Le verbe <it>Avere</it> est un auxiliaire. La forme *avere* reste utile; dans '
                  '(*avevo messo*), on voit le passé. Avere et avevo messo restent ici sans annotation.')
        display, segments = spoken_response(source, 'fr', italian_reading='Avevo messo il libro sul tavolo.')
        self.assertEqual([segment['text'] for segment in segments if segment['language'] == 'it'],
                         ['Avere', 'avere', 'avevo messo'])
        self.assertEqual(segments[-1]['language'], 'fr')
        self.assertIn('Avere et avevo messo restent ici sans annotation.', segments[-1]['text'])
        self.assertEqual(''.join(segment['text'] for segment in segments), speech_text(display))

    def test_reading_fallback_respects_word_boundaries_and_explicit_other_languages(self):
        source = '<it>Avere</it>, puis <fr>*avere*</fr> ou <en>«avevo messo»</en>.'
        display, segments = spoken_response(source, 'fr', italian_reading='Avevo messo il libro sul tavolo.')
        self.assertEqual([segment['text'].strip(' ,') for segment in segments if segment['language'] == 'it'], ['Avere'])
        self.assertTrue(any('avere' in segment['text'] for segment in segments if segment['language'] == 'fr'))
        self.assertTrue(any('avevo messo' in segment['text'] for segment in segments if segment['language'] == 'en'))
        self.assertEqual(''.join(segment['text'] for segment in segments), speech_text(display))
        _, segments = spoken_response('Les formes *messo* et «avevo» ne sont pas dans la lecture.', 'fr',
                                      italian_reading='Avevamo promesso di tornare.')
        self.assertEqual([segment['language'] for segment in segments], ['fr'])

    def test_punctuation_and_whitespace_never_get_their_own_audio_request(self):
        for source in ('«<it>Ciao</it>».', 'Un <it> </it>mot.', '**<it>Ciao</it>**!'):
            with self.subTest(source=source):
                display, segments = spoken_response(source, 'fr')
                self.assertEqual(len(segments), 1)
                self.assertEqual(segments[0]['text'], speech_text(display))
        display, segments = spoken_response('<it> </it>', 'fr')
        self.assertEqual((display, segments), ('', []))

    def test_saved_segments_require_exact_complete_feedback_and_bounded_supported_languages(self):
        valid = [{'text': 'Bonjour ', 'language': 'fr'}, {'text': 'amico.', 'language': 'it'}]
        self.assertEqual(validate_speech_segments('**Bonjour** amico.', valid), valid)
        bad = [None, {}, [valid[0]], valid + valid, [{'text': 'Bonjour amico.', 'language': 'de'}],
               [{'text': 'Bonjour amico.', 'language': ['fr']}], [{'text': ' ', 'language': 'fr'}],
               [{'text': 'Bonjour amico.', 'language': 'fr', 'extra': 'invalid'}],
               [{'text': 'a', 'language': 'fr'}] * (MAX_SEGMENTS + 1),
               [{'text': 'x' * 12001, 'language': 'fr'}]]
        for segments in bad:
            with self.subTest(segments=str(segments)[:100]), self.assertRaises(ValueError):
                validate_speech_segments('Bonjour amico.', segments)
        self.assertEqual(validate_speech_segments('', []), [])

    def test_excessive_model_boundaries_preserve_all_words_in_a_bounded_fallback(self):
        source = ''.join('<it>ciao </it><en>hello </en>' for _ in range(MAX_SEGMENTS))
        display, segments = spoken_response(source, 'fr')
        self.assertEqual(segments, [{'text': speech_text(display), 'language': 'fr'}])


if __name__ == '__main__':
    unittest.main()
