import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

from teacher import config
from teacher.profiles import Profiles
from teacher.speech import Speech
from teacher.store import Store
from teacher.story import DIGITAL_GUIDE, StoryLibrary
from teacher.story_audio import StoryAudio


spec = importlib.util.spec_from_file_location('prepare_story_audio', config.ROOT / 'scripts/prepare_story_audio.py')
preparation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preparation)


class AudioPreparationSelectionTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.data = patch.object(config, 'DATA', self.root)
        self.data.start()
        self.addCleanup(self.data.stop)
        voices = {}
        for teacher in ('sofia', 'serena'):
            path = self.root / (teacher + '.onnx')
            path.write_bytes(b'local test voice identity')
            voices[teacher] = {'voice': path}
        self.voices = patch.object(config, 'TEACHERS', voices)
        self.voices.start()
        self.addCleanup(self.voices.stop)
        self.synthesis = patch.object(Speech, 'synthesize', side_effect=AssertionError('Selection must never synthesize'))
        self.synth = self.synthesis.start()
        self.addCleanup(self.synthesis.stop)
        self.store = Store()
        self.profiles = Profiles(self.store)
        self.library = StoryLibrary(self.store)

    def test_jobs_select_the_requested_book_and_share_matching_profile_recordings(self):
        book, text = 'hitchhikers-guide', 'Un testo di prova per il secondo libro.'
        self.library.import_book({'book_id': book, 'chapters': [{'number': 28, 'text': text}]})
        other = self.profiles.create('Second learner')['id']
        _, other_store = self.profiles.resolve(other)
        StoryLibrary(other_store).import_book({'book_id': book, 'chapters': [{'number': 28, 'text': text}]})
        # Little Prince remains the first catalog entry, with all 27 chapters.
        self.assertEqual(self.library.catalog()['books'][0]['ready_chapters'], 27)
        jobs = preparation.jobs_for(self.profiles, ['default', other], book)
        self.assertEqual(len(jobs), 1)
        job = next(iter(jobs.values()))
        self.assertEqual((job['book_id'], job['chapter'], job['section_id']), (book, 28, 'c28-s1'))
        self.assertEqual(job['text_sha256'], hashlib.sha256(text.encode()).hexdigest())
        other_store.update_settings({'teacher': 'serena'})
        jobs = preparation.jobs_for(self.profiles, ['default', other], book)
        self.assertEqual({job['settings']['teacher'] for job in jobs.values()}, {'sofia', 'serena'})
        self.assertTrue(all(job['book_id'] == book for job in jobs.values()))
        self.assertEqual(preparation.readiness(self.profiles, ['default', other], book)['default']['sections'], 1)
        self.assertFalse((self.root / 'story/audio').exists())
        self.synth.assert_not_called()

    def test_paper_book_never_borrows_first_book_human_audio_or_jobs(self):
        self.library.import_book({'replace': True, 'chapters': [{'number': 1, 'text': 'Ciao amico.'}]})
        StoryAudio(self.store, self.library, Speech())  # Create only the temporary table.
        audio_hash = 'a' * 64
        audio_path = self.root / 'story/audio' / (audio_hash + '.wav')
        audio_path.parent.mkdir(parents=True)
        with wave.open(str(audio_path), 'wb') as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(16000)
            audio.writeframes(b'\0\0' * 16000)
        with self.store.connect() as db:
            db.execute('INSERT INTO story_audio VALUES (?,?,?,?,?,?)', (
                'little-prince', 1, 'c1-s1', hashlib.sha256(b'Ciao amico.').hexdigest(), audio_hash,
                json.dumps({'timing': 'aligned', 'duration': 1,
                            'words': [{'text': 'Ciao', 'index': 0, 'start': 0, 'end': .4}]})))
        before = audio_path.read_bytes()
        first = preparation.readiness(self.profiles, ['default'], 'little-prince')['default']
        self.assertEqual(first['audio_ready'], 1)
        with patch.object(Speech, 'cached_path', side_effect=AssertionError('Paper lessons have no audio jobs')):
            self.assertEqual(preparation.jobs_for(self.profiles, ['default'], 'hitchhikers-guide'), {})
            empty = preparation.readiness(self.profiles, ['default'], 'hitchhikers-guide')['default']
        self.assertEqual(empty['book_id'], 'hitchhikers-guide')
        self.assertEqual((empty['sections'], empty['audio_ready'], empty['timings_ready']), (0, 0, 0))
        self.assertFalse(empty['ready'])
        self.assertEqual(empty['paper_chapters'], 35)
        self.assertEqual(audio_path.read_bytes(), before)
        self.synth.assert_not_called()

    def test_dialogue_preparation_deduplicates_only_when_the_speakers_match(self):
        other = self.profiles.create('Second learner')['id']
        _, second = self.profiles.resolve(other)
        with patch.object(config, 'RUNTIME', self.root / 'runtime'):
            folder = config.RUNTIME / 'voices/nicola'
            folder.mkdir(parents=True)
            for name in ('model.onnx', 'im_nicola.bin', 'if_sara.bin', 'tokenizer.json'):
                (folder / name).write_bytes(b'test')
            shared = '– Sì, arrivo. ' + 'Ancora un momento. ' * 23
            for store, who in [(self.store, 'Arthur'), (second, 'Marvin')]:
                text = '– Pronto? – chiese ' + who + '. ' + 'Attese. ' * 57 + '\n\n' + shared
                StoryLibrary(store).import_book({'book_id': DIGITAL_GUIDE,
                                                'chapters': [{'number': 1, 'text': text}]})
            jobs = preparation.jobs_for(self.profiles, ['default', other], DIGITAL_GUIDE, 'cast')
            expected = {Speech.cached_path(shared.strip(), 'it', teacher='cast', dialogue_book=DIGITAL_GUIDE,
                                           previous_roles=(role,)).name for role in ('arthur', 'marvin')}
            self.assertEqual({key for key, job in jobs.items() if job['section_id'] == 'c1-s2'}, expected)
            self.synth.assert_not_called()

    def test_one_digital_narrator_job_serves_two_profiles_even_with_a_private_recording(self):
        other = self.profiles.create('Second learner')['id']
        _, other_store = self.profiles.resolve(other)
        other_store.update_settings({'teacher': 'serena', 'speech_rate': 1.3})
        with patch.object(config, 'RUNTIME', self.root / 'runtime'):
            model = config.RUNTIME / 'voices/it-giorgio.onnx'
            model.parent.mkdir(parents=True)
            model.write_bytes(b'local test narrator')
            model.with_suffix('.onnx.json').write_text('{}')
            self.assertEqual(preparation.jobs_for(self.profiles, ['default'], DIGITAL_GUIDE), {})
            text = 'Ciao!'
            for store in [self.store, other_store]:
                StoryLibrary(store).import_book({'book_id': DIGITAL_GUIDE,
                                                 'chapters': [{'number': 1, 'text': text}]})
            jobs = preparation.jobs_for(self.profiles, ['default', other], DIGITAL_GUIDE)
            self.assertEqual(len(jobs), 1)
            key, job = next(iter(jobs.items()))
            story = StoryAudio(self.store, self.library, Speech())
            audio = config.DATA / 'story/audio'
            audio.mkdir(parents=True)
            imported = 'e' * 64
            (audio / (imported + '.wav')).write_bytes(b'private recording')
            with self.store.connect() as db:
                db.execute('INSERT INTO story_audio VALUES (?,?,?,?,?,?)', (
                    DIGITAL_GUIDE, 1, 'c1-s1', job['text_sha256'], imported, '{}'))
            selected = story.speech_for({'book_id': DIGITAL_GUIDE, 'chapter': 1, 'section_id': 'c1-s1'})
            self.assertEqual(selected['narration'], 'imported')

            def render(text, model, speaker, rate, temporary):
                with wave.open(str(temporary), 'wb') as wav:
                    wav.setnchannels(1)
                    wav.setsampwidth(2)
                    wav.setframerate(16000)
                    wav.writeframes(b'\0\0' * 16000)
                return [{'text': text, 'index': 0, 'start': .1, 'end': .8}]
            self.synthesis.stop()
            with patch.object(preparation, '_speech', Speech()), patch.object(Speech, '_synthesize_file', side_effect=render):
                result = preparation.prepare_section(job)
            self.assertEqual((result['teacher'], result['timing']), ('giorgio', 'aligned'))
            self.assertEqual(result['url'], '/story-audio/' + key)
            self.assertTrue(preparation.readiness(self.profiles, [other], DIGITAL_GUIDE)[other]['ready'])

    def test_reports_have_separate_paths_and_do_not_overwrite_the_other_book(self):
        first = {'book': 'little-prince', 'complete': True, 'recordings': {'first': {}}}
        second = {'book': 'hitchhikers-guide', 'complete': False, 'recordings': {}}
        preparation.write_report(first)
        first_path = preparation.report_path('little-prince')
        original = first_path.read_bytes()
        preparation.write_report(second)
        second_path = preparation.report_path('hitchhikers-guide')
        self.assertEqual(first_path.name, 'offline-preparation.json')
        self.assertEqual(second_path.name, 'offline-preparation-hitchhikers-guide.json')
        self.assertNotEqual(first_path, second_path)
        self.assertEqual(first_path.read_bytes(), original)
        self.assertEqual(json.loads(second_path.read_text()), second)
        second['complete'] = True
        preparation.write_report(second)
        self.assertEqual(json.loads(second_path.read_text()), second)
        self.assertEqual(first_path.read_bytes(), original)
        self.assertEqual(list(first_path.parent.glob('*.tmp')), [])


if __name__ == '__main__':
    unittest.main()
