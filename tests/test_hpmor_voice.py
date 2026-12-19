import unittest

from teacher.story_voice import narration_phrases, narration_text, word_timings


class ItalianNarrationTests(unittest.TestCase):
    def test_phone_offsets_survive_joined_words_and_contextual_glides(self):
        phones = {'tutto': 'tˈutːo', 'quanto': 'kwˈanto'}
        # One take without a space between the words, with a different
        # realization of the Italian glide compared with isolated "quanto".
        samples = [('^', 4), ('t', 2), ('ʊ', 3), ('t', 2), ('ː', 1), ('o', 4),
                   ('ˈ', 2), ('k', 3), ('u', 2), ('a', 5), ('n', 2), ('t', 2), ('o', 4), ('$', 4)]
        words = word_timings('tutto quanto', lambda t: [list(phones[t])], samples, 100,
                             frame_offset=100, token_offset=7)
        self.assertEqual(words, [
            {'index': 7, 'text': 'tutto', 'start': 1.04, 'end': 1.16},
            {'index': 8, 'text': 'quanto', 'start': 1.16, 'end': 1.36},
        ])
        for bad in (samples[1:3] + samples[4:], samples + [('z', 1)]):
            self.assertEqual(word_timings('tutto quanto', lambda t: [list(phones[t])], bad, 100), [])

    def test_operators_consume_real_audio_but_skip_highlighting(self):
        for token, reading in [('+', 'piu'), ('×', 'per'), ('=', 'uguale'),
                               ('&', 'and'), ('$', 'dollari'), ('%', 'percento')]:
            with self.subTest(token=token):
                spoken = {'2': 'due', '3': 'tre', token: reading}
                def phonemize(text):
                    return [list(spoken.get(text.strip(), text.strip()))]
                phones = 'due ' + reading + ' tre'
                words = word_timings(f'2 {token} 3', phonemize, [(p, 1) for p in phones], 1)
                self.assertEqual(words, [
                    {'index': 0, 'text': '2', 'start': 0, 'end': 3},
                    {'index': 2, 'text': '3', 'start': 5 + len(reading), 'end': 8 + len(reading)},
                ])

    def test_speech_spellings_and_number_expansions_keep_the_display_text(self):
        text = 'McGonagall e Granger al binario 9¾'
        spoken = narration_text(text)
        self.assertEqual(spoken, 'Macgonagall e Grèinger al binario 9 e tre quarti')
        words = word_timings(text, lambda t: [list(t)], [(p, 1) for p in spoken], 1)
        self.assertEqual([w['text'] for w in words], text.split())
        self.assertEqual(words[-1]['end'], len(spoken))
        self.assertEqual(narration_text('75° percentile, 75°C, 3,141592.'), '75º percentile, 75°C, 3 virgola 1 4 1 5 9 2.')
        self.assertEqual(narration_text('oggi = oggi, 2 = 2'), 'oggi , oggi, 2 uguale 2')

    def test_quoted_dialogue_uses_the_same_turn_pause_as_dashes(self):
        quote, dash, prose = [narration_phrases('Ecco.\n\n' + line)[0].pause_after
                              for line in ('«Buongiorno!»', '– Buongiorno!', 'Arrivò Sara.')]
        self.assertEqual(quote, dash)
        self.assertLess(quote, prose)
