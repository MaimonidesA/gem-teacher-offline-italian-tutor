import io
import unittest
import wave
from dataclasses import dataclass
from types import SimpleNamespace

from teacher.story_voice import narration_phrases, write_narration


@dataclass
class Delivery:
    length_scale: float = 1.0


class FixtureVoice:
    """One sound per test word at 1 kHz, with known leading and trailing silence."""
    def __init__(self, lead=15, tail=30, mismatch=False):
        self.lead, self.tail, self.mismatch = lead, tail, mismatch
        self.calls = []

    @staticmethod
    def phonemize(token):
        return [[token[0].lower()]]

    def synthesize(self, text, syn_config, include_alignments):
        self.calls.append((text, syn_config.length_scale, include_alignments))
        phone = 'x' if self.mismatch and len(self.calls) == 1 else self.phonemize(text)[0][0]
        sound = [0.] * self.lead + [.1] * 100 + [0.] * self.tail
        samples = [('^', self.lead), (phone, 100), ('$', self.tail)]
        yield SimpleNamespace(
            sample_rate=1000, sample_width=2, sample_channels=1,
            audio_float_array=sound,
            audio_int16_bytes=b'\0\0' * self.lead + b'\1\1' * 100 + b'\0\0' * self.tail,
            phoneme_alignments=[SimpleNamespace(phoneme=p, num_samples=n) for p, n in samples])


class StoryPacingTest(unittest.TestCase):
    def test_dialogue_attribution_and_hesitation_keep_original_tokens(self):
        text = '– Arrivi? – chiese Sara.\n\n– Sì! Forse… domani.\n\nLa porta si chiuse.'
        parts = narration_phrases(text)
        self.assertEqual([p.text for p in parts],
                         ['– Arrivi?', '– chiese Sara.', '– Sì!', 'Forse…', 'domani.', 'La porta si chiuse.'])
        self.assertEqual([p.start_index for p in parts], [0, 2, 5, 7, 8, 9])
        self.assertLess(parts[0].pause_after, parts[1].pause_after)
        self.assertLess(parts[1].pause_after, parts[4].pause_after)
        self.assertGreater(parts[3].pause_after, parts[2].pause_after)
        self.assertGreater(parts[0].length_scale, parts[1].length_scale)
        self.assertGreater(parts[3].length_scale, parts[2].length_scale)
        self.assertEqual(parts[-1].pause_after, 0)

    def test_initials_abbreviations_and_numbers_stay_in_their_sentence(self):
        text = 'Il sig. A. Rossi aveva 3,5 euro. «Davvero?» Chiese il dott. Bianchi.'
        self.assertEqual([p.text for p in narration_phrases(text)],
                         ['Il sig. A. Rossi aveva 3,5 euro.', '«Davvero?»', 'Chiese il dott. Bianchi.'])

    def render(self, voice):
        with wave.open(io.BytesIO(), 'wb') as wav:
            words = write_narration(wav, voice, 'Uno?\n\nDue!', Delivery(1.1))
            return words, wav.getnframes()

    def test_added_rest_excludes_model_silence_and_updates_word_offsets(self):
        voice = FixtureVoice()
        words, duration = self.render(voice)
        parts = narration_phrases('Uno?\n\nDue!')
        self.assertEqual(voice.calls, [(p.text, 1.1 * p.length_scale, True) for p in parts])
        self.assertEqual([(w['index'], w['text']) for w in words], [(0, 'Uno?'), (1, 'Due!')])
        pause = round(parts[0].pause_after * 1000)
        self.assertEqual(duration, 15 + 100 + pause + 100 + 30)
        self.assertAlmostEqual(words[0]['start'], .015)
        self.assertAlmostEqual(words[1]['start'] - words[0]['end'], pause / 1000)
        self.assertAlmostEqual(words[1]['end'], (duration - 30) / 1000)

    def test_long_natural_pause_is_neither_cut_nor_doubled(self):
        words, duration = self.render(FixtureVoice(lead=200, tail=400))
        self.assertEqual(duration, 1400)
        self.assertAlmostEqual(words[1]['start'] - words[0]['end'], .6)

    def test_unmatched_phrase_does_not_shift_the_next_one(self):
        words, duration = self.render(FixtureVoice(mismatch=True))
        self.assertEqual([(w['index'], w['text']) for w in words], [(1, 'Due!')])
        self.assertAlmostEqual(words[0]['end'], (duration - 30) / 1000)
