import hashlib
import json
import math
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import wave
from scripts.refine_story_timings import measure
from teacher import config
from teacher.speech import Speech
from teacher.store import Store
from teacher.story import DIGITAL_GUIDE, StoryLibrary
from teacher.story_audio import (StoryAudio, align, alignment_path, duration_of, match_words,
                                 recording_timings, save_alignment, validate_timings)
from teacher.story_voice import narration_text, word_timings


class WordTimingTests(unittest.TestCase):
    def test_refinement_leaves_spoken_heading_and_long_pause_unmarked(self):
        vocab = dict(enumerate('abcdefghijklmnopqrstuvwxyz', start=7))
        def peaks(word):
            return [frame for char in word for frame in (ord(char) - ord('a') + 7, 0)]

        frames = peaks('inizio') + [0] * 100 + peaks('luna') + [0] * 65 + peaks('piena')
        result = measure('– Luna piena.', frames, vocab, 4)
        first, last = result['words']
        self.assertEqual([first['index'], last['index']], [1, 2])
        self.assertGreater(first['start'], 2)
        self.assertGreater(last['start'] - first['end'], 1)
        self.assertIsNone(measure('Tre soli lontani.', frames, vocab, 4))

    def test_only_valid_refinements_replace_automatic_timestamps(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(config, 'DATA', Path(folder)):
            path = Path(folder) / 'clip.wav'
            write_wav(path)
            automatic = {'timing_source': 'whisper', 'words': []}
            manual = {'timing_source': 'manual', 'words': []}
            refined = {'timing': 'aligned', 'timing_source': 'italian-ctc', 'words': [
                {'index': 0, 'text': 'Sole', 'start': .1, 'end': .4},
                {'index': 1, 'text': 'alto.', 'start': .6, 'end': .9}]}
            text = 'Sole alto.'
            save_alignment(path, text, refined)
            self.assertEqual(recording_timings(path, text, automatic)['words'], refined['words'])
            self.assertIs(recording_timings(path, text, manual), manual)
            self.assertIs(recording_timings(path, 'Altra frase.', automatic), automatic)
            for invalid in [refined['words'][:1], [dict(refined['words'][0], end=.8), refined['words'][1]]]:
                save_alignment(path, text, {**refined, 'words': invalid})
                self.assertIs(recording_timings(path, text, automatic), automatic)
            save_alignment(path, text, refined)
            write_wav(path, 24000)
            self.assertIs(recording_timings(path, text, automatic), automatic)

    def test_piper_word_boundaries_skip_pauses_and_group_number_expansions(self):
        phones = {'Dai,': 'dˈaːi', '1,2': 'uno virɡola due', 'sì.': 'si'}
        def phonemize(token):
            return [list(phones[token])]

        # The model assigns different sample lengths to articulation and pauses.
        samples = [('^', 12), ('d', 7), ('a', 9), ('j', 4), (',', 30), (' ', 3)]
        samples.extend((ch, 2) for ch in 'uno virɡola due')
        samples.extend([(' ', 4), ('s', 5), ('i', 11), ('.', 13), ('$', 6)])
        words = word_timings('– Dai… 1,2 / sì.', phonemize, samples, 100)
        self.assertEqual(words, [
            {'index': 1, 'text': 'Dai…', 'start': .12, 'end': .32},
            {'index': 2, 'text': '1,2', 'start': .65, 'end': .95},
            {'index': 4, 'text': 'sì.', 'start': .99, 'end': 1.15},
        ])
        self.assertEqual(narration_text('Sì… ma / dove? Ecco = qui'), 'Sì, ma , dove? Ecco , qui')

    def test_piper_rejects_mismatched_phonemes_even_when_word_count_matches(self):
        samples = [(ch, 2) for ch in '^uno tre$']
        self.assertEqual(word_timings('uno due', lambda word: [list(word)], samples, 100), [])

    def test_highlight_only_matching_recognized_words(self):
        text = 'Una stella brilla nella notte.'
        recognized = [
            {'text': value, 'offsets': {'from': i * 300, 'to': (i + 1) * 300}}
            for i, value in enumerate(['Una', 'stella', 'villa', 'nella', 'notte.'])
        ]
        words, coverage = match_words(text, recognized, 1.5)
        self.assertEqual([w['index'] for w in words], [0, 1, 3, 4])
        self.assertEqual(coverage, .8)
        self.assertEqual(words[2]['start'], .9)

    def test_different_edition_has_no_invented_highlights(self):
        words, coverage = match_words('Un fiore cresce qui.', [
            {'text': 'Una', 'offsets': {'from': 0, 'to': 400}},
            {'text': 'rosa', 'offsets': {'from': 400, 'to': 800}},
            {'text': 'lontana', 'offsets': {'from': 800, 'to': 1200}}], 1.2)
        self.assertEqual(words, [])
        self.assertLess(coverage, .7)

    def test_timing_validation_rejects_mismatch_overlap_and_nonfinite(self):
        good = [{'text': 'Ciao', 'index': 0, 'start': 0, 'end': .4},
                {'text': 'amico.', 'index': 1, 'start': .4, 'end': .9}]
        self.assertEqual(validate_timings('Ciao amico.', good, 1), good)
        for field, value in [('start', -.1), ('end', 2), ('start', math.nan),
                             ('end', math.inf), ('index', True), ('text', 'altro')]:
            bad = [dict(good[0]), dict(good[1])]
            bad[0][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                validate_timings('Ciao amico.', bad, 1)
        good[1]['start'] = .3
        with self.assertRaises(ValueError):
            validate_timings('Ciao amico.', good, 1)

    def test_punctuation_and_accents_do_not_shift_word_indexes(self):
        words, _ = match_words('È qui, sì!', [
            {'text': 'E', 'offsets': {'from': 0, 'to': 200}},
            {'text': 'qui', 'offsets': {'from': 200, 'to': 400}},
            {'text': 'si', 'offsets': {'from': 400, 'to': 600}}], .6)
        self.assertEqual([w['text'] for w in words], ['È', 'qui,', 'sì!'])

    def test_dialogue_punctuation_does_not_reduce_spoken_word_coverage(self):
        text = '— Ciao — disse lei. — Buongiorno — rispose lui.'
        recognized = [
            {'text': value, 'offsets': {'from': i * 300, 'to': (i + 1) * 300}}
            for i, value in enumerate(['Ciao', 'disse', 'lei', 'Buongiorno', 'rispose', 'lui'])
        ]
        words, coverage = match_words(text, recognized, 1.8)
        self.assertEqual(coverage, 1)
        self.assertEqual([w['index'] for w in words], [1, 3, 4, 6, 8, 9])
        self.assertEqual([w['text'] for w in words], ['Ciao', 'disse', 'lei.', 'Buongiorno', 'rispose', 'lui.'])
        self.assertEqual(words[-1]['end'], 1.8)

    def test_punctuation_only_has_no_spoken_coverage_or_highlights(self):
        words, coverage = match_words('— … « »', [
            {'text': 'ciao', 'offsets': {'from': 0, 'to': 400}}], .4)
        self.assertEqual((words, coverage), ([], 0))
        self.assertEqual(match_words('', [], 0), ([], 0))


def write_wav(path, frames=16000):
    with wave.open(str(path), 'wb') as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16000)
        audio.writeframes(b'\0\0' * frames)


class DurableNarrationTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        root = Path(self.folder.name)
        self.data = patch.object(config, 'DATA', root)
        self.data.start()
        self.addCleanup(self.data.stop)
        self.voices = {}
        for teacher in ('sofia', 'serena'):
            path = root / (teacher + '.onnx')
            path.write_bytes(b'local test voice')
            self.voices[teacher] = {'voice': path}
        self.models = patch.object(config, 'TEACHERS', self.voices)
        self.models.start()
        self.addCleanup(self.models.stop)
        self.store = Store()
        self.speech = Speech()
        self.synthesis = patch.object(self.speech, '_synthesize_file', side_effect=lambda *args: write_wav(args[-1]))
        self.synthesize = self.synthesis.start()
        self.addCleanup(self.synthesis.stop)
        self.durable = root / 'story/audio'
        self.library = Mock()
        self.library.catalog.return_value = {'books': [{'id': 'little-prince', 'chapters': [{'number': 1, 'ready': True}]}]}
        self.chapter = {'book_id': 'little-prince', 'number': 1, 'sections': [
            {'id': 'c1-s1', 'text': 'Ciao amico.'}, {'id': 'c1-s2', 'text': 'Buona sera.'}]}
        self.library.chapter.return_value = self.chapter
        self.story = StoryAudio(self.store, self.library, self.speech)

    def test_cache_path_is_read_only_and_identifies_voice_text_and_speed(self):
        path = self.speech.cached_path('Ciao', 'it', cache_dir=self.durable)
        self.assertFalse(self.durable.exists())
        self.assertEqual(path, self.speech.cached_path('Ciao', 'it', 1, cache_dir=self.durable))
        for text, rate, teacher in [('Altro', 1, 'sofia'), ('Ciao', 1.2, 'sofia'), ('Ciao', 1, 'serena')]:
            self.assertNotEqual(path, self.speech.cached_path(text, 'it', rate, teacher, cache_dir=self.durable))
        self.voices['sofia']['voice'].write_bytes(b'updated local voice')
        self.assertNotEqual(path, self.speech.cached_path('Ciao', 'it', cache_dir=self.durable))
        self.synthesize.assert_not_called()

    def test_matching_regular_cache_is_promoted_and_reused_without_synthesis(self):
        regular = self.speech.synthesize('Ciao', 'it')
        original = regular.read_bytes()
        self.synthesize.reset_mock()
        pinned = self.speech.synthesize('Ciao', 'it', cache_dir=self.durable)
        regular.unlink()
        self.assertEqual(pinned.read_bytes(), original)
        self.assertEqual(pinned, self.speech.synthesize('Ciao', 'it', cache_dir=self.durable))
        self.synthesize.assert_not_called()
        self.assertFalse(list(self.durable.glob('.speech-*')))

    def test_regular_cache_eviction_keeps_prepared_book_audio(self):
        pinned = self.speech.synthesize('Libro', 'it', cache_dir=self.durable)
        old = config.DATA / 'speech/old.wav'
        with old.open('wb') as handle:
            handle.truncate(151 * 1024 * 1024)
        os.utime(old, (1, 1))
        self.speech.synthesize('Conversazione', 'it')
        self.assertFalse(old.exists())
        self.assertTrue(pinned.is_file())
        self.assertEqual(self.speech.synthesize('Libro', 'it', cache_dir=self.durable), pinned)

    def test_concurrent_synthesis_keeps_first_published_recording(self):
        for directory in (None, self.durable):
            with self.subTest(directory=directory):
                text = 'Insieme ' + str(directory is None)
                expected = self.speech.cached_path(text, 'it', cache_dir=directory)
                def concurrent_writer(*args):
                    write_wav(expected, frames=32000)  # Another worker publishes first.
                    write_wav(args[-1])
                self.synthesize.side_effect = concurrent_writer
                actual = self.speech.synthesize(text, 'it', cache_dir=directory)
                self.assertEqual(actual, expected)
                self.assertEqual(duration_of(actual), 2)
                self.assertFalse(list(actual.parent.glob('.speech-*')))

    def test_concurrent_cache_promotion_keeps_first_published_recording(self):
        regular = self.speech.synthesize('Conservare', 'it')
        expected = self.speech.cached_path('Conservare', 'it', cache_dir=self.durable)
        self.synthesize.reset_mock()
        def concurrent_writer(source, temporary):
            temporary.write_bytes(source.read_bytes())
            write_wav(expected, frames=32000)
        with patch('teacher.speech.shutil.copyfile', side_effect=concurrent_writer):
            self.assertEqual(self.speech.synthesize('Conservare', 'it', cache_dir=self.durable), expected)
        self.assertEqual(duration_of(regular), 1)
        self.assertEqual(duration_of(expected), 2)
        self.assertFalse(list(self.durable.glob('.speech-*')))
        self.synthesize.assert_not_called()

    def test_failed_synthesis_does_not_publish_partial_recording(self):
        expected = self.speech.cached_path('Interrotto', 'it', cache_dir=self.durable)
        def interrupted(*args):
            args[-1].write_bytes(b'partial recording')
            self.assertFalse(expected.exists())
            raise ValueError('Interrupted')
        self.synthesize.side_effect = interrupted
        with self.assertRaisesRegex(ValueError, 'Interrupted'):
            self.speech.synthesize('Interrotto', 'it', cache_dir=self.durable)
        self.assertFalse(expected.exists())
        self.assertFalse(list(self.durable.iterdir()))

    def test_slow_listening_uses_same_durable_audio_and_word_times(self):
        measured = {'words': [{'text': 'Ciao', 'index': 0, 'start': 0, 'end': .4}],
                    'timing': 'aligned', 'duration': 1, 'coverage': 1}
        with patch('teacher.story_audio.align', return_value=measured):
            normal = self.story.speech_for({'chapter': 1, 'section_id': 'c1-s1'})
            slow = self.story.speech_for({'chapter': 1, 'section_id': 'c1-s1', 'slow': True})
        self.assertEqual(normal['url'], slow['url'])
        self.assertTrue(normal['url'].startswith('/story-audio/'))
        self.assertEqual(normal['words'], slow['words'])
        self.assertEqual(normal['playback_rate'], 1)
        self.assertAlmostEqual(slow['playback_rate'], 1 / 1.45)
        self.assertEqual(normal['narration'], 'sofia')
        self.assertEqual(self.synthesize.call_count, 1)

    def test_cached_timings_work_without_whisper_and_invalid_cache_degrades(self):
        path = self.speech.synthesize('Ciao amico.', 'it', cache_dir=self.durable)
        cache = alignment_path(path, 'Ciao amico.')
        cache.parent.mkdir(parents=True)
        timings = {'words': [{'text': 'Ciao', 'index': 0, 'start': 0, 'end': .5}],
                   'timing': 'aligned', 'duration': 1, 'coverage': .8}
        cache.write_text(json.dumps(timings))
        with patch.object(config, 'RUNTIME', config.DATA / 'no-runtime'):
            self.assertEqual(align(path, 'Ciao amico.'), timings)
            cache.write_text('broken')
            self.assertEqual(align(path, 'Ciao amico.')['timing'], 'unavailable')

    def test_readiness_counts_exact_edition_and_voice_without_generating(self):
        before = self.story.readiness()
        self.assertEqual((before['sections'], before['audio_ready'], before['timings_ready']), (2, 0, 0))
        self.assertEqual(before['timings_checked'], 0)
        self.assertFalse(before['ready'])
        self.synthesize.assert_not_called()
        for section in self.chapter['sections']:
            path = self.speech.synthesize(section['text'], 'it', cache_dir=self.durable)
        cache = alignment_path(path, 'Buona sera.')
        cache.parent.mkdir(parents=True)
        cache.write_text(json.dumps({'words': [{'text': 'Buona', 'index': 0, 'start': 0, 'end': .4}],
                                     'timing': 'aligned', 'duration': 1, 'coverage': .8}))
        self.synthesize.reset_mock()
        ready = self.story.readiness()
        self.assertTrue(ready['ready'])
        self.assertEqual((ready['audio_ready'], ready['timings_ready']), (2, 1))
        self.assertEqual(ready['timings_checked'], 1)  # The first section has no timing attempt yet.
        self.assertEqual(ready['bytes'], 2 * path.stat().st_size)
        first_path = self.speech.cached_path('Ciao amico.', 'it', cache_dir=self.durable)
        first_cache = alignment_path(first_path, 'Ciao amico.')
        first_cache.write_text(json.dumps({'words': [], 'timing': 'unavailable', 'duration': 1, 'coverage': .5}))
        checked = self.story.readiness()
        self.assertEqual((checked['timings_checked'], checked['timings_ready']), (2, 1))
        first_cache.write_text('{broken')
        self.assertEqual(self.story.readiness()['timings_checked'], 1)
        self.store.update_settings({'teacher': 'serena'})
        self.assertEqual(self.story.readiness()['audio_ready'], 0)
        self.store.update_settings({'teacher': 'sofia', 'speech_rate': 1.2})
        self.assertEqual(self.story.readiness()['audio_ready'], 0)
        self.store.update_settings({'speech_rate': 1})
        self.chapter['sections'][0]['text'] = 'Una nuova edizione.'
        self.assertEqual(self.story.recording_sections(self.chapter), [])
        self.assertEqual(self.story.readiness()['audio_ready'], 1)
        self.synthesize.assert_not_called()

    def test_matching_imported_recording_is_ready_for_either_teacher(self):
        self.durable.mkdir(parents=True)
        path = self.durable / ('a' * 64 + '.wav')
        write_wav(path)
        with self.store.connect() as db:
            db.execute('INSERT INTO story_audio VALUES (?,?,?,?,?,?)', ('little-prince', 1, 'c1-s1',
                hashlib.sha256(b'Ciao amico.').hexdigest(), 'a' * 64,
                json.dumps({'timing': 'aligned', 'words': [{'text': 'Ciao', 'index': 0, 'start': 0, 'end': .4}]})))
        self.assertEqual(self.story.recording_sections(self.chapter), ['c1-s1'])
        self.assertEqual(self.story.readiness()['audio_ready'], 1)
        self.store.update_settings({'teacher': 'serena'})
        self.assertEqual(self.story.readiness()['timings_ready'], 1)
        self.chapter['sections'][0]['text'] = 'Testo cambiato.'
        self.assertEqual(self.story.recording_sections(self.chapter), [])
        self.assertEqual(self.story.readiness()['audio_ready'], 0)
        self.synthesize.assert_not_called()

    def test_digital_guide_shares_native_timing_across_teachers_and_speeds(self):
        self.chapter.update(book_id=DIGITAL_GUIDE, sections=self.chapter['sections'][:1])
        self.library.catalog.return_value['books'][0]['id'] = DIGITAL_GUIDE
        words = [{'text': 'Ciao', 'index': 0, 'start': .1, 'end': .2},
                 {'text': 'amico.', 'index': 1, 'start': .3, 'end': .9}]
        request = {'book_id': DIGITAL_GUIDE, 'chapter': 1, 'section_id': 'c1-s1'}
        def render(text, model, speaker, rate, temporary):
            write_wav(temporary)
            return words
        self.synthesize.side_effect = render
        with patch.object(config, 'RUNTIME', config.DATA / 'runtime'):
            model = config.RUNTIME / 'voices/it-giorgio.onnx'
            model.parent.mkdir(parents=True)
            model.write_bytes(b'Italian narrator')
            self.assertEqual(self.story.readiness(DIGITAL_GUIDE)['narrator'], 'sofia')
            model.with_suffix('.onnx.json').write_text('{}')
            result = self.story.speech_for(request)
            self.assertEqual((result['narration'], result['timing_source']), ('giorgio', 'piper-phonemes'))
            self.assertEqual(result['words'], words)
            self.assertEqual(self.store.settings()['teacher'], 'sofia')
            self.store.update_settings({'teacher': 'serena', 'speech_rate': 1.2})
            replay = self.story.speech_for({**request, 'slow': True})
            self.assertEqual((replay['url'], replay['words']), (result['url'], words))
            self.assertAlmostEqual(replay['playback_rate'], 1 / (1.2 * 1.35))
            self.assertTrue(self.story.readiness(DIGITAL_GUIDE)['ready'])
            self.assertEqual(self.synthesize.call_count, 1)
            override = self.story.speech_for({**request, 'voice': 'teacher'})
            self.assertEqual(override['narration'], 'serena')
            self.assertNotEqual(override['url'], result['url'])

    def test_dialogue_voice_for_digital_books_keeps_distinct_audio_and_preserves_nicola(self):
        self.chapter.update(book_id='hpmor-1', sections=self.chapter['sections'][:1])
        self.library.catalog.return_value['books'][0]['id'] = 'hpmor-1'
        request = {'book_id': 'hpmor-1', 'chapter': 1, 'section_id': 'c1-s1'}
        def render(text, model, speaker, rate, temporary):
            write_wav(temporary)
            return [{'text': 'Ciao', 'index': 0, 'start': .1, 'end': .4},
                    {'text': 'amico.', 'index': 1, 'start': .5, 'end': .9}]
        self.synthesize.side_effect = render
        with patch.object(config, 'RUNTIME', config.DATA / 'runtime'):
            folder = config.RUNTIME / 'voices/nicola'
            folder.mkdir(parents=True)
            for name in ('model.onnx', 'im_nicola.bin', 'tokenizer.json'):
                (folder / name).write_bytes(b'test')
            self.assertEqual(self.story.readiness('hpmor-1')['voices'], ['nicola'])
            regular = self.story.speech_for(request)
            (folder / 'if_sara.bin').write_bytes(b'sara')
            self.assertEqual(self.story.readiness('hpmor-1')['voices'], ['nicola', 'cast'])
            cast = self.story.speech_for({**request, 'voice': 'cast'})
            self.assertEqual((cast['narration'], cast['timing_source']), ('cast', 'kokoro-phonemes'))
            self.assertNotEqual(cast['url'], regular['url'])
            self.assertEqual(self.story.speech_for(request), regular)
            self.assertTrue(self.story.readiness('hpmor-1', 'cast')['ready'])
            self.assertNotEqual(self.speech.cached_path('Ciao', 'it', teacher='cast', previous_roles=('woman',)),
                                self.speech.cached_path('Ciao', 'it', teacher='cast', previous_roles=('man',)))
            self.chapter['book_id'] = DIGITAL_GUIDE
            self.library.catalog.return_value['books'][0]['id'] = DIGITAL_GUIDE
            guide = self.story.speech_for({**request, 'book_id': DIGITAL_GUIDE, 'voice': 'cast'})
            self.assertEqual((guide['narration'], guide['timing_source']), ('cast', 'kokoro-phonemes'))
            self.assertNotEqual(guide['url'], cast['url'])
            self.assertEqual(self.synthesize.call_args.args[2]['book_id'], DIGITAL_GUIDE)
            self.assertTrue(self.story.readiness(DIGITAL_GUIDE, 'cast')['ready'])
            # Guida should use the cast even if a single-voice take is already cached.
            guide_request = {**request, 'book_id': DIGITAL_GUIDE}
            self.assertEqual(self.story.readiness(DIGITAL_GUIDE)['narrator'], 'cast')
            self.assertEqual(self.story.speech_for(guide_request), guide)
            self.assertEqual(self.story.speech_for({**guide_request, 'voice': 'nicola'}), regular)
            self.assertEqual(self.synthesize.call_count, 3)
            self.chapter['book_id'] = 'little-prince'
            with self.assertRaises(ValueError):
                self.story.speech_for({**request, 'book_id': 'little-prince', 'voice': 'cast'})

    def test_digital_guide_offers_nicola_and_giorgio_with_independent_caches(self):
        self.chapter.update(book_id=DIGITAL_GUIDE, sections=self.chapter['sections'][:1])
        self.library.catalog.return_value['books'][0]['id'] = DIGITAL_GUIDE
        words = [{'text': 'Ciao', 'index': 0, 'start': .1, 'end': .4},
                 {'text': 'amico.', 'index': 1, 'start': .5, 'end': .9}]
        request = {'book_id': DIGITAL_GUIDE, 'chapter': 1, 'section_id': 'c1-s1'}

        def render(text, model, speaker, rate, temporary):
            write_wav(temporary)
            return words

        self.synthesize.side_effect = render
        with patch.object(config, 'RUNTIME', config.DATA / 'runtime'):
            folder = config.RUNTIME / 'voices'
            (folder / 'nicola').mkdir(parents=True)
            for name in ('nicola/model.onnx', 'nicola/im_nicola.bin', 'it-giorgio.onnx', 'it-giorgio.onnx.json'):
                (folder / name).write_bytes(b'test')
            self.assertEqual(self.story.readiness(DIGITAL_GUIDE)['voices'], ['giorgio'])
            with self.assertRaises(ValueError):
                self.story.speech_for({**request, 'voice': 'nicola'})
            (folder / 'nicola/tokenizer.json').write_text('{}')
            first = self.story.speech_for(request)
            self.assertEqual((first['narration'], first['timing_source']), ('nicola', 'kokoro-phonemes'))
            self.assertEqual(first['words'], words)
            status = self.story.readiness(DIGITAL_GUIDE)
            self.assertEqual(status['voices'], ['nicola', 'giorgio'])
            self.assertTrue(status['ready'])
            self.assertFalse(self.story.readiness(DIGITAL_GUIDE, 'giorgio')['ready'])
            other = self.story.speech_for({**request, 'voice': 'giorgio'})
            self.assertNotEqual(first['url'], other['url'])
            self.assertEqual(other['timing_source'], 'piper-phonemes')
            self.assertTrue(self.story.readiness(DIGITAL_GUIDE, 'giorgio')['ready'])
            self.assertEqual(self.story.speech_for(request)['url'], first['url'])
            self.assertEqual(self.synthesize.call_count, 2)
            self.chapter['book_id'] = 'little-prince'
            with self.assertRaises(ValueError):
                self.story.speech_for({**request, 'book_id': 'little-prince', 'voice': 'nicola'})

    def test_per_book_readiness_does_not_count_an_empty_book_as_ready(self):
        self.library.catalog.return_value['books'].append({'id': 'hitchhikers-guide', 'chapters': []})
        for section in self.chapter['sections']:
            self.speech.synthesize(section['text'], 'it', cache_dir=self.durable)
        self.synthesize.reset_mock()
        self.assertTrue(self.story.readiness('little-prince')['ready'])
        empty = self.story.readiness('hitchhikers-guide')
        self.assertEqual(empty['book_id'], 'hitchhikers-guide')
        self.assertEqual((empty['sections'], empty['audio_ready'], empty['bytes']), (0, 0, 0))
        self.assertFalse(empty['ready'])
        self.assertTrue(self.story.readiness()['ready'])  # All currently available material.
        with self.assertRaises(ValueError):
            self.story.readiness('unknown')
        self.synthesize.assert_not_called()

    def test_paper_lessons_never_become_narrator_audio_or_word_timings(self):
        self.chapter.update(book_id='hitchhikers-guide', mode='paper')
        self.chapter['sections'] = [{'id': 'c1-paper', 'text': '', 'questions': []}]
        self.library.catalog.return_value = {'books': [{'id': 'hitchhikers-guide',
            'chapters': [{'number': 1, 'ready': True, 'mode': 'paper'}]}]}
        with patch.object(self.speech, 'cached_path', side_effect=AssertionError('No paper narration lookup')):
            status = self.story.readiness('hitchhikers-guide')
        self.assertEqual(status['paper_chapters'], 1)
        self.assertEqual((status['sections'], status['audio_ready'], status['timings_ready']), (0, 0, 0))
        self.assertFalse(status['ready'])
        request = {'book_id': 'hitchhikers-guide', 'chapter': 1, 'section_id': 'c1-paper'}
        with self.assertRaisesRegex(ValueError, 'paper book'):
            self.story.speech_for(request)
        with self.assertRaisesRegex(ValueError, 'paper book'):
            self.story.import_audio(request)
        self.synthesize.assert_not_called()
        self.assertFalse(self.durable.exists())

    def test_recordings_are_scoped_to_book_and_profile_even_when_words_and_ids_match(self):
        library = StoryLibrary(self.store)
        for book in ('little-prince', 'hitchhikers-guide'):
            library.import_book({'book_id': book, 'replace': True,
                                 'chapters': [{'number': 1, 'text': 'Ciao amico.'}]})
        story = StoryAudio(self.store, library, self.speech)
        self.durable.mkdir(parents=True)
        path = self.durable / ('a' * 64 + '.wav')
        write_wav(path)
        timings = {'words': [{'text': 'Ciao', 'index': 0, 'start': 0, 'end': .4}],
                   'timing': 'aligned', 'duration': 1}
        with self.store.connect() as db:
            db.execute('INSERT INTO story_audio VALUES (?,?,?,?,?,?)', ('little-prince', 1, 'c1-s1',
                hashlib.sha256(b'Ciao amico.').hexdigest(), 'a' * 64, json.dumps(timings)))
        self.assertEqual(story.readiness('little-prince')['audio_ready'], 1)
        self.assertEqual(story.readiness('hitchhikers-guide')['audio_ready'], 0)
        self.assertEqual(story.recording_sections(library.chapter('little-prince', 1)), ['c1-s1'])
        self.assertEqual(story.recording_sections(library.chapter('hitchhikers-guide', 1)), [])
        other_store = Store(config.DATA / 'other.sqlite3')
        other_library = StoryLibrary(other_store)
        other_library.import_book({'book_id': 'hitchhikers-guide', 'chapters': [{'number': 1, 'text': 'Ciao amico.'}]})
        self.assertEqual(StoryAudio(other_store, other_library, self.speech).readiness('hitchhikers-guide')['audio_ready'], 0)
        self.assertEqual(StoryAudio(other_store, other_library, self.speech).recording_sections(
            library.chapter('little-prince', 1)), [])
        human = story.speech_for({'chapter': 1, 'section_id': 'c1-s1'})
        self.assertEqual(human['narration'], 'imported')
        with patch('teacher.story_audio.align', return_value=timings):
            separate = story.speech_for({'book_id': 'hitchhikers-guide', 'chapter': 1, 'section_id': 'c1-s1'})
        self.assertEqual(separate['narration'], 'sofia')
        self.assertNotEqual(separate['url'], human['url'])
        path.unlink()
        self.assertEqual(story.recording_sections(library.chapter('little-prince', 1)), [])
        self.assertEqual(self.synthesize.call_count, 1)


if __name__ == '__main__':
    unittest.main()
