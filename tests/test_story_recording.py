import copy
from contextlib import closing
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch
import wave

from teacher import config
from teacher.store import Store
from teacher.story import StoryLibrary, split_sections
from teacher.story_audio import StoryAudio
from teacher import story_recording
from teacher.story_recording import install_recording, validate_manifest


class RecordingImportTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.data = patch.object(config, 'DATA', self.root / 'data')
        self.data.start()
        self.addCleanup(self.data.stop)
        self.edition = self.root / 'edition'
        self.edition.mkdir()
        self.wav = self.edition / 'clip.wav'
        with wave.open(str(self.wav), 'wb') as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(16000)
            handle.writeframes(b'\0\0' * 16000)
        digest = hashlib.sha256(self.wav.read_bytes()).hexdigest()
        self.manifest = self.edition / 'manifest.json'
        self.document = {'version': 1, 'edition_id': 'test-reader',
                         'source': {'title': 'Test human recording', 'url': 'https://example.com/recording',
                                    'narrator': 'Test reader', 'rights': 'Test fixture'}, 'chapters': []}
        for n in range(1, 28):
            text = f'Ciao amico {n}.'
            section = split_sections(text, n)[0]
            text_hash = hashlib.sha256(text.encode()).hexdigest()
            words = [{'text': word, 'index': i, 'start': i * .3, 'end': (i + 1) * .3}
                     for i, word in enumerate(text.split())]
            self.document['chapters'].append({'number': n, 'text': text, 'sections': [{
                'id': section['id'], 'text_sha256': text_hash, 'audio_path': 'clip.wav',
                'audio_sha256': digest, 'timings': {'timing': 'aligned', 'duration': 1, 'words': words},
                'question': {'sha256': text_hash, 'prompt': 'Chi viene salutato in questo brano?'}}]})
        self.write_manifest()
        self.stores = {pid: Store(config.DATA / (pid + '.sqlite3')) for pid in ('one', 'two')}
        for store in self.stores.values():
            library = StoryLibrary(store)
            StoryAudio(store, library, Mock())
            library.save_progress({'chapter': 1, 'answers': {'c1-q1': 'My old answer'}})
            with store.connect() as db:
                db.execute('INSERT INTO story_exchanges(book,chapter,section,role,content,created) VALUES (?,?,?,?,?,?)',
                           ('little-prince', 1, 'c1-s1', 'user', 'Old discussion', 'now'))
                db.execute('INSERT INTO story_progress VALUES (?,?,?)', ('another-book', 1, '{"keep":true}'))
        self.old = {pid: StoryLibrary(store).export() for pid, store in self.stores.items()}

    def write_manifest(self, document=None):
        self.manifest.write_text(json.dumps(document or self.document, ensure_ascii=False))

    def add_provenance(self):
        canonical = self.edition / 'canonical-text.json'
        canonical.write_text(json.dumps({'chapters': [{'number': chapter['number'], 'text': chapter['text']}
                                                      for chapter in self.document['chapters']]}))
        corrections = self.edition / 'corrections.json'
        corrections.write_text(json.dumps({'canonical_sha256': hashlib.sha256(canonical.read_bytes()).hexdigest(),
                                           'complete': True, 'corrections': [], 'recording_variants': []}))
        self.document['source'].update(canonical_sha256=hashlib.sha256(canonical.read_bytes()).hexdigest(),
                                       corrections_sha256=hashlib.sha256(corrections.read_bytes()).hexdigest())
        for chapter in self.document['chapters']:
            n = chapter['number']
            folder = self.edition / f'chapter{n:02d}'
            folder.mkdir()
            (folder / 'audio.wav').write_bytes(self.wav.read_bytes())
            (folder / 'whisper.json').write_text(json.dumps({'transcription': [
                {'text': word, 'offsets': {'from': i * 300, 'to': (i + 1) * 300}, 'tokens': []}
                for i, word in enumerate(chapter['text'].split())]}))
            metadata = {'version': 'story-recording-raw-1', 'complete': True, 'chapter': n,
                        'audio': 'audio.wav', 'audio_sha256': hashlib.sha256(self.wav.read_bytes()).hexdigest(),
                        'transcription': 'whisper.json', 'transcription_sha256': hashlib.sha256((folder / 'whisper.json').read_bytes()).hexdigest(),
                        'language': 'it', 'max_len': 1, 'split_on_word': True, 'output_json_full': True}
            (folder / 'raw-metadata.json').write_text(json.dumps(metadata))
            chapter['sections'][0].update(source_start_frame=0, source_end_frame=16000,
                source_audio_sha256=metadata['audio_sha256'], source_transcription_sha256=metadata['transcription_sha256'],
                source_metadata_sha256=hashlib.sha256((folder / 'raw-metadata.json').read_bytes()).hexdigest())
        self.write_manifest()

    def add_supplement(self):
        # A legal extra RIFF chunk changes the container hash, while the PCM
        # samples and format remain identical to the already prepared clip.
        original = self.wav.read_bytes()
        retry = bytearray(original[:12] + b'JUNK' + (4).to_bytes(4, 'little') + b'test' + original[12:])
        retry[4:8] = (len(retry) - 8).to_bytes(4, 'little')
        retry_audio = self.edition / 'retry.wav'
        retry_audio.write_bytes(retry)
        transcript = self.edition / 'retry.json'
        text = self.document['chapters'][0]['text']
        words = [{'text': word, 'index': i, 'start': (50 + i * 300) / 1000, 'end': (250 + i * 300) / 1000}
                 for i, word in enumerate(text.split())]
        transcript.write_text(json.dumps({'transcription': [
            {'text': word['text'], 'offsets': {'from': round(word['start'] * 1000), 'to': round(word['end'] * 1000)}}
            for word in words]}))
        attempt = self.edition / 'attempt.json'
        attempt.write_text('{"purpose":"measured retry"}')
        specification = {'text_sha256': hashlib.sha256(text.encode()).hexdigest(),
            'clip_sha256': hashlib.sha256(original).hexdigest(), 'audio_path': retry_audio.name,
            'audio_sha256': hashlib.sha256(retry).hexdigest(), 'transcription_path': transcript.name,
            'transcription_sha256': hashlib.sha256(transcript.read_bytes()).hexdigest(),
            'attempt_path': attempt.name, 'attempt_sha256': hashlib.sha256(attempt.read_bytes()).hexdigest(),
            'timing_source': 'test-measured-retry'}
        specification_path = self.edition / 'timing-supplements.json'
        specification_path.write_text(json.dumps({'version': 1, 'sections': {'c1-s1': specification}}))
        self.document['source']['timing_supplements_sha256'] = hashlib.sha256(specification_path.read_bytes()).hexdigest()
        section = self.document['chapters'][0]['sections'][0]
        section['timing_supplement'] = specification
        section['timings'] = {'timing': 'aligned', 'words': words, 'duration': 1, 'coverage': 1,
                              'timing_source': specification['timing_source']}
        self.write_manifest()

    def test_validate_is_read_only_and_cli_defaults_to_verification(self):
        result = validate_manifest(self.manifest)
        self.assertEqual((len(result.chapters), len(result.audio)), (27, 27))
        self.assertEqual(result.chapters[1]['sections'][0]['questions'][0]['prompt'],
                         'Chi viene salutato in questo brano?')
        spec = importlib.util.spec_from_file_location('import_story_recording', config.ROOT / 'scripts/import_story_recording.py')
        cli = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli)
        with patch.object(cli, 'Store', side_effect=AssertionError('Verification opened a database')), patch('sys.stdout', new=io.StringIO()) as stdout:
            self.assertEqual(cli.main([str(self.manifest), '--all-profiles']), 0)
        self.assertEqual(json.loads(stdout.getvalue())['mode'], 'verify-only')
        self.assertFalse((config.DATA / 'story/backups').exists())
        self.assertFalse((config.DATA / 'story/audio').exists())
        for pid, store in self.stores.items():
            self.assertEqual(StoryLibrary(store).export(), self.old[pid])

    def test_second_book_install_and_shorter_replacement_preserve_first_book(self):
        self.document.update(book_id='hitchhikers-guide', chapter_count=2)
        self.document['chapters'] = self.document['chapters'][:2]
        self.write_manifest()
        for store in self.stores.values():
            StoryLibrary(store).save_progress({'book_id': 'hitchhikers-guide', 'chapter': 3,
                'notes': 'My paper-book notes for another chapter.'})
        before = {pid: StoryLibrary(store).export('little-prince') for pid, store in self.stores.items()}
        installed = install_recording(self.manifest, self.stores)
        self.assertEqual(installed['book_id'], 'hitchhikers-guide')
        for pid, store in self.stores.items():
            library = StoryLibrary(store)
            self.assertEqual(library.export('little-prince'), before[pid])
            self.assertEqual(library.chapter('hitchhikers-guide', 3)['progress']['notes'],
                             'My paper-book notes for another chapter.')
            library.save_progress({'book_id': 'hitchhikers-guide', 'chapter': 2, 'answers': {'c2-q1': 'Keep until replaced'}})
            audio = StoryAudio(store, library, Mock())
            self.assertTrue(audio.readiness('hitchhikers-guide')['ready'])
            self.assertEqual(audio.speech_for({'book_id': 'hitchhikers-guide', 'chapter': 1, 'section_id': 'c1-s1'})['narration'], 'imported')
        self.document.update(chapter_count=1)
        self.document['chapters'] = self.document['chapters'][:1]
        self.write_manifest()
        replacement = install_recording(self.manifest, self.stores)
        for pid, store in self.stores.items():
            self.assertEqual(replacement['profiles'][pid]['reset_chapters'], [2])
            self.assertEqual(StoryLibrary(store).export('little-prince'), before[pid])
            self.assertEqual(StoryLibrary(store).chapter('hitchhikers-guide', 3)['progress']['notes'],
                             'My paper-book notes for another chapter.')
            with store.connect() as db:
                for table in story_recording.TABLES:
                    self.assertEqual(db.execute('SELECT COUNT(*) FROM ' + table + ' WHERE book=? AND chapter=2',
                                                ('hitchhikers-guide',)).fetchone()[0], 0)
        self.assertIsNone(install_recording(self.manifest, self.stores)['backup'])

    def test_second_book_requires_complete_explicit_chapter_count(self):
        self.document.update(book_id='hitchhikers-guide')
        self.document['chapters'] = self.document['chapters'][:2]
        for count in (None, 3):
            with self.subTest(count=count):
                self.document['chapter_count'] = count
                self.write_manifest()
                with self.assertRaises(ValueError):
                    validate_manifest(self.manifest)
        self.document['chapter_count'] = 2
        self.write_manifest()
        self.assertEqual(validate_manifest(self.manifest).book_id, 'hitchhikers-guide')

    def test_install_shared_human_audio_backup_and_idempotent_progress(self):
        prior_text = StoryLibrary(self.stores['one']).chapter('little-prince', 1)['sections'][0]['text']
        tts = config.DATA / 'story/audio/old-teacher.wav'
        tts.parent.mkdir(parents=True)
        tts.write_bytes(b'preserve existing teacher recordings')
        result = install_recording(self.manifest, self.stores)
        self.assertTrue(all(status['installed'] for status in result['profiles'].values()))
        backup = Path(result['backup'])
        for pid in self.stores:
            with closing(sqlite3.connect(backup / (pid + '.sqlite3'))) as db:
                content = db.execute('SELECT content FROM story_progress WHERE book=? AND chapter=1', ('little-prince',)).fetchone()[0]
                self.assertEqual(json.loads(content)['answers']['c1-q1'], 'My old answer')
                self.assertEqual(db.execute('SELECT content FROM story_exchanges').fetchone()[0], 'Old discussion')
            resolved = json.loads((backup / (pid + '-resolved-chapters.json')).read_text())
            self.assertEqual(resolved['chapters'][0]['sections'][0]['text'], prior_text)
        self.assertTrue(self.wav.is_file())
        self.assertEqual(tts.read_bytes(), b'preserve existing teacher recordings')
        urls = set()
        for pid, store in self.stores.items():
            library = StoryLibrary(store)
            speech = Mock()
            speech.synthesize.side_effect = AssertionError('Human recording fell back to synthesis')
            audio = StoryAudio(store, library, speech)
            for n in range(1, 28):
                normal = audio.speech_for({'chapter': n, 'section_id': f'c{n}-s1'})
                slow = audio.speech_for({'chapter': n, 'section_id': f'c{n}-s1', 'slow': True})
                self.assertEqual(normal['narration'], 'imported')
                self.assertEqual(normal['url'], slow['url'])
                self.assertEqual(slow['playback_rate'], .8)
                self.assertEqual(normal['words'], slow['words'])
                urls.add(normal['url'])
            speech.synthesize.assert_not_called()
            self.assertTrue(audio.readiness()['ready'])
            self.assertEqual(library.chapter('little-prince', 1)['progress']['answers'], {})
            with store.connect() as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM story_exchanges').fetchone()[0], 0)
                self.assertEqual(db.execute('SELECT content FROM story_progress WHERE book=?', ('another-book',)).fetchone()[0], '{"keep":true}')
            library.save_progress({'chapter': 1, 'answers': {'c1-q1': 'New answer ' + pid}})
            with store.connect() as db:
                db.execute('INSERT INTO story_exchanges(book,chapter,section,role,content,created) VALUES (?,?,?,?,?,?)',
                           ('little-prince', 1, 'c1-s1', 'user', 'New discussion', 'now'))
        self.assertEqual(len(urls), 1)
        second = install_recording(self.manifest, self.stores)
        self.assertIsNone(second['backup'])
        self.assertTrue(all(status['unchanged'] and not status['installed'] for status in second['profiles'].values()))
        self.assertEqual(len(list((config.DATA / 'story/backups').iterdir())), 1)
        for pid, store in self.stores.items():
            self.assertEqual(StoryLibrary(store).chapter('little-prince', 1)['progress']['answers']['c1-q1'], 'New answer ' + pid)
            with store.connect() as db:
                self.assertEqual(db.execute('SELECT content FROM story_exchanges').fetchone()[0], 'New discussion')

    def test_invalid_manifest_never_changes_profiles_or_publishes_files(self):
        cases = []
        for field, value in (('audio_path', '../outside.wav'), ('audio_path', str(self.wav)),
                             ('audio_sha256', '0' * 64), ('text_sha256', '0' * 64), ('id', 'c1-s2')):
            document = copy.deepcopy(self.document)
            document['chapters'][0]['sections'][0][field] = value
            cases.append((field, document))
        document = copy.deepcopy(self.document)
        document['chapters'][0]['sections'][0]['question']['sha256'] = '0' * 64
        cases.append(('question hash', document))
        document = copy.deepcopy(self.document)
        document['chapters'][0]['sections'][0]['timings']['words'][0]['text'] = 'Wrong'
        cases.append(('word mismatch', document))
        document = copy.deepcopy(self.document)
        document['chapters'][0]['sections'][0]['timings']['words'][1]['start'] = .1
        cases.append(('overlap', document))
        document = copy.deepcopy(self.document)
        document['chapters'][0]['sections'][0]['timings']['duration'] = 2
        cases.append(('duration', document))
        document = copy.deepcopy(self.document)
        document['chapters'].pop()
        cases.append(('missing chapter', document))
        for label, document in cases:
            with self.subTest(case=label):
                self.write_manifest(document)
                with self.assertRaises(ValueError):
                    install_recording(self.manifest, self.stores)
                for pid, store in self.stores.items():
                    self.assertEqual(StoryLibrary(store).export(), self.old[pid])
                self.assertFalse((config.DATA / 'story/backups').exists())
                self.assertFalse((config.DATA / 'story/audio').exists())

    def test_symlink_escape_and_truncated_wav_rejected(self):
        outside = self.root / 'outside.wav'
        outside.write_bytes(self.wav.read_bytes())
        link = self.edition / 'link.wav'
        link.symlink_to(outside)
        document = copy.deepcopy(self.document)
        document['chapters'][0]['sections'][0]['audio_path'] = 'link.wav'
        self.write_manifest(document)
        with self.assertRaisesRegex(ValueError, 'inside the edition'):
            validate_manifest(self.manifest)
        self.write_manifest()
        self.wav.write_bytes(self.wav.read_bytes()[:-1000])
        with self.assertRaisesRegex(ValueError, 'truncated'):
            validate_manifest(self.manifest)

    def test_incomplete_timing_is_honest_and_missing_shared_clip_can_be_restored(self):
        for chapter in self.document['chapters']:
            chapter['sections'][0]['timings'] = {'timing': 'unavailable', 'duration': 1, 'words': []}
        self.write_manifest()
        first = install_recording(self.manifest, self.stores)
        digest = self.document['chapters'][0]['sections'][0]['audio_sha256']
        published = config.DATA / 'story/audio' / (digest + '.wav')
        published.unlink()
        second = install_recording(self.manifest, self.stores)
        self.assertIsNone(second['backup'])
        self.assertTrue(published.is_file())
        self.assertTrue(Path(first['backup']).is_dir())
        store = self.stores['one']
        result = StoryAudio(store, StoryLibrary(store), Mock()).speech_for({'chapter': 1, 'section_id': 'c1-s1'})
        self.assertEqual((result['timing'], result['words']), ('unavailable', []))

    def test_profile_changes_after_backup_are_not_discarded(self):
        publish = story_recording._publish

        def concurrent_update(recording):
            publish(recording)
            StoryLibrary(self.stores['one']).save_progress({'chapter': 1, 'answers': {'c1-q1': 'Written after backup'}})

        with patch.object(story_recording, '_publish', side_effect=concurrent_update):
            with self.assertRaisesRegex(ValueError, 'changed after backup'):
                install_recording(self.manifest, self.stores)
        current = StoryLibrary(self.stores['one']).export()
        self.assertEqual(current['chapters'], self.old['one']['chapters'])
        self.assertEqual(current['audio'], self.old['one']['audio'])
        self.assertEqual(StoryLibrary(self.stores['one']).chapter('little-prince', 1)['progress']['answers']['c1-q1'],
                         'Written after backup')
        self.assertEqual(StoryLibrary(self.stores['two']).export(), self.old['two'])

    def test_profile_transaction_rolls_back_text_audio_and_progress_together(self):
        with self.stores['one'].connect() as db:
            db.execute("""CREATE TRIGGER reject_test_import BEFORE INSERT ON story_chapters
                          WHEN NEW.chapter=2 BEGIN SELECT RAISE(ABORT, 'test interruption'); END""")
        with self.assertRaisesRegex(sqlite3.IntegrityError, 'test interruption'):
            install_recording(self.manifest, self.stores)
        for pid, store in self.stores.items():
            self.assertEqual(StoryLibrary(store).export(), self.old[pid])
        self.assertEqual(len(list((config.DATA / 'story/backups').iterdir())), 1)

    def test_generated_manifest_rejects_changed_corrections_and_reference(self):
        self.add_provenance()
        self.assertEqual(len(validate_manifest(self.manifest).audio), 27)
        corrections_path = self.edition / 'corrections.json'
        original = corrections_path.read_bytes()
        corrections = json.loads(original)
        corrections['complete'] = False
        corrections_path.write_text(json.dumps(corrections))
        with self.assertRaisesRegex(ValueError, 'changed or review is incomplete'):
            install_recording(self.manifest, self.stores)
        # Updating the expected checksum still cannot mark an unreviewed edition ready.
        self.document['source']['corrections_sha256'] = hashlib.sha256(corrections_path.read_bytes()).hexdigest()
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, 'changed or review is incomplete'):
            validate_manifest(self.manifest)
        corrections_path.write_bytes(original)
        canonical_path = self.edition / 'canonical-text.json'
        canonical = json.loads(canonical_path.read_text())
        canonical['chapters'][0]['text'] = 'Una versione nuova del testo.'
        canonical_path.write_text(json.dumps(canonical))
        corrections = json.loads(original)
        corrections['canonical_sha256'] = hashlib.sha256(canonical_path.read_bytes()).hexdigest()
        corrections_path.write_text(json.dumps(corrections))
        self.document['source'].update(canonical_sha256=corrections['canonical_sha256'],
            corrections_sha256=hashlib.sha256(corrections_path.read_bytes()).hexdigest())
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, 'differs from the current corrected reference'):
            install_recording(self.manifest, self.stores)
        for pid, store in self.stores.items():
            self.assertEqual(StoryLibrary(store).export(), self.old[pid])
        self.assertFalse((config.DATA / 'story/backups').exists())

    def test_generated_manifest_rejects_changed_raw_timing_evidence(self):
        self.add_provenance()
        folder = self.edition / 'chapter01'
        transcript = folder / 'whisper.json'
        transcript.write_text(transcript.read_text() + '\n')
        with self.assertRaisesRegex(ValueError, 'raw audio/transcription hashes changed'):
            validate_manifest(self.manifest)
        metadata_path = folder / 'raw-metadata.json'
        metadata = json.loads(metadata_path.read_text())
        metadata['transcription_sha256'] = hashlib.sha256(transcript.read_bytes()).hexdigest()
        metadata_path.write_text(json.dumps(metadata))
        with self.assertRaisesRegex(ValueError, 'raw timing evidence changed'):
            validate_manifest(self.manifest)

    def test_generated_manifest_cannot_omit_a_source_frame(self):
        self.add_provenance()
        trimmed = self.edition / 'trimmed.wav'
        with wave.open(str(trimmed), 'wb') as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(16000)
            handle.writeframes(b'\0\0' * 15999)
        section = self.document['chapters'][0]['sections'][0]
        section.update(audio_path='trimmed.wav', audio_sha256=hashlib.sha256(trimmed.read_bytes()).hexdigest(), source_end_frame=15999)
        section['timings']['duration'] = 15999 / 16000
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, 'omit source audio'):
            validate_manifest(self.manifest)

    def test_supplement_recomputes_spans_and_requires_identical_pcm_and_hashes(self):
        self.add_supplement()
        prepared = validate_manifest(self.manifest)
        self.assertEqual(prepared.audio['c1-s1']['timings']['words'][0]['start'], .05)
        self.assertEqual(prepared.audio['c1-s1']['timings']['timing_source'], 'test-measured-retry')
        # Plausible but invented offsets still fail: the raw retry is authoritative.
        self.document['chapters'][0]['sections'][0]['timings']['words'][0]['start'] = .04
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, 'differ from the measured retry'):
            validate_manifest(self.manifest)
        self.document['chapters'][0]['sections'][0]['timings']['words'][0]['start'] = .05
        self.write_manifest()
        raw = self.edition / 'retry.json'
        raw.write_text(raw.read_text() + '\n')
        with self.assertRaisesRegex(ValueError, 'Supplemental transcription hash changed'):
            validate_manifest(self.manifest)

    def test_supplement_rejects_different_pcm_even_with_matching_container_hash(self):
        self.add_supplement()
        retry = self.edition / 'retry.wav'
        changed = bytearray(retry.read_bytes())
        changed[-1] ^= 0x7f
        retry.write_bytes(changed)
        section = self.document['chapters'][0]['sections'][0]
        section['timing_supplement']['audio_sha256'] = hashlib.sha256(changed).hexdigest()
        specification_path = self.edition / 'timing-supplements.json'
        specification_path.write_text(json.dumps({'version': 1, 'sections': {'c1-s1': section['timing_supplement']}}))
        self.document['source']['timing_supplements_sha256'] = hashlib.sha256(specification_path.read_bytes()).hexdigest()
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, 'exactly the existing clip PCM'):
            validate_manifest(self.manifest)

    def test_timing_only_update_preserves_progress_and_exchanges(self):
        install_recording(self.manifest, self.stores)
        before = {}
        for pid, store in self.stores.items():
            library = StoryLibrary(store)
            library.save_progress({'chapter': 1, 'section_id': 'c1-s1', 'completed_sections': ['c1-s1'],
                                   'completed': True, 'answers': {'c1-q1': 'Keep this completed answer'}})
            library.save_progress({'chapter': 2, 'answers': {'c2-q1': 'Keep another chapter'}})
            with store.connect() as db:
                db.execute('INSERT INTO story_exchanges(book,chapter,section,role,content,created) VALUES (?,?,?,?,?,?)',
                           ('little-prince', 1, 'c1-s1', 'user', 'Keep this discussion', 'now'))
            before[pid] = library.export()
        self.add_supplement()  # Changes timing plus source provenance, not lesson content.
        installed = install_recording(self.manifest, self.stores)
        self.assertTrue(all(result['installed'] and result['reset_chapters'] == [] for result in installed['profiles'].values()))
        for pid, store in self.stores.items():
            after = StoryLibrary(store).export()
            self.assertEqual(after['progress'], before[pid]['progress'])
            self.assertEqual(after['exchanges'], before[pid]['exchanges'])
            response = StoryAudio(store, StoryLibrary(store), Mock()).speech_for({'chapter': 1, 'section_id': 'c1-s1'})
            self.assertEqual(response['words'][0]['start'], .05)
        # A later teaching-content change resets only that changed chapter.
        self.document['chapters'][0]['sections'][0]['question']['prompt'] = 'Quale saluto viene usato in questo brano?'
        self.write_manifest()
        changed = install_recording(self.manifest, self.stores)
        self.assertTrue(all(result['reset_chapters'] == [1] for result in changed['profiles'].values()))
        for store in self.stores.values():
            library = StoryLibrary(store)
            self.assertEqual(library.chapter('little-prince', 1)['progress']['answers'], {})
            self.assertEqual(library.chapter('little-prince', 2)['progress']['answers']['c2-q1'], 'Keep another chapter')


if __name__ == '__main__':
    unittest.main()
