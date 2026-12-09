import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

from teacher import config

spec = importlib.util.spec_from_file_location('transcribe_story_recording', config.ROOT / 'scripts/transcribe_story_recording.py')
recording = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recording)


class TranscriptionPreparationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / 'input'
        self.source.mkdir()
        self.output = self.root / 'edition'
        self.output.mkdir()
        self.folder = self.output / 'chapter01'
        self.folder.mkdir()
        self.mp3 = self.source / 'chapter01.mp3'
        self.mp3.write_bytes(b'local recording')
        self.runtime = {'ffmpeg': 'ffmpeg', 'binary': self.root / 'whisper-cli', 'model': self.root / 'model.bin',
                        'env': {}, 'hashes': {'model_sha256': '1' * 64, 'whisper_binary_sha256': '2' * 64}}
        self.data = {'transcription': [{'text': ' Ciao', 'offsets': {'from': 0, 'to': 400},
                                        'tokens': [{'text': ' Ciao', 'p': .9, 'id': 12}]}]}
        self.make_wav(self.folder / 'audio.wav')
        (self.folder / 'whisper.json').write_text(json.dumps(self.data))
        self.meta = {'version': recording.VERSION, 'complete': True, 'chapter': 1,
                     'source_sha256': recording.digest(self.mp3), 'audio': 'audio.wav',
                     'audio_sha256': recording.digest(self.folder / 'audio.wav'), 'duration': .5,
                     'transcription': 'whisper.json', 'transcription_sha256': recording.digest(self.folder / 'whisper.json'),
                     'language': 'it', 'max_len': 1, 'split_on_word': True, 'output_json_full': True,
                     'segments': 1, **self.runtime['hashes']}
        self.write_meta()

    @staticmethod
    def make_wav(path):
        with wave.open(str(path), 'wb') as audio:
            audio.setnchannels(1)
            audio.setframerate(16000)
            audio.setsampwidth(2)
            audio.writeframes(b'\0\0' * 8000)

    def write_meta(self):
        (self.folder / 'raw-metadata.json').write_text(json.dumps(self.meta))

    def cache(self):
        return recording.cached_chapter(self.folder, recording.digest(self.mp3), 1, self.runtime['hashes'])

    def test_complete_cache_reuses_without_subprocess_or_rewriting_artifacts(self):
        before = {path.name: (path.read_bytes(), path.stat().st_mtime_ns) for path in self.folder.iterdir()}
        with patch.object(recording.Processes, 'run', side_effect=AssertionError('No subprocess expected')):
            result, reused = recording.prepare_chapter(1, self.source, self.output, self.runtime, recording.Processes())
        self.assertTrue(reused)
        self.assertEqual(result, self.meta)
        self.assertEqual(before, {path.name: (path.read_bytes(), path.stat().st_mtime_ns) for path in self.folder.iterdir()})

    def test_legacy_cache_requires_both_output_hashes(self):
        self.meta['version'] = recording.LEGACY_VERSION
        for key in self.runtime['hashes']:
            self.meta.pop(key)
        self.write_meta()
        self.assertIsNotNone(self.cache())
        # Same duration and header are not sufficient: changed samples invalidate it.
        audio = self.folder / 'audio.wav'
        content = bytearray(audio.read_bytes())
        content[-1] ^= 0x7f
        audio.write_bytes(content)
        self.assertIsNone(self.cache())

    def test_source_transcript_and_runtime_changes_invalidate_cache(self):
        original = self.mp3.read_bytes()
        self.mp3.write_bytes(b'different recording')
        self.assertIsNone(self.cache())
        self.mp3.write_bytes(original)
        transcript = self.folder / 'whisper.json'
        original = transcript.read_bytes()
        transcript.write_text(json.dumps({'transcription': []}))
        self.assertIsNone(self.cache())
        transcript.write_bytes(original)
        self.runtime['hashes']['model_sha256'] = '3' * 64
        self.assertIsNone(self.cache())

    def test_valid_hashes_do_not_hide_truncation_or_missing_full_token_evidence(self):
        audio = self.folder / 'audio.wav'
        audio.write_bytes(audio.read_bytes()[:-2])
        self.meta['audio_sha256'] = recording.digest(audio)
        self.write_meta()
        self.assertIsNone(self.cache())
        self.make_wav(audio)
        self.meta['audio_sha256'] = recording.digest(audio)
        del self.data['transcription'][0]['tokens']
        transcript = self.folder / 'whisper.json'
        transcript.write_text(json.dumps(self.data))
        self.meta['transcription_sha256'] = recording.digest(transcript)
        self.write_meta()
        self.assertIsNone(self.cache())

    def test_failed_transcription_does_not_publish_staged_files_or_damage_old_artifacts(self):
        self.mp3.write_bytes(b'new recording')
        before = {name: (self.folder / name).read_bytes() for name in ('audio.wav', 'whisper.json', 'raw-metadata.json')}

        def fail(command, log, **kwargs):
            if command[0] == 'ffmpeg':
                self.make_wav(Path(command[-1]))
            else:
                raise subprocess.TimeoutExpired(command, kwargs['timeout'])

        with patch.object(recording.Processes, 'run', side_effect=fail):
            with self.assertRaises(subprocess.TimeoutExpired):
                recording.prepare_chapter(1, self.source, self.output, self.runtime, recording.Processes())
        self.assertEqual(before, {name: (self.folder / name).read_bytes() for name in before})
        self.assertEqual(list(self.folder.glob('.raw-*')), [])

    def test_success_preserves_full_raw_json_and_records_matching_output_hashes(self):
        self.mp3.write_bytes(b'new recording')
        raw = json.dumps(self.data, indent=4) + '\n'

        def produce(command, log, **kwargs):
            if command[0] == 'ffmpeg':
                self.make_wav(Path(command[-1]))
            else:
                self.assertIn('-ojf', command)
                self.assertIn('-sow', command)
                self.assertEqual(command[command.index('-ml') + 1], '1')
                Path(command[command.index('-of') + 1] + '.json').write_text(raw)

        with patch.object(recording.Processes, 'run', side_effect=produce):
            meta, reused = recording.prepare_chapter(1, self.source, self.output, self.runtime, recording.Processes())
        self.assertFalse(reused)
        self.assertEqual((self.folder / 'whisper.json').read_text(), raw)
        self.assertEqual(meta, self.cache())
        self.assertEqual(list(self.folder.glob('.raw-*')), [])

    def test_missing_chapters_fail_before_runtime_or_output_mutation(self):
        destination = self.root / 'untouched'
        with patch.object(recording, 'local_runtime', side_effect=AssertionError('No runtime work expected')), patch('sys.stderr', new=io.StringIO()):
            with self.assertRaises(SystemExit) as error:
                recording.main([str(self.source), str(destination)])
        self.assertEqual(error.exception.code, 2)
        self.assertFalse(destination.exists())

    def test_timeout_terminates_and_reaps_only_the_owned_subprocess(self):
        marker = self.root / 'owned-pid'
        command = [sys.executable, '-c',
                   'import os,sys,time; from pathlib import Path; Path(sys.argv[1]).write_text(str(os.getpid())); time.sleep(30)',
                   str(marker)]
        processes = recording.Processes()
        with self.assertRaises(subprocess.TimeoutExpired):
            processes.run(command, self.root / 'process.log', timeout=.5)
        self.assertTrue(marker.exists())
        with self.assertRaises(ProcessLookupError):
            os.kill(int(marker.read_text()), 0)
        self.assertEqual(processes.children, set())

    @staticmethod
    def fragmented_json():
        data = {'transcription': [{'text': ' È', 'offsets': {'from': 0, 'to': 400}, 'tokens': [
            {'text': '<first>', 'id': 127, 'p': .8, 'offsets': {'from': 0, 'to': 200}},
            {'text': '<second>', 'id': 230, 'p': .9, 'offsets': {'from': 200, 'to': 400}}]}]}
        return json.dumps(data, ensure_ascii=False).encode('utf-8').replace(b'<first>', b'\xc3').replace(b'<second>', b'\x88')

    def test_fragmented_utf8_tokens_preserve_raw_bytes_and_leave_segment_words_unchanged(self):
        raw = self.fragmented_json()
        path = self.folder / 'whisper.json'
        path.write_bytes(raw)
        data, metadata = recording.prepare_transcription(path, .5)
        self.assertEqual((self.folder / 'whisper.raw.json').read_bytes(), raw)
        self.assertEqual(data['transcription'][0]['text'], ' È')
        tokens = data['transcription'][0]['tokens']
        self.assertEqual([token['text'] for token in tokens], ['\ufffd', '\ufffd'])
        self.assertEqual([token['raw_utf8_hex'] for token in tokens], ['c3', '88'])
        self.assertEqual([token['id'] for token in tokens], [127, 230])
        self.assertEqual([token['p'] for token in tokens], [.8, .9])
        self.assertEqual(tokens[1]['offsets'], {'from': 200, 'to': 400})
        self.assertEqual(metadata['transcription_repair']['repaired_tokens'], 2)
        self.assertTrue(metadata['segment_text_unchanged'])
        self.assertEqual(json.loads(path.read_text(encoding='utf-8')), data)

    def test_invalid_utf8_in_segment_words_is_rejected_and_original_artifacts_remain(self):
        self.mp3.write_bytes(b'new recording')
        raw = self.fragmented_json().replace(' È'.encode(), b' \xc3')
        before = {name: (self.folder / name).read_bytes() for name in ('audio.wav', 'whisper.json', 'raw-metadata.json')}

        def produce(command, log, **kwargs):
            if command[0] == 'ffmpeg':
                self.make_wav(Path(command[-1]))
            else:
                Path(command[command.index('-of') + 1] + '.json').write_bytes(raw)

        with patch.object(recording.Processes, 'run', side_effect=produce):
            with self.assertRaisesRegex(ValueError, 'refusing to alter transcript words'):
                recording.prepare_chapter(1, self.source, self.output, self.runtime, recording.Processes())
        self.assertEqual(before, {name: (self.folder / name).read_bytes() for name in before})
        evidence = list(self.folder.glob('whisper.rejected-*.json'))
        self.assertEqual(len(evidence), 1)
        self.assertEqual(evidence[0].read_bytes(), raw)

    def test_repaired_cache_requires_exact_original_evidence_and_unmodified_words(self):
        raw = self.fragmented_json()
        transcript = self.folder / 'whisper.json'
        transcript.write_bytes(raw)
        data, repair = recording.prepare_transcription(transcript, .5)
        self.meta.update(repair)
        self.meta['transcription_sha256'] = recording.digest(transcript)
        self.write_meta()
        self.assertIsNotNone(self.cache())
        evidence = self.folder / 'whisper.raw.json'
        evidence.write_bytes(raw + b' ')
        self.assertIsNone(self.cache())
        evidence.write_bytes(raw)
        data['transcription'][0]['text'] = 'another word'
        transcript.write_text(json.dumps(data))
        self.meta['transcription_sha256'] = recording.digest(transcript)
        self.write_meta()
        self.assertIsNone(self.cache())


if __name__ == '__main__':
    unittest.main()
