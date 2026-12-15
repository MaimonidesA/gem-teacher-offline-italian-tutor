import io
import json
import os
import unittest
import urllib.error
from contextlib import ExitStack
from copy import deepcopy
from unittest.mock import patch

from teacher import config, engine, story


def failure(message="llama-server process has terminated: CUDA error: out of memory", code=500):
    body = io.BytesIO(json.dumps({"error": message}).encode())
    return urllib.error.HTTPError("http://localhost/api/chat", code, "Ollama", {}, body)


class StoryModelFallbackTest(unittest.TestCase):
    def setUp(self):
        self.payload = {"model": "teacher", "stream": False, "think": False,
                        "options": {"num_ctx": 4096, "num_predict": 600, "temperature": .1},
                        "format": {"type": "object"}, "keep_alive": "15m",
                        "messages": [{"role": "user", "content": "Listen", "images": ["AQI="]}]}
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.dict(engine._STORY_CPU_UNTIL, {}, clear=True))
        stack.enter_context(patch.dict(os.environ, {}, clear=True))
        stack.enter_context(patch.object(os, "cpu_count", return_value=8))
        self.clock = stack.enter_context(patch.object(engine.time, "monotonic", return_value=100))
        self.opener = stack.enter_context(patch.object(engine.OPENER, "open"))

    def sent(self):
        return [json.loads(call.args[0].data) for call in self.opener.call_args_list]

    def test_same_schema_recording_and_context_within_original_timeout(self):
        original = deepcopy(self.payload)
        self.clock.side_effect = [100, 103, 116]
        self.opener.side_effect = [failure(), io.BytesIO(b'{"done":true}')]
        self.assertEqual(engine.story_query(self.payload, timeout=60), {"done": True})
        first, retry = self.sent()
        self.assertEqual(self.payload, original)
        self.assertEqual(first, original)
        self.assertEqual(retry, {**original, "options": {**original["options"], "num_gpu": 0, "num_thread": 4}})
        self.assertEqual([call.kwargs["timeout"] for call in self.opener.call_args_list], [60, 57])

    def test_story_translation_recovers_from_runner_crash_and_respects_container_limit(self):
        os.environ["PARLIAMO_NUM_THREADS"] = "2"
        result = {"message": {"content": json.dumps({"text": "Bonjour."})}}
        self.opener.side_effect = [failure("llama-server process has terminated: GGML_ASSERT failed"),
                                   io.BytesIO(json.dumps(result).encode())]
        self.assertEqual(story.translate_story("Buongiorno.", "fr", "teacher"), "Bonjour.")
        first, retry = self.sent()
        self.assertNotIn("num_gpu", first["options"])
        self.assertEqual(retry["options"], {**first["options"], "num_gpu": 0, "num_thread": 2})

    def test_cooldown_is_scoped_and_expires_even_after_successful_cpu_calls(self):
        os.environ["PARLIAMO_NUM_THREADS"] = "16"
        self.opener.side_effect = [failure("failed to load model"), *(io.BytesIO(b'{}') for _ in range(6))]
        engine.story_query(self.payload)
        self.clock.return_value += engine._STORY_CPU_TTL - 1
        engine.story_query(self.payload)
        engine.story_query({**self.payload, "model": "different"})
        with patch.object(config, "OLLAMA", "http://different:11434"):
            engine.story_query(self.payload)
        engine.query("/api/chat", self.payload)
        self.clock.return_value += 2
        engine.story_query(self.payload)
        self.assertEqual([body["options"].get("num_gpu") for body in self.sent()],
                         [None, 0, 0, None, None, None, None])
        self.assertEqual(self.sent()[2]["options"]["num_thread"], 4)

    def test_no_retry_for_unrelated_errors_streams_explicit_cpu_or_exhausted_timeout(self):
        for error, overrides, timeout in [
                (failure("invalid response schema"), {}, 60),
                (failure("runner missing", 404), {}, 60),
                (failure(), {"stream": True}, 60),
                (failure(), {"options": {"num_gpu": 0}}, 60),
                (failure(), {}, 0),
                (TimeoutError("timed out"), {}, 60)]:
            with self.subTest(error=error, overrides=overrides, timeout=timeout):
                self.opener.reset_mock()
                self.opener.side_effect = error
                with self.assertRaises(type(error)):
                    engine.story_query({**self.payload, **overrides}, timeout=timeout)
                self.assertEqual(self.opener.call_count, 1)

    def test_failed_cpu_retry_is_terminal_and_does_not_replace_the_default(self):
        self.opener.side_effect = [failure(), failure(), io.BytesIO(b'{}')]
        with self.assertRaises(urllib.error.HTTPError):
            engine.story_query(self.payload)
        self.assertEqual(self.opener.call_count, 2)
        engine.story_query(self.payload)
        self.assertEqual(self.sent()[-1], self.payload)

    def test_cpu_timeout_during_cooldown_restores_default_for_next_request(self):
        self.opener.side_effect = [failure(), io.BytesIO(b'{}'), TimeoutError(), io.BytesIO(b'{}')]
        engine.story_query(self.payload)
        with self.assertRaises(TimeoutError):
            engine.story_query(self.payload)
        engine.story_query(self.payload)
        self.assertEqual([body["options"].get("num_gpu") for body in self.sent()], [None, 0, 0, None])
