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

SPEECH_CACHE_BYTES = 150 * 1024 * 1024


def prune_cache(folder, keep):
    """Bound regenerable audio with one stat per entry; books live elsewhere."""
    files, total = [], 0
    with os.scandir(folder) as entries:
        for entry in entries:
            if entry.name.startswith('.') or not entry.name.endswith('.wav'):
                continue
            try:
                if not entry.is_file():
                    continue
                stat = entry.stat()
            except FileNotFoundError:
                continue  # Another process may be pruning the same cache.
            files.append((stat.st_mtime, Path(entry.path), stat.st_size))
            total += stat.st_size
    if total <= SPEECH_CACHE_BYTES:
        return
    for _, path, size in sorted(files, key=lambda item: item[0]):
        if total <= SPEECH_CACHE_BYTES:
            break
        if path != keep:
            path.unlink(missing_ok=True)
            total -= size


def voice_for(language, teacher):
    if language == "it" and teacher in ("nicola", "cast"):
        folder = config.RUNTIME / "voices/nicola"
        if teacher == "cast" and not (folder / "if_sara.bin").is_file():
            raise ValueError("Install the Italian dialogue voice with the Nicola update.")
        if all((folder / name).is_file() for name in ("model.onnx", "tokenizer.json", "im_nicola.bin")):
            return folder / "model.onnx", "cast" if teacher == "cast" else None
        raise ValueError("Nicola is not installed.")
    if language == "it" and teacher == "giorgio":
        model = config.RUNTIME / "voices/it-giorgio.onnx"
        if model.is_file() and model.with_suffix(".onnx.json").is_file():
            return model, None
        raise ValueError("Giorgio is not installed.")
    if not isinstance(teacher, str) or teacher not in config.TEACHERS:
        raise ValueError("Professeur inconnu.")
    model, speaker = config.default_voice(language)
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
            with self.process as process:  # Close both worker pipes on shutdown.
                process.terminate()
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
            self.process = None

    @staticmethod
    def cached_path(text, language, rate=1.0, teacher="sofia", *, cache_dir=None, previous_roles=(), dialogue_book=None):
        """Return the exact cache path without generating audio or creating files."""
        model, speaker = voice_for(language, teacher)
        identity = f"{model.name}|{model.stat().st_size}|{model.stat().st_mtime_ns}|{speaker}"
        if language == "fr":
            identity += "|fr-phrasing-v2"
        elif language == "en":
            identity += "|en-phrasing-v1"
        if teacher in ("giorgio", "nicola"):
            # Older recordings joined dialogue without preserving its punctuation.
            identity += f"|{teacher}-phrasing-v1"
        if teacher == "cast":
            identity += f"|dialogue-v1|{model.with_name('if_sara.bin').stat().st_mtime_ns}|{','.join(previous_roles)}"
            if dialogue_book:
                identity += f"|{dialogue_book}|guida-cast-v2"
        digest = hashlib.sha256(f"{language}|{identity}|{float(rate)}|{text}".encode()).hexdigest()
        return (Path(cache_dir) if cache_dir is not None else config.DATA / "speech") / f"{digest}.wav"

    def synthesize(self, text, language, rate=1.0, teacher="sofia", *, cache_dir=None, on_timing=None,
                   previous_roles=(), dialogue_book=None):
        """Speak locally, optionally retaining audio outside the evictable cache.

        Story Time uses a durable directory for prepared book recordings. The
        filename still identifies the exact text, voice version and speed.
        """
        output = self.cached_path(text, language, rate, teacher, cache_dir=cache_dir,
                                  previous_roles=previous_roles, dialogue_book=dialogue_book)
        # Durable WAVs are published atomically and never evicted. A prepared
        # page can play immediately while the worker is generating another.
        if cache_dir is not None and output.is_file():
            return output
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
                if teacher == 'cast':
                    speaker = {'previous_roles': previous_roles, 'book_id': dialogue_book}
                words = self._synthesize_file(text, model, speaker, rate, temporary)
                if words and on_timing:
                    on_timing(temporary, text, words)
                try:
                    os.link(temporary, output)
                except FileExistsError:
                    pass  # Keep the first published recording and its word timings.
            finally:
                temporary.unlink(missing_ok=True)
            if cache_dir is None:
                # Ordinary conversation audio is regenerable; prepared books
                # live separately and must survive this eviction policy.
                prune_cache(output.parent, output)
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
        result = self._line(120 if model.parent.name == "nicola" else 30)
        if not result.get("ok"):
            raise ValueError(result.get("error", "La synthèse vocale a échoué."))
        return result.get("words")

def whisper_threads():
    """Share the same bounded CPU budget for listening and word alignment."""
    try:
        threads = int(os.environ.get("PARLIAMO_WHISPER_THREADS", "4"))
    except ValueError as exc:
        raise ValueError("PARLIAMO_WHISPER_THREADS doit être un entier de 1 à 32.") from exc
    if not 1 <= threads <= 32:
        raise ValueError("PARLIAMO_WHISPER_THREADS doit être un entier de 1 à 32.")
    return threads


def transcribe(audio, language):
    binary = config.RUNTIME / "whisper/bin/whisper-cli"
    model = config.RUNTIME / "whisper/ggml-small.bin"
    if not binary.exists() or not model.exists():
        raise ValueError("Whisper n’est pas installé. Utilisez l’audio natif ou lancez le bootstrap.")
    threads = whisper_threads()
    with tempfile.TemporaryDirectory(prefix="parliamo-") as folder:
        from pathlib import Path
        wav = Path(folder) / "input.wav"
        wav.write_bytes(audio)
        env = dict(os.environ, LD_LIBRARY_PATH=str(config.RUNTIME / "whisper/lib"))
        result = subprocess.run([str(binary), "-m", str(model), "-f", str(wav), "-l", "auto", "-nt", "-np", "-t", str(threads)],
                                env=env, capture_output=True, text=True, timeout=90)
        if result.returncode:
            raise ValueError("Whisper n’a pas pu transcrire cet enregistrement.")
        text = result.stdout.strip()
        if not text or text in ("[BLANK_AUDIO]", "[Silence]"):
            raise ValueError("Je n’ai pas entendu de phrase. Réessayez un peu plus près du micro.")
        return text
