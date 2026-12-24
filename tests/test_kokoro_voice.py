import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from scripts import install_story_narrator as installer

from teacher.italian_dialogue import dialogue_reading, preceding_roles, role_starts, turns, voice_style
from teacher.story import DIGITAL_GUIDE
from teacher.kokoro_voice import MAX_PHONES, NicolaVoice, _delivery, _sample_counts, _takes, _with_durations
from teacher.story_voice import word_timings


def letters(text):
    return [list(text)]


class NicolaTests(unittest.TestCase):
    def test_guida_prosser_and_arthur_alternate_after_narration_and_across_pages(self):
        pages = [{'text': 'Il signor Prosser aspettò.'},
                 {'text': 'Disse: – Avete finito?\n– Perché? – chiese Dent.\n– Ma signor Dent, è tardi.'},
                 {'text': '– Ah sì?\n– Sì!\n– Guardate!\nIndicò Prosser. – Eccolo!'}]
        self.assertEqual(preceding_roles(pages, pages[2], DIGITAL_GUIDE), ('arthur', 'man'))
        self.assertEqual([x['role'] for x in role_starts(pages, pages[2], DIGITAL_GUIDE)],
                         ['arthur', 'man', 'arthur', 'narrator', 'arthur'])
        styles = [voice_style(r, DIGITAL_GUIDE) for r in ('narrator', 'man', 'ford', 'arthur')]
        self.assertEqual(len({blend for blend, _ in styles}), 4)
        self.assertEqual(len({pace for _, pace in styles}), 4)
        self.assertEqual(voice_style('man', 'hpmor-1'), (0., 1.055))

    def test_guida_cast_tags_and_asides_preserve_whitespace_token_positions(self):
        text = ('– Arthur! – disse Ford. – Aspetta!\n\n– Perché? – chiese Arthur.\n\n'
                'Il pianeta azzurro–verde – pensò – era sparito.')
        section = {'text': text}
        takes = list(_takes(text, letters, (), DIGITAL_GUIDE))
        self.assertEqual([role for _, _, role in takes],
                         ['ford', 'narrator', 'ford', 'arthur', 'narrator', 'narrator'])
        self.assertEqual(role_starts([section], section, DIGITAL_GUIDE), [
            {'index': 0, 'role': 'ford'}, {'index': 2, 'role': 'narrator'},
            {'index': 5, 'role': 'ford'}, {'index': 7, 'role': 'arthur'},
            {'index': 9, 'role': 'narrator'}])
        cursor = 0
        for phrase, _, _ in takes:
            self.assertEqual(phrase.start_index, cursor)
            cursor += len(phrase.text.split())
        self.assertEqual(' '.join(p.text for p, _, _ in takes).split(), text.split())
        self.assertEqual({role for _, _, role in _takes(text, letters, (), 'hpmor-1')}, {'narrator'})

    def test_guida_cast_keeps_speakers_across_page_breaks_and_separates_machines(self):
        chapters = [{'text': '– Arrivi? – chiese Trillian.\n– Subito – disse Zaphod.'},
                    {'text': '– Aspetto.\n– Ecco!\n– Tardi – disse Marvin.\n– Pronti? – disse il computer.'}]
        previous = preceding_roles(chapters, chapters[1], DIGITAL_GUIDE)
        self.assertEqual(previous, ('trillian', 'zaphod'))
        self.assertEqual([x['role'] for x in role_starts(chapters, chapters[1], DIGITAL_GUIDE)],
                         ['trillian', 'zaphod', 'marvin', 'narrator', 'computer', 'narrator'])
        self.assertEqual(dialogue_reading('Arthur e Zaphod Beeblebrox.', DIGITAL_GUIDE), 'Àrtur e Zèifod Bìbelbrocs.')
        self.assertEqual(dialogue_reading('Arthur e Zaphod Beeblebrox.', 'hpmor-1'), 'Arthur e Zaphod Beeblebrox.')

    def test_dialogue_speakers_and_word_indexes_keep_the_original_text(self):
        text = ('«Harry, sei qui?» chiese Petunia. «Vieni!»\n\n'
                '«Mamma», disse Harry, «aspetta un attimo».\n\n'
                'Michael si alzò. «Vengo io.»')
        takes = list(_takes(text, letters, ()))
        self.assertEqual([role for _, _, role in takes],
                         ['woman', 'narrator', 'woman', 'harry', 'narrator', 'harry', 'narrator', 'man'])
        original = text.split()
        cursor = 0
        for phrase, _, _ in takes:
            self.assertEqual(phrase.start_index, cursor)
            self.assertEqual(phrase.text.split(), original[cursor:cursor + len(phrase.text.split())])
            cursor += len(phrase.text.split())
        self.assertEqual(cursor, len(original))
        self.assertEqual({role for _, _, role in _takes(text, letters, None)}, {'narrator'})

    def test_untagged_answer_uses_previous_page_and_quoted_terms_stay_in_prose(self):
        sections = [{'text': '«Pronta?» chiese Harry.\n«Certo», rispose sua madre.'},
                    {'text': '«Andiamo?»\n«Subito!»'}]
        previous = preceding_roles(sections, sections[1])
        self.assertEqual(previous, ('harry', 'woman'))
        self.assertEqual([role for _, _, role, _ in turns(sections[1]['text'], previous)], ['harry', 'woman'])
        self.assertEqual(preceding_roles(sections, sections[0]), ())
        self.assertEqual([r for _, _, r, _ in turns('Una parola come «magia» ha molti significati.')], ['narrator'])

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
