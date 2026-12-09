import hashlib
import importlib.util
import io
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import wave

from teacher import config
from teacher.story import split_sections

spec = importlib.util.spec_from_file_location('prepare_story_recording', config.ROOT / 'scripts/prepare_story_recording.py')
recording = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recording)


class RecordingPreparationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.folder = Path(self.temporary.name)
        text = ('Una stella brilla sopra il deserto. ' * 20).strip() + '\n\n' + ('Il piccolo principe osserva la rosa. ' * 20).strip()
        self.chapter = {'number': 1, 'text': text}
        self.sections = split_sections(text, 1)
        self.assertEqual(len(self.sections), 2)
        self.questions = {section['id']: {'sha256': hashlib.sha256(section['text'].encode()).hexdigest(),
                                          'prompt': 'Che cosa osserva il piccolo principe?'} for section in self.sections}
        self.words = text.split()
        segments = [{'text': word, 'offsets': {'from': 10 + i * 20, 'to': 20 + i * 20}}
                    for i, word in enumerate(self.words)]
        chapter_folder = self.folder / 'chapter01'
        chapter_folder.mkdir()
        (chapter_folder / 'whisper.json').write_text(json.dumps({'transcription': segments}))
        self.source = chapter_folder / 'audio.wav'
        self.frame_count = len(self.words) * 20 + 20
        self.pcm = b''.join(struct.pack('<h', i % 32767) for i in range(self.frame_count))
        with wave.open(str(self.source), 'wb') as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(1000)
            audio.writeframes(self.pcm)
        metadata = {'version': 'digrande-raw-1', 'complete': True, 'chapter': 1,
                    'audio': 'audio.wav', 'audio_sha256': recording.digest(self.source),
                    'transcription': 'whisper.json', 'transcription_sha256': recording.digest(chapter_folder / 'whisper.json'),
                    'language': 'it', 'max_len': 1, 'split_on_word': True, 'output_json_full': True}
        (chapter_folder / 'raw-metadata.json').write_text(json.dumps(metadata))

    def test_exact_source_frame_partition_and_relative_section_word_timings(self):
        prepared, missing, coverage = recording.prepare_chapter(self.folder, self.chapter, self.questions)
        self.assertEqual(missing, [])
        self.assertEqual(coverage, 1)
        chunks, previous_end, word_offset = [], 0, 0
        for section, source_section in zip(prepared['sections'], self.sections):
            self.assertEqual(section['source_start_frame'], previous_end)
            path = self.folder / section['audio_path']
            with wave.open(str(path), 'rb') as audio:
                self.assertEqual(audio.getnframes(), section['source_end_frame'] - section['source_start_frame'])
                chunks.append(audio.readframes(audio.getnframes()))
            timings = section['timings']
            self.assertEqual(timings['timing'], 'aligned')
            self.assertEqual([word['text'] for word in timings['words']], source_section['text'].split())
            self.assertEqual([word['index'] for word in timings['words']], list(range(len(source_section['text'].split()))))
            for index, word in enumerate(timings['words']):
                expected_start = (10 + (word_offset + index) * 20 - section['source_start_frame']) / 1000
                self.assertAlmostEqual(word['start'], expected_start)
                self.assertGreaterEqual(word['start'], 0)
                self.assertLessEqual(word['end'], timings['duration'])
            previous_end = section['source_end_frame']
            word_offset += len(source_section['text'].split())
        self.assertEqual(previous_end, self.frame_count)
        self.assertEqual(b''.join(chunks), self.pcm)
        # A repeated preparation verifies and reuses precisely the same clips.
        again, _, _ = recording.prepare_chapter(self.folder, self.chapter, self.questions)
        self.assertEqual(again, prepared)

    def test_other_book_reference_prepares_complete_manifest_with_own_attribution(self):
        canonical = self.folder / 'canonical-text.json'
        canonical.write_text(json.dumps({'book_id': 'hitchhikers-guide', 'edition_id': 'test-local-reader',
            'recording_source': {'title': 'Original test recording', 'narrator': 'Test narrator'},
            'chapters': [self.chapter]}))
        (self.folder / 'corrections.json').write_text(json.dumps({'canonical_sha256': recording.digest(canonical),
            'complete': True, 'corrections': [], 'recording_variants': []}))
        (self.folder / 'questions.json').write_text(json.dumps(self.questions))
        with patch('sys.stdout', new=io.StringIO()):
            self.assertEqual(recording.main([str(self.folder)]), 0)
        prepared = recording.validate_manifest(self.folder / 'manifest.json')
        self.assertEqual(prepared.book_id, 'hitchhikers-guide')
        self.assertEqual(len(prepared.chapters), 1)
        self.assertEqual(prepared.chapters[1]['source']['narrator'], 'Test narrator')
        self.assertEqual(prepared.chapters[1]['title'], 'Capitolo 1')
        self.assertNotIn('Di Grande', (self.folder / 'book.json').read_text())
        # A reference from another title cannot validate this edition's clips.
        document = json.loads(canonical.read_text())
        document['book_id'] = 'little-prince'
        canonical.write_text(json.dumps(document))
        with self.assertRaises(ValueError):
            recording.validate_manifest(self.folder / 'manifest.json')

    def test_existing_same_length_corrupt_clip_is_rejected(self):
        prepared, _, _ = recording.prepare_chapter(self.folder, self.chapter, self.questions)
        path = self.folder / prepared['sections'][0]['audio_path']
        raw = bytearray(path.read_bytes())
        raw[-1] ^= 0x7f
        path.write_bytes(raw)
        with self.assertRaisesRegex(ValueError, 'does not match the source frames'):
            recording.prepare_chapter(self.folder, self.chapter, self.questions)

    def test_unknown_boundary_refuses_guess_but_one_measured_edge_is_sufficient(self):
        sections = [{'id': 'c1-s1', 'text': 'Ciao amico.'}, {'id': 'c1-s2', 'text': 'Buona sera.'}]
        unknown = [{'index': 0, 'start': .1, 'end': .4}, {'index': 3, 'start': 1.5, 'end': 1.8}]
        with self.assertRaisesRegex(ValueError, 'No measured word edge'):
            recording.boundaries(sections, unknown, 2000, 1000)
        before = [{'index': 1, 'start': .5, 'end': .9}]
        after = [{'index': 2, 'start': 1.2, 'end': 1.4}]
        self.assertEqual(recording.boundaries(sections, before, 2000, 1000), [0, 900, 2000])
        self.assertEqual(recording.boundaries(sections, after, 2000, 1000), [0, 1200, 2000])
        self.assertEqual(recording.boundaries(sections, before + after, 2000, 1000), [0, 1050, 2000])

    def test_missing_or_changed_question_hash_remains_pending(self):
        self.questions['c1-s1']['sha256'] = 'old-edition-hash'
        del self.questions['c1-s2']
        prepared, missing, _ = recording.prepare_chapter(self.folder, self.chapter, self.questions)
        self.assertEqual(missing, ['c1-s1', 'c1-s2'])
        self.assertTrue(all(section['question'] is None for section in prepared['sections']))

    def test_changed_raw_audio_or_transcription_cannot_reuse_word_evidence(self):
        original = self.source.read_bytes()
        changed = bytearray(original)
        changed[-1] ^= 0x7f
        self.source.write_bytes(changed)
        with self.assertRaisesRegex(ValueError, 'raw audio/transcription hashes changed'):
            recording.prepare_chapter(self.folder, self.chapter, self.questions)
        self.source.write_bytes(original)
        transcript = self.source.with_name('whisper.json')
        transcript.write_text(transcript.read_text() + '\n')
        with self.assertRaisesRegex(ValueError, 'raw audio/transcription hashes changed'):
            recording.prepare_chapter(self.folder, self.chapter, self.questions)

    def test_incomplete_or_failed_preparation_archives_previous_final_manifest(self):
        final = self.folder / 'manifest.json'
        old = b'{"previous": "complete edition"}'
        final.write_bytes(old)
        with patch.object(recording, 'reference_book', return_value=({'book_id': 'little-prince', 'edition_id': 'test', 'chapter_count': 27, 'source': {}, 'chapters': []}, False)), patch('sys.stdout', new=io.StringIO()):
            self.assertEqual(recording.main([str(self.folder)]), 1)
        self.assertFalse(final.exists())
        self.assertEqual(list(self.folder.glob('manifest.previous-*.json'))[0].read_bytes(), old)
        self.assertFalse(json.loads((self.folder / 'preparation.json').read_text())['complete'])
        final.write_bytes(old)
        with patch.object(recording, 'reference_book', side_effect=ValueError('Changed canonical source')):
            with self.assertRaisesRegex(ValueError, 'Changed canonical source'):
                recording.main([str(self.folder)])
        self.assertFalse(final.exists())
        self.assertEqual(len(list(self.folder.glob('manifest.previous-*.json'))), 1)

    def test_declared_raw_token_repair_preserves_original_hash(self):
        folder = self.source.parent
        original = folder / 'whisper.raw.json'
        original.write_bytes((folder / 'whisper.json').read_bytes())
        metadata_path = folder / 'raw-metadata.json'
        metadata = json.loads(metadata_path.read_text())
        metadata['transcription_repair'] = {'kind': 'whisper-token-utf8-fragments-v1', 'repaired_tokens': 1,
            'raw_transcription': 'whisper.raw.json', 'raw_transcription_sha256': recording.digest(original)}
        metadata['segment_text_unchanged'] = True
        metadata_path.write_text(json.dumps(metadata))
        recording.validate_raw_chapter(self.folder, 1)
        original.write_bytes(original.read_bytes() + b' ')
        with self.assertRaisesRegex(ValueError, 'original raw transcription hash changed'):
            recording.prepare_chapter(self.folder, self.chapter, self.questions)

    def test_supplement_changes_measured_timings_without_changing_cuts_or_audio(self):
        before, _, _ = recording.prepare_chapter(self.folder, self.chapter, self.questions)
        first = before['sections'][0]
        original = self.folder / first['audio_path']
        retry_audio = self.folder / 'retry.wav'
        retry_audio.write_bytes(original.read_bytes())
        words = first['timings']['words']
        segments = [{'text': word['text'], 'offsets': {'from': round(word['start'] * 1000), 'to': round(word['end'] * 1000)}} for word in words]
        segments[0]['offsets']['from'] += 1
        raw = self.folder / 'retry.json'
        raw.write_text(json.dumps({'transcription': segments}))
        specification = {'text_sha256': first['text_sha256'], 'clip_sha256': first['audio_sha256'],
            'audio_path': 'retry.wav', 'audio_sha256': recording.digest(retry_audio),
            'transcription_path': 'retry.json', 'transcription_sha256': recording.digest(raw),
            'timing_source': 'measured-section-retry'}
        (self.folder / 'timing-supplements.json').write_text(json.dumps({'version': 1, 'sections': {'c1-s1': specification}}))
        after, _, _ = recording.prepare_chapter(self.folder, self.chapter, self.questions)
        improved = after['sections'][0]
        self.assertEqual(improved['timing_supplement'], specification)
        self.assertAlmostEqual(improved['timings']['words'][0]['start'], words[0]['start'] + .001)
        for previous, current in zip(before['sections'], after['sections']):
            for field in ('audio_path', 'audio_sha256', 'source_start_frame', 'source_end_frame', 'source_audio_sha256'):
                self.assertEqual(previous[field], current[field])


if __name__ == '__main__':
    unittest.main()
