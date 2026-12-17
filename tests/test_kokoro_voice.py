import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from scripts import install_story_narrator as installer

from teacher.kokoro_voice import MAX_PHONES, NicolaVoice, _delivery, _sample_counts, _with_durations
from teacher.story_voice import word_timings


def letters(text):
    return [list(text)]


class NicolaTests(unittest.TestCase):
    def test_installer_verifies_all_assets_before_replacing_any(self):
        with tempfile.TemporaryDirectory() as temp:
            local = Path(temp)
            target = local / 'install'
            target.mkdir()
            checksums = {}
            for name in installer.NICOLA_FILES:
                data = name.encode()
                (local / name).write_bytes(data)
                checksums[name] = ('unused', hashlib.sha256(data).hexdigest())
            (target / 'model.onnx').write_bytes(b'old voice')
            (local / 'tokenizer.json').write_bytes(b'corrupted')
            with patch.object(installer, 'NICOLA_FILES', checksums):
                with self.assertRaisesRegex(ValueError, 'Checksum'):
                    installer.install_nicola(target, local)
                self.assertEqual((target / 'model.onnx').read_bytes(), b'old voice')
                self.assertFalse((target / 'im_nicola.bin').exists())
                (local / 'tokenizer.json').write_bytes(b'tokenizer.json')
                installer.install_nicola(target, local)
                with patch.object(installer.urllib.request, 'urlopen', side_effect=AssertionError):
                    installer.install_nicola(target)
                for name in checksums:
                    self.assertEqual((target / name).read_bytes(), name.encode())

    def test_only_the_known_duration_declaration_is_exposed(self):
        tensor = b'\x2e\x0a\x18/encoder/CumSum_output_0'
        model = b'prefix\x6a' + tensor + b'suffix'
        self.assertEqual(_with_durations(model), b'prefix\x62' + tensor + b'suffix')
        for invalid in [b'other model', model * 2]:
            with self.assertRaises(ValueError):
                _with_durations(invalid)

    def test_cumulative_frame_lengths_match_exact_word_positions(self):
        counts = _sample_counts([3, 5, 6, 8, 11], 5, 6600)
        self.assertEqual(counts, [1800, 1200, 600, 1200, 1800])
        words = word_timings('e a', letters, zip('^e a$', counts), 24000)
        self.assertEqual([(w['start'], w['end']) for w in words], [(.075, .125), (.15, .2)])
        for ends in [[3, 3, 11], [3, 2, 11], [1, 2, 10], [3, 11]]:
            with self.assertRaises(ValueError):
                _sample_counts(ends, 3, 6600)

    def test_italian_affricates_have_one_duration_token_each(self):
        voice = object.__new__(NicolaVoice)
        voice.espeak = Mock()
        voice.espeak.phonemize.return_value = [list('ts dz tʃ dʒ!'), list('sì?')]
        voice.vocab = set('ʦʣʧʤ !sì?')
        self.assertEqual(voice.phonemize('testo'), [list('ʦ ʣ ʧ ʤ! sì?')])
        voice.espeak.phonemize.assert_called_once_with('it', 'testo')

    def test_joins_short_sentences_but_separates_speaker_changes(self):
        text = 'Entrò. Era tardi.\n\n– Ancora qui? – chiese Sara.\n\n– Sì!'
        parts = list(_delivery(text, letters))
        self.assertEqual([(p.text, p.start_index) for p, _ in parts], [
            ('Entrò. Era tardi.', 0), ('– Ancora qui?', 3), ('– chiese Sara.', 6), ('– Sì!', 9)])
        self.assertEqual([''.join(phones) for _, phones in parts], [p.text for p, _ in parts])
        self.assertGreater(parts[0][0].pause_after, parts[1][0].pause_after)
        self.assertEqual(parts[-1][0].pause_after, 0)

    def test_oversized_sentence_keeps_every_token_and_prefers_a_clause(self):
        text = 'Pronto?\n' + 'piano ' * 45 + 'ecco, ' + 'passo ' * 54 + 'fine.'
        parts = list(_delivery(text, letters))
        self.assertEqual(len(parts), 3)
        self.assertTrue(parts[1][0].text.endswith('ecco,'))
        self.assertTrue(all(len(phones) <= MAX_PHONES for _, phones in parts))
        original = text.split()
        for phrase, _ in parts:
            i = phrase.start_index
            self.assertEqual(phrase.text.split(), original[i:i + len(phrase.text.split())])
        self.assertEqual(' '.join(p.text for p, _ in parts).split(), original)
        with self.assertRaisesRegex(ValueError, 'single word'):
            list(_delivery('e' * (MAX_PHONES + 1), letters))
