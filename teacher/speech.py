"""The voice of the teacher, spoken by Piper on this computer, and the recordings of the learner."""
import base64
import binascii
import hashlib
import io
import json
import os
from pathlib import Path
import re
import select
import subprocess
import sys
import threading
import wave
from . import config
from .engine import Problem

VOICES = {"it": {"sofia": "it", "serena": "it-serena"}, "fr": "fr-siwis", "en": "en-cori"}
CACHE = 150 * 2 ** 20


def voice(language, teacher="sofia"):
    name = VOICES[language]
    return config.RUNTIME / "voices" / ((name if isinstance(name, str) else name[teacher]) + ".onnx")


def pieces(text, language, quoted):
    """[(language, words)…]: what stands between « and » belongs to the voice of the `quoted` language."""
    parts = re.split("[«»]", text) if quoted else [text]
    return [(quoted if i % 2 else language, part.strip()) for i, part in enumerate(parts) if re.search(r"\w", part)]


class Speech:
    def __init__(self):
        self.process = None
        self.lock = threading.Lock()
        self.folder = config.DATA / "speech"

    def say(self, text, language, teacher="sofia", rate=1., quoted=None):
        """A WAV file of these words. The same words are only spoken once."""
        parts = [(voice(spoken, teacher), words) for spoken, words in pieces(text, language, quoted)]
        if not parts:
            raise Problem("badRequest")
        if not all(path.is_file() for path, _ in parts):
            raise Problem("noVoice")
        identity = json.dumps([3, rate, [(path.name, path.stat().st_mtime_ns, words) for path, words in parts]])
        file = self.folder / (hashlib.sha256(identity.encode()).hexdigest() + ".wav")
        with self.lock:
            if not file.is_file():
                self.folder.mkdir(exist_ok=True)
                draft = file.with_suffix(".part")
                self.ask({"parts": [(str(path), words) for path, words in parts], "rate": rate, "output": str(draft)})
                draft.replace(file)
                self.prune()
        return file

    def ask(self, request):
        if not self.process or self.process.poll() is not None:
            with (config.DATA / "voices.log").open("a") as log:
                self.process = subprocess.Popen(
                    [sys.executable, "-u", str(Path(__file__).with_name("voices.py"))], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True,
                    env={**os.environ, "PYTHONPATH": str(config.RUNTIME / "piper"), "OMP_NUM_THREADS": "2", "VOICE_THREADS": str(config.VOICE_THREADS)})
            self.answer(20)
        self.process.stdin.write(json.dumps(request) + "\n")
        self.process.stdin.flush()
        return self.answer(30)

    def answer(self, timeout):
        line = self.process.stdout.readline() if select.select([self.process.stdout], [], [], timeout)[0] else ""
        if not line:
            self.close()
        if not line or "error" in json.loads(line):
            raise Problem("noVoice")

    def prune(self):
        """Forget the oldest sentences once there are too many."""
        files = sorted(self.folder.glob("*.wav"), key=lambda file: file.stat().st_mtime, reverse=True)
        total = 0
        for file in files:
            total += file.stat().st_size
            if total > CACHE:
                file.unlink()

    def close(self):
        if self.process:
            with self.process as process:
                process.kill()
            self.process = None


def recording(encoded):
    """The learner's voice as sent by the page, checked: WAV, mono, 16 kHz, half a minute at most."""
    try:
        audio = base64.b64decode(encoded, validate=True)
        with wave.open(io.BytesIO(audio)) as wav:
            if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, 16000) or not 3200 <= wav.getnframes() <= 480000:
                raise Problem("badRequest")
    except (wave.Error, EOFError, TypeError, binascii.Error) as error:
        raise Problem("badRequest") from error
    return audio
