import hashlib
import json
import os
import select
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from . import config


def voice_for(language, teacher):
    if not isinstance(teacher, str) or teacher not in config.TEACHERS:
        raise ValueError("Professeur inconnu.")
    model, speaker = config.VOICES[language]
    if language == "it":
        model, speaker = config.TEACHERS[teacher]["voice"], None
    if not model.is_file():
        raise ValueError("Voix absente. Installez les voix locales depuis les instructions du projet.")
    return model, speaker


class Speech:
    def __init__(self):
        self.process = None
        self.lock = threading.Lock()

    def _line(self, timeout):
        if not select.select([self.process.stdout], [], [], timeout)[0]:
            self.close()
            raise ValueError("La voix locale a mis trop de temps à répondre.")
        line = self.process.stdout.readline()
        if not line:
            self.close()
            raise ValueError("La voix locale n’a pas démarré. Lancez le diagnostic.")
        return json.loads(line)

    def close(self):
        if self.process:
            self.process.terminate()
            try:
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
            self.process = None

    @staticmethod
    def cached_path(text, language, rate=1.0, teacher="sofia", *, cache_dir=None):
        """Return the exact cache path without generating audio or creating files."""
        model, speaker = voice_for(language, teacher)
        identity = f"{model.name}|{model.stat().st_size}|{model.stat().st_mtime_ns}|{speaker}"
        digest = hashlib.sha256(f"{language}|{identity}|{float(rate)}|{text}".encode()).hexdigest()
        return (Path(cache_dir) if cache_dir is not None else config.DATA / "speech") / f"{digest}.wav"

    def synthesize(self, text, language, rate=1.0, teacher="sofia", *, cache_dir=None):
        """Speak locally, optionally retaining audio outside the evictable cache.

        Story Time uses a durable directory for prepared book recordings. The
        filename still identifies the exact text, voice version and speed.
        """
        output = self.cached_path(text, language, rate, teacher, cache_dir=cache_dir)
        ordinary = config.DATA / "speech" / output.name
        with self.lock:
            if output.exists():
                return output
            output.parent.mkdir(parents=True, exist_ok=True)
            # A private filename keeps interrupted writes out of the playback
            # namespace, including when a preparation command and server run
            # together. Publish only complete files and retain the first writer
            # so concurrent requests cannot change bytes already being aligned.
            handle, filename = tempfile.mkstemp(prefix=".speech-", suffix=".wav", dir=output.parent)
            os.close(handle)
            temporary = Path(filename)
            try:
                if cache_dir is not None and ordinary.is_file():
                    try:
                        shutil.copyfile(ordinary, temporary)
                        try:
                            os.link(temporary, output)
                        except FileExistsError:
                            pass  # Another writer already published complete audio.
                        return output
                    except FileNotFoundError:
                        pass  # The regenerable cache may have been evicted.
                model, speaker = voice_for(language, teacher)
                self._synthesize_file(text, model, speaker, rate, temporary)
                try:
                    os.link(temporary, output)
                except FileExistsError:
                    pass  # Keep the first published recording and its word timings.
            finally:
                temporary.unlink(missing_ok=True)
            if cache_dir is None:
                # Ordinary conversation audio is regenerable; prepared books
                # live separately and must survive this eviction policy.
                files = sorted((p for p in output.parent.glob("*.wav") if not p.name.startswith('.')),
                               key=lambda p: p.stat().st_mtime)
                total = sum(p.stat().st_size for p in files)
                for path in files:
                    if total <= 150 * 1024 * 1024:
                        break
                    if path != output:
                        total -= path.stat().st_size
                        path.unlink(missing_ok=True)
        return output

    def _synthesize_file(self, text, model, speaker, rate, output):
        """Caller holds the worker lock; output is an unpublished temporary WAV."""
        if self.process is None or self.process.poll() is not None:
            env = dict(os.environ, PYTHONPATH=str(config.RUNTIME / "piper"), OMP_NUM_THREADS="2")
            log = open(config.DATA / "piper.log", "a")
            try:
                self.process = subprocess.Popen([sys.executable, "-u", str(config.ROOT / "teacher/piper_worker.py")],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, env=env, text=True, bufsize=1)
            finally:
                log.close()
            self._line(20)
        self.process.stdin.write(json.dumps({"model": str(model), "speaker": speaker, "text": text,
                                            "rate": rate, "output": str(output)}) + "\n")
        self.process.stdin.flush()
        result = self._line(30)
        if not result.get("ok"):
            raise ValueError(result.get("error", "La synthèse vocale a échoué."))

def transcribe(audio, language):
    binary = config.RUNTIME / "whisper/bin/whisper-cli"
    model = config.RUNTIME / "whisper/ggml-small.bin"
    if not binary.exists() or not model.exists():
        raise ValueError("Whisper n’est pas installé. Utilisez l’audio natif ou lancez le bootstrap.")
    with tempfile.TemporaryDirectory(prefix="parliamo-") as folder:
        from pathlib import Path
        wav = Path(folder) / "input.wav"
        wav.write_bytes(audio)
        env = dict(os.environ, LD_LIBRARY_PATH=str(config.RUNTIME / "whisper/lib"))
        result = subprocess.run([str(binary), "-m", str(model), "-f", str(wav), "-l", "auto", "-nt", "-np", "-t", "4"],
                                env=env, capture_output=True, text=True, timeout=90)
        if result.returncode:
            raise ValueError("Whisper n’a pas pu transcrire cet enregistrement.")
        text = result.stdout.strip()
        if not text or text in ("[BLANK_AUDIO]", "[Silence]"):
            raise ValueError("Je n’ai pas entendu de phrase. Réessayez un peu plus près du micro.")
        return text
