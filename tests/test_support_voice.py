"""Support-language speech with fixtures and optional real offline voices."""
import io
import tempfile
import unittest
import wave
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from teacher import config
from teacher.support_voice import _pause_cut, french_word, timed_model, write_english, write_french
from teacher.speech import Speech, voice_for


@dataclass
class Delivery:
    length_scale: float = 1.0
    speaker_id: int = None
    noise_scale: float = .667
    noise_w_scale: float = .8


def timed_chunk(*, gap=0., word=.2, boundary=':'):
    marks = [('x', 100), (boundary, 60), (' ', 40), ('a', 150)]
    return SimpleNamespace(
        sample_rate=1000, audio_float_array=[.9] * 100 + [gap] * 100 + [word] * 150,
        phoneme_alignments=[SimpleNamespace(phoneme=p, num_samples=n) for p, n in marks])


def render(voice, text, speed=1.0, speaker=None, *, cori=None):
    stream = io.BytesIO()
    voice.config.sample_rate = 1000
    with wave.open(stream, 'wb') as wav:
        if cori is None:
            write_french(wav, voice, text, Delivery(speed, speaker))
        else:
            write_english(wav, voice, text, Delivery(speed), cori=cori)
    stream.seek(0)
    with wave.open(stream, 'rb') as wav:
        return wav.readframes(wav.getnframes())


class EnglishVoiceTest(unittest.TestCase):
    def test_short_translations_require_a_quiet_pause_and_never_play_the_prompt(self):
        self.assertEqual(_pause_cut(timed_chunk(boundary='.'), '.'), 150)
        self.assertIsNone(_pause_cut(timed_chunk(boundary='.'), ':'))
        for cori, prefix in [(True, '[[ðɪs.]]'), (False, 'Please repeat:')]:
            for text, spoken in [('“Put back”', 'Put back'), ('won’t', 'won’t'), ('Speak!', 'Speak')]:
                with self.subTest(text=text, cori=cori):
                    voice = Mock()
                    doubtful = timed_chunk(boundary='.' if cori else ':', gap=.1)
                    direct = SimpleNamespace(audio_int16_bytes=b'\x11\x22' * 150)
                    voice.synthesize.side_effect = [[doubtful], [doubtful], [direct]]
                    audio = render(voice, text, cori=cori)
                    attempts = voice.synthesize.call_args_list
                    self.assertEqual(attempts[0].args[0], f'{prefix} {spoken}.')
                    self.assertTrue(attempts[0].kwargs['include_alignments'])
                    self.assertEqual(attempts[-1].args[0], spoken + '.')
                    self.assertEqual(audio, bytes(240) + direct.audio_int16_bytes + bytes(240))

    def test_sentences_have_device_padding_a_gap_and_a_variable_pace(self):
        voice = Mock()
        voice.synthesize.return_value = [SimpleNamespace(audio_int16_bytes=part) for part in (b'aa', b'bb')]
        for speed, scale in [(.85, 1.2155), (1., 1.43), (1.45, 2.)]:
            result = render(voice, 'He stopped. She spoke', speed, cori=True)
            self.assertEqual(voice.synthesize.call_args.args[0], 'He stopped. She spoke.')
            self.assertAlmostEqual(voice.synthesize.call_args.kwargs['syn_config'].length_scale, scale)
            self.assertEqual(result, bytes(240) + b'aa' + bytes(320) + b'bb' + bytes(240))

    def test_offline_fallback_and_cache_do_not_depend_on_the_italian_teacher(self):
        with tempfile.TemporaryDirectory() as folder:
            legacy = Path(folder) / 'en.onnx'
            preferred = legacy.with_name('en-cori.onnx')
            legacy.touch()
            with patch.dict(config.VOICES, en=(legacy, None)):
                before = Speech.cached_path('When', 'en')
                preferred.touch()
                self.assertEqual(voice_for('en', 'sofia'), (legacy, None))
                preferred.with_suffix('.onnx.json').touch()
                self.assertEqual(voice_for('en', 'sofia'), (preferred, None))
                after = Speech.cached_path('When', 'en')
                self.assertNotEqual(before, after)
                self.assertEqual(after, Speech.cached_path('When', 'en', teacher='serena'))
                self.assertNotEqual(after, Speech.cached_path('When', 'en', 1.45))
                preferred.unlink()
                self.assertEqual(Speech.cached_path('When', 'en'), before)

    @unittest.skipUnless((config.RUNTIME / 'voices/en-cori.onnx').is_file(), 'Cori is optional')
    def test_installed_voice_finishes_words_and_respects_slow_replay(self):
        speech = Speech()
        with tempfile.TemporaryDirectory() as folder, patch.object(config, 'DATA', Path(folder)):
            try:
                durations = []
                sentence = 'She picked up the book. She put it back on the shelf.'
                for text, scale in [('When', 1), ('Put back', 1), (sentence, 1), (sentence, 1.45)]:
                    with wave.open(str(speech.synthesize(text, 'en', scale)), 'rb') as wav:
                        rate, size = wav.getframerate(), wav.getnframes()
                        durations.append(size / rate)
                        pcm = wav.readframes(size)
                        pad = bytes(2 * round(.12 * rate))
                        self.assertTrue(pcm.startswith(pad) and pcm.endswith(pad))
                        self.assertTrue(any(pcm))
                self.assertTrue(.35 < durations[0] < 1.7)
                self.assertLess(durations[1], durations[2])
                self.assertLess(durations[2], durations[3])
            finally:
                speech.close()


class FrenchVoiceTest(unittest.TestCase):
    def test_isolated_words_preserve_french_spelling(self):
        for text, word in [('« Remis ! »', 'Remis'), ('“l’été”', 'l’été'), ('(lui‑même)', 'lui-même'),
                           ("aujourd'hui.", "aujourd'hui"), ('déjà', 'déjà'), ('œil', 'œil')]:
            self.assertEqual(french_word(text), word)
        for text in ('Il a remis son chapeau.', 'du café', '3', '...', 'a/b', 'mot : exemple'):
            self.assertIsNone(french_word(text))

    def test_only_cut_inside_a_confirmed_pause_before_audible_speech(self):
        self.assertEqual(_pause_cut(timed_chunk()), 150)
        self.assertIsNone(_pause_cut(timed_chunk(gap=.1)))
        self.assertIsNone(_pause_cut(timed_chunk(word=0.)))
        truncated = timed_chunk()
        truncated.audio_float_array.pop()
        self.assertIsNone(_pause_cut(truncated))
        missing = timed_chunk()
        missing.phoneme_alignments[1].phoneme = ','
        self.assertIsNone(_pause_cut(missing))

    def test_uncertain_timing_never_plays_the_lead_in(self):
        for candidate in (timed_chunk(gap=.1), SimpleNamespace(phoneme_alignments=None)):
            voice = Mock()
            direct = SimpleNamespace(audio_int16_bytes=b'\x11\x22' * 150)
            voice.synthesize.side_effect = lambda text, **kw: [candidate if kw.get('include_alignments') else direct]
            audio = render(voice, '« Remis »')
            self.assertEqual(voice.synthesize.call_args.args[0], 'Remis.')
            self.assertEqual(audio, bytes(160) + direct.audio_int16_bytes + bytes(160))

    def test_sentence_breaks_and_speed_are_kept_without_a_lead_in(self):
        voice = Mock()
        voice.synthesize.return_value = [SimpleNamespace(audio_int16_bytes=part) for part in (b'aa', b'bb')]
        audio = render(voice, 'Du cafe\u0301. Merci !', 1.3)
        voice.synthesize.assert_called_once()
        self.assertEqual(voice.synthesize.call_args.args[0], 'Du café. Merci !')
        self.assertAlmostEqual(voice.synthesize.call_args.kwargs['syn_config'].length_scale, 1.43)
        self.assertEqual(audio, bytes(160) + b'aa' + bytes(280) + b'bb' + bytes(160))

    def test_siwis_links_phrase_en_only_at_word_boundaries(self):
        voice = Mock()
        voice.synthesize.return_value = [SimpleNamespace(audio_int16_bytes=b'aa')]
        render(voice, 'Une phrase en italien. Deux phrases en anglais. La phrase entière.')
        self.assertEqual(voice.synthesize.call_args.args[0],
                         'Une phrase-en italien. Deux phrase-en anglais. La phrase entière.')

    def test_upmc_fallback_keeps_its_sentence_settings(self):
        voice = Mock()
        voice.synthesize.return_value = [SimpleNamespace(audio_int16_bytes=b'aa')]
        render(voice, 'Il a remis son chapeau.', 1.3, speaker=0)
        self.assertEqual(voice.synthesize.call_args.kwargs['syn_config'], Delivery(1.3, 0))

    def test_preferred_voice_requires_both_files_and_changes_cache_key(self):
        with tempfile.TemporaryDirectory() as folder:
            legacy = Path(folder) / 'fr.onnx'
            preferred = legacy.with_name('fr-siwis.onnx')
            legacy.touch()
            with patch.dict(config.VOICES, fr=(legacy, 0)):
                before = Speech.cached_path('Remis', 'fr')
                preferred.touch()
                self.assertEqual(voice_for('fr', 'sofia'), (legacy, 0))
                preferred.with_suffix('.onnx.json').touch()
                self.assertEqual(voice_for('fr', 'sofia'), (preferred, None))
                after = Speech.cached_path('Remis', 'fr')
                self.assertNotEqual(before, after)
                self.assertEqual(after, Speech.cached_path('Remis', 'fr', teacher='serena'))
                self.assertNotEqual(after, Speech.cached_path('Remis', 'fr', 1.45))
                self.assertEqual(timed_model(preferred), preferred)
                preferred.unlink()
                self.assertEqual(Speech.cached_path('Remis', 'fr'), before)

    @unittest.skipUnless((config.RUNTIME / 'voices/fr-siwis.onnx').is_file(), 'SIWIS is optional')
    def test_installed_voice_isolates_remis_and_renders_a_sentence(self):
        # Exercise the actual persistent worker in its isolated Python runtime.
        speech = Speech()
        with tempfile.TemporaryDirectory() as folder, patch.object(config, 'DATA', Path(folder)):
            try:
                clips = ['Remis', 'Il a remis son chapeau.']
                durations = []
                for text in clips:
                    path = speech.synthesize(text, 'fr')
                    with wave.open(str(path), 'rb') as wav:
                        rate, size = wav.getframerate(), wav.getnframes()
                        durations.append(size / rate)
                        pcm = wav.readframes(size)
                        self.assertEqual(pcm[:rate // 10], bytes(rate // 10))
                        self.assertEqual(pcm[-(rate // 10):], bytes(rate // 10))
                        self.assertTrue(any(pcm))
                self.assertLess(.35, durations[0])
                self.assertLess(durations[0], 1.4)
                self.assertGreater(durations[1], durations[0])
            finally:
                speech.close()
