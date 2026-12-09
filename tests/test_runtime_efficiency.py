import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import wave

from teacher import config, engine, piper_worker, speech, story_audio


class ModelMetadataTest(unittest.TestCase):
    def setUp(self):
        engine._MODEL_INFO_CACHE.clear()

    def tearDown(self):
        engine._MODEL_INFO_CACHE.clear()

    def test_cached_metadata_still_checks_removal_replacement_and_cloud_models(self):
        installed = [{"name": "teacher:latest", "digest": "first"}]
        metadata = {"capabilities": ["completion"]}

        def query(path, payload=None):
            return {"models": installed} if path == "/api/tags" else metadata

        with patch.object(engine, "query", side_effect=query) as request:
            first = engine.model_info("teacher:latest")
            first["capabilities"].append("audio")
            self.assertEqual(engine.model_info("teacher:latest")["capabilities"], ["completion"])
            self.assertEqual([call.args[0] for call in request.call_args_list],
                             ["/api/tags", "/api/show", "/api/tags"])
            installed[0]["digest"] = "replacement"
            metadata = {"capabilities": ["completion", "audio"]}
            self.assertIn("audio", engine.model_info("teacher:latest")["capabilities"])
            installed[0]["remote_host"] = "https://example.invalid"
            with self.assertRaises(ValueError):
                engine.model_info("teacher:latest")
            installed.clear()
            with self.assertRaises(ValueError):
                engine.model_info("teacher:latest")
            self.assertEqual(sum(call.args[0] == "/api/show" for call in request.call_args_list), 2)

    def test_expiry_daemon_changes_and_missing_digest_refresh_metadata(self):
        installed = [{"name": "teacher:latest", "digest": "same"}]
        with patch.object(engine, "query", return_value={"capabilities": ["completion"]}) as request:
            with patch.object(engine.time, "monotonic", return_value=0):
                engine.model_info("teacher:latest", installed=installed)
            with patch.object(engine.time, "monotonic", return_value=5):
                engine.model_info("teacher:latest", installed=installed)
                self.assertEqual(request.call_count, 1)
                with patch.object(config, "OLLAMA", "http://different-daemon:11434"):
                    engine.model_info("teacher:latest", installed=installed)
            with patch.object(engine.time, "monotonic", return_value=31):
                engine.model_info("teacher:latest", installed=installed)
            del installed[0]["digest"]
            engine.model_info("teacher:latest", installed=installed)
            engine.model_info("teacher:latest", installed=installed)
            self.assertEqual(request.call_count, 5)

    def test_remote_show_is_never_cached_or_accepted(self):
        installed = [{"name": "innocent-name", "digest": "local-looking"}]
        with patch.object(engine, "query", return_value={"remote_model": "remote"}) as request:
            for _ in range(2):
                with self.assertRaises(ValueError):
                    engine.model_info("innocent-name", installed=installed)
            self.assertEqual(request.call_count, 2)

    def test_runtime_limits_only_override_generation_without_mutating_payload(self):
        payload = {"model": "teacher", "options": {"temperature": .2}, "keep_alive": "15m"}
        with patch.dict(os.environ, {"PARLIAMO_NUM_THREADS": "4", "PARLIAMO_KEEP_ALIVE": "5m"}, clear=True), \
                patch.object(engine.OPENER, "open") as open_request:
            engine.request("/api/chat", payload)
            sent = json.loads(open_request.call_args.args[0].data)
            self.assertEqual(sent["options"], {"temperature": .2, "num_thread": 4})
            self.assertEqual(sent["keep_alive"], "5m")
            engine.request("/api/show", payload)
            self.assertEqual(json.loads(open_request.call_args.args[0].data), payload)
        self.assertEqual(payload, {"model": "teacher", "options": {"temperature": .2}, "keep_alive": "15m"})
        with patch.dict(os.environ, {}, clear=True), patch.object(engine.OPENER, "open") as open_request:
            engine.request("/api/generate", payload)
            self.assertEqual(json.loads(open_request.call_args.args[0].data), payload)
        with patch.dict(os.environ, {"PARLIAMO_NUM_THREADS": "0"}, clear=True):
            with self.assertRaises(ValueError):
                engine.request("/api/chat", payload)


class SpeechResourcesTest(unittest.TestCase):
    def test_alignment_uses_the_same_cpu_budget_and_reuses_saved_timings(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "whisper/bin").mkdir(parents=True)
            (root / "whisper/bin/whisper-cli").touch()
            (root / "whisper/ggml-small.bin").touch()
            audio = root / "input.wav"
            with wave.open(str(audio), "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(16000)
                wav.writeframes(b"\0\0" * 16000)
            temporary_outputs = []

            def execute(command, **kwargs):
                if command[0] == "ffmpeg":
                    Path(command[-1]).write_bytes(audio.read_bytes())
                else:
                    self.assertEqual(command[-2:], ["-t", "2"])
                    output = Path(command[command.index("-of") + 1]).with_suffix(".json")
                    output.write_text(json.dumps({"transcription": [
                        {"text": "Ciao", "offsets": {"from": 0, "to": 400}},
                        {"text": "amico.", "offsets": {"from": 400, "to": 900}},
                    ]}))
                    temporary_outputs.append(output)
                return Mock(returncode=0)

            with patch.object(config, "RUNTIME", root), patch.object(config, "DATA", root), \
                    patch.dict(os.environ, {"PARLIAMO_WHISPER_THREADS": "2"}), \
                    patch.object(story_audio.shutil, "which", return_value="ffmpeg"), \
                    patch.object(story_audio.subprocess, "run", side_effect=execute) as run:
                timings = story_audio.align(audio, "Ciao amico.")
                self.assertEqual(timings["timing"], "aligned")
                self.assertEqual([word["index"] for word in timings["words"]], [0, 1])
                self.assertEqual(story_audio.align(audio, "Ciao amico."), timings)
                self.assertEqual(run.call_count, 2)
            self.assertTrue(all(not path.exists() for path in temporary_outputs))

    def test_transcription_honors_cpu_budget_and_cleans_temporary_audio(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = Path(folder)
            (runtime / "whisper/bin").mkdir(parents=True)
            (runtime / "whisper/bin/whisper-cli").touch()
            (runtime / "whisper/ggml-small.bin").touch()
            inputs = []

            def transcribe(command, **kwargs):
                path = Path(command[command.index("-f") + 1])
                self.assertEqual(path.read_bytes(), b"temporary microphone audio")
                inputs.append(path)
                return Mock(returncode=0, stdout="Una frase.")

            with patch.object(config, "RUNTIME", runtime), patch.object(speech.subprocess, "run", side_effect=transcribe) as run:
                with patch.dict(os.environ, {"PARLIAMO_WHISPER_THREADS": "2"}, clear=True):
                    self.assertEqual(speech.transcribe(b"temporary microphone audio", "it"), "Una frase.")
                    self.assertEqual(run.call_args.args[0][-2:], ["-t", "2"])
                with patch.dict(os.environ, {}, clear=True):
                    speech.transcribe(b"temporary microphone audio", "it")
                    self.assertEqual(run.call_args.args[0][-2:], ["-t", "4"])
                with patch.dict(os.environ, {"PARLIAMO_WHISPER_THREADS": "33"}, clear=True):
                    with self.assertRaises(ValueError):
                        speech.transcribe(b"temporary microphone audio", "it")
                self.assertEqual(run.call_count, 2)
            self.assertTrue(all(not path.exists() for path in inputs))

    def test_cache_pruning_keeps_new_audio_and_non_cache_files(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            for name in ("old.wav", "new.wav", "keep.wav", ".speech-pending.wav", "notes.txt"):
                (folder / name).write_bytes(b"1234")
            os.utime(folder / "old.wav", (1, 1))
            os.utime(folder / "new.wav", (2, 2))
            # Even an old current recording must survive cleanup.
            os.utime(folder / "keep.wav", (0, 0))
            (folder / "directory.wav").mkdir()
            with patch.object(speech, "SPEECH_CACHE_BYTES", 8):
                speech.prune_cache(folder, folder / "keep.wav")
            self.assertFalse((folder / "old.wav").exists())
            self.assertTrue(all((folder / name).exists() for name in
                                ("new.wav", "keep.wav", ".speech-pending.wav", "notes.txt", "directory.wav")))

    def test_cache_scan_tolerates_a_file_removed_by_another_process(self):
        missing = Mock(name="removed-entry")
        missing.name = "removed.wav"
        missing.is_file.return_value = True
        missing.stat.side_effect = FileNotFoundError
        scanner = Mock()
        scanner.__enter__ = Mock(return_value=iter([missing]))
        scanner.__exit__ = Mock(return_value=False)
        with patch.object(speech.os, "scandir", return_value=scanner):
            speech.prune_cache(Path("unused"), Path("unused/current.wav"))

    def test_voice_threads_are_bounded_on_small_and_large_machines(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(piper_worker.os, "cpu_count", return_value=24):
            self.assertEqual(piper_worker.thread_count(), 2)
        with patch.dict(os.environ, {"PARLIAMO_PIPER_THREADS": "8"}, clear=True):
            with patch.object(piper_worker.os, "cpu_count", return_value=1):
                self.assertEqual(piper_worker.thread_count(), 1)
            with patch.object(piper_worker.os, "cpu_count", return_value=24):
                self.assertEqual(piper_worker.thread_count(), 8)


if __name__ == "__main__":
    unittest.main()
