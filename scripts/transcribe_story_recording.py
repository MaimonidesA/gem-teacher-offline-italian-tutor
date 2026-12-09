#!/usr/bin/env python3
"""Decode and transcribe 27 local Italian audiobook chapters without activating an edition.

Input: chapter01.mp3 through chapter27.mp3 in one directory.
Output: chapterNN/audio.wav, full Whisper word JSON, hash metadata, and
raw-preparation.json. Malformed UTF-8 token fragments are explicitly repaired
with the original bytes retained in whisper.raw.json; transcript words are
never repaired. Existing verified chapters are reused on restart.
Requires the installed local Whisper small model and ffmpeg; no downloads.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from teacher import config

VERSION = 'story-recording-raw-1'
LEGACY_VERSION = 'digrande-raw-1'
DECODE_TIMEOUT = 300
TRANSCRIBE_TIMEOUT = 1800
TOKEN_REPAIR = 'whisper-token-utf8-fragments-v1'


def digest(path):
    value = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            value.update(chunk)
    return value.hexdigest()


def location(path):
    path = Path(path).resolve()
    return str(path.relative_to(config.ROOT)) if path.is_relative_to(config.ROOT) else str(path)


def atomic_json(path, value):
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=path.parent, prefix='.' + path.name,
                                     suffix='.tmp', delete=False) as handle:
        temporary = Path(handle.name)
        try:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write('\n')
            handle.flush()
            os.fsync(handle.fileno())
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def audio_duration(path):
    with wave.open(str(path), 'rb') as audio:
        if (audio.getnchannels(), audio.getframerate(), audio.getsampwidth(), audio.getcomptype()) != (1, 16000, 2, 'NONE'):
            raise ValueError('Decoded audio must be mono, 16 kHz, 16-bit PCM.')
        frames = audio.getnframes()
        if frames <= 0:
            raise ValueError('Decoded audio is empty.')
        remaining = frames * 2
        while remaining:
            data = audio.readframes(min(remaining // 2, 16000 * 30))
            if not data or len(data) % 2:
                raise ValueError('Decoded audio is truncated.')
            remaining -= len(data)
        return frames / 16000


def surrogate_strings(value, trail=()):
    if isinstance(value, str):
        if any(0xd800 <= ord(character) <= 0xdfff for character in value):
            yield trail, value
    elif isinstance(value, dict):
        for key, child in value.items():
            if any(0xd800 <= ord(character) <= 0xdfff for character in key):
                raise ValueError('Invalid UTF-8 in a Whisper JSON key.')
            yield from surrogate_strings(child, (*trail, key))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from surrogate_strings(child, (*trail, index))


def repair_token_fragments(raw):
    """Repair only byte fragments in token text, never the displayed transcript.

    Whisper -ojf can emit one UTF-8 character as separate BPE token bytes (for
    example c3 and 88 for È), despite correctly encoding its segment text.
    Retain exact token bytes and use an explicit replacement glyph for display.
    """
    data = json.loads(raw.decode('utf-8', errors='surrogateescape'))
    repairs = []
    for trail, value in list(surrogate_strings(data)):
        if (len(trail) != 5 or trail[0] != 'transcription' or type(trail[1]) is not int
                or trail[2] != 'tokens' or type(trail[3]) is not int or trail[4] != 'text'):
            raise ValueError('Invalid UTF-8 outside Whisper token text; refusing to alter transcript words.')
        try:
            original = value.encode('utf-8', errors='surrogateescape')
        except UnicodeEncodeError as error:
            raise ValueError('Unsupported Unicode escape in Whisper token text.') from error
        token = data['transcription'][trail[1]]['tokens'][trail[3]]
        if 'raw_utf8_hex' in token:
            raise ValueError('Raw Whisper token already contains repair metadata.')
        token['raw_utf8_hex'] = original.hex()
        token['text'] = original.decode('utf-8', errors='replace')
        repairs.append({'segment': trail[1], 'token': trail[3], 'id': token.get('id'), 'raw_utf8_hex': original.hex()})
    return data, repairs


def validate_transcription(data, duration):
    if next(surrogate_strings(data), None) is not None:
        raise ValueError('Invalid Unicode in Whisper JSON.')
    segments = data.get('transcription') if isinstance(data, dict) else None
    if not isinstance(segments, list) or not segments:
        raise ValueError('No transcription segments.')
    spoken = False
    for segment in segments:
        if not isinstance(segment, dict) or not isinstance(segment.get('text'), str) or not isinstance(segment.get('tokens'), list):
            raise ValueError('Expected full Whisper JSON including token evidence.')
        offsets = segment.get('offsets')
        if not isinstance(offsets, dict):
            raise ValueError('Missing transcription offsets.')
        start, end = offsets.get('from'), offsets.get('to')
        # Raw Whisper can overshoot the final audio edge within its final 30-second
        # window. Preserve that evidence; the section preparation clips valid spans.
        if (any(type(v) not in (int, float) or not math.isfinite(v) for v in (start, end))
                or not 0 <= start <= end <= (duration + 30) * 1000):
            raise ValueError('Invalid transcription offsets.')
        spoken = spoken or bool(segment['text'].strip())
    if not spoken:
        raise ValueError('Empty transcription.')
    return data


def valid_transcription(path, duration):
    return validate_transcription(json.loads(path.read_text(encoding='utf-8')), duration)


def prepare_transcription(path, duration):
    raw = path.read_bytes()
    try:
        text = raw.decode('utf-8')
    except UnicodeDecodeError:
        original = path.with_name('whisper.raw.json')
        original.write_bytes(raw)
        data, repairs = repair_token_fragments(raw)
        validate_transcription(data, duration)
        if not repairs:
            raise ValueError('Invalid UTF-8 without a supported token fragment repair.')
        atomic_json(path, data)
        return data, {'transcription_repair': {'kind': TOKEN_REPAIR, 'repaired_tokens': len(repairs),
                     'raw_transcription': original.name, 'raw_transcription_sha256': digest(original)},
                     'utf8_token_repairs': repairs, 'segment_text_unchanged': True}
    return validate_transcription(json.loads(text), duration), {}


def valid_repair_evidence(folder, meta, data):
    repair = meta.get('transcription_repair')
    if repair is None:
        return True
    if (not isinstance(repair, dict) or repair.get('kind') != TOKEN_REPAIR
            or repair.get('raw_transcription') != 'whisper.raw.json'
            or type(repair.get('repaired_tokens')) is not int or repair['repaired_tokens'] <= 0
            or meta.get('segment_text_unchanged') is not True):
        return False
    original = folder / 'whisper.raw.json'
    if digest(original) != repair.get('raw_transcription_sha256'):
        return False
    expected, details = repair_token_fragments(original.read_bytes())
    return (expected == data and repair['repaired_tokens'] == len(details)
            and meta.get('utf8_token_repairs') == details)


def cached_chapter(folder, source_hash, number, runtime_hashes):
    """Reuse only complete artifacts whose recorded hashes and structure match."""
    try:
        meta = json.loads((folder / 'raw-metadata.json').read_text(encoding='utf-8'))
        if (not isinstance(meta, dict) or meta.get('version') not in (VERSION, LEGACY_VERSION)
                or meta.get('complete') is not True or meta.get('chapter') != number
                or meta.get('source_sha256') != source_hash or meta.get('language') != 'it'
                or meta.get('max_len') != 1 or meta.get('split_on_word') is not True
                or meta.get('output_json_full') is not True or meta.get('audio') != 'audio.wav'
                or meta.get('transcription') != 'whisper.json'):
            return None
        # Legacy preparation recorded source and both output hashes, but not runtime
        # hashes. Keep those verified artifacts usable without relabeling provenance.
        for key, value in runtime_hashes.items():
            if (meta.get('version') == VERSION or key in meta) and meta.get(key) != value:
                return None
        audio, transcript = folder / 'audio.wav', folder / 'whisper.json'
        if meta.get('audio_sha256') != digest(audio) or meta.get('transcription_sha256') != digest(transcript):
            return None
        duration = audio_duration(audio)
        recorded_duration = meta.get('duration')
        if type(recorded_duration) not in (int, float) or not math.isfinite(recorded_duration) or abs(recorded_duration - duration) > 1 / 16000:
            return None
        data = valid_transcription(transcript, duration)
        return meta if meta.get('segments') == len(data['transcription']) and valid_repair_evidence(folder, meta, data) else None
    except (OSError, ValueError, TypeError, EOFError, wave.Error):
        return None


class Processes:
    """Track only subprocess groups started by this run, including on interruption."""
    def __init__(self):
        self.stopped = threading.Event()
        self.lock = threading.Lock()
        self.children = set()

    def check(self):
        if self.stopped.is_set():
            raise InterruptedError('Preparation interrupted.')

    @staticmethod
    def terminate(process):
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            pass
        # A terminated parent can leave a descendant that ignored SIGTERM.
        # The group belongs exclusively to this Popen(start_new_session=True).
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait(timeout=3)

    def run(self, command, log, *, timeout, env=None):
        with log.open('w') as output:
            with self.lock:
                self.check()
                process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=output, stderr=output,
                                           env=env, start_new_session=True)
                self.children.add(process)
            try:
                try:
                    code = process.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    self.terminate(process)
                    raise
                if code:
                    raise subprocess.CalledProcessError(code, command)
                self.check()
            finally:
                with self.lock:
                    self.children.discard(process)

    def cancel(self):
        self.stopped.set()
        with self.lock:
            children = list(self.children)
        for child in children:
            self.terminate(child)


def prepare_chapter(number, source_directory, output_directory, runtime, processes):
    started = time.monotonic()
    source = source_directory / f'chapter{number:02d}.mp3'
    folder = output_directory / f'chapter{number:02d}'
    processes.check()
    source_hash = digest(source)
    cached = cached_chapter(folder, source_hash, number, runtime['hashes'])
    if cached:
        return cached, True
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.raw-', dir=folder) as temporary:
        staging = Path(temporary)
        audio, transcript = staging / 'audio.wav', staging / 'whisper.json'
        processes.run([runtime['ffmpeg'], '-hide_banner', '-loglevel', 'error', '-nostdin', '-y', '-i', str(source),
                       '-vn', '-ar', '16000', '-ac', '1', '-c:a', 'pcm_s16le', '-f', 'wav', str(audio)],
                      folder / 'ffmpeg.log', timeout=DECODE_TIMEOUT)
        duration = audio_duration(audio)
        processes.run([str(runtime['binary']), '-m', str(runtime['model']), '-f', str(audio), '-l', 'it',
                       '-ml', '1', '-sow', '-ojf', '-of', str(staging / 'whisper'), '-np', '-ng', '-t', '4'],
                      folder / 'whisper.log', env=runtime['env'], timeout=TRANSCRIBE_TIMEOUT)
        try:
            data, repair_metadata = prepare_transcription(transcript, duration)
        except ValueError as error:
            original = staging / 'whisper.raw.json'
            if original.is_file():
                # Unsupported damage remains inspectable after temporary cleanup,
                # without replacing any previous usable transcript or metadata.
                evidence = folder / ('whisper.rejected-' + digest(original) + '.json')
                try:
                    os.link(original, evidence)
                except FileExistsError:
                    pass
                raise ValueError(f'{error} Original bytes retained in {evidence.name}.') from error
            raise
        if digest(source) != source_hash:
            raise ValueError(f'Chapter {number} source changed during transcription. Run again.')
        meta = {'version': VERSION, 'complete': True, 'chapter': number, 'source': location(source),
                'source_sha256': source_hash, 'audio': 'audio.wav', 'audio_sha256': digest(audio), 'duration': duration,
                'transcription': 'whisper.json', 'transcription_sha256': digest(transcript),
                'model': location(runtime['model']), **runtime['hashes'], **repair_metadata, 'language': 'it', 'max_len': 1,
                'split_on_word': True, 'output_json_full': True, 'finished_at': datetime.now(timezone.utc).isoformat(),
                'segments': len(data['transcription']), 'elapsed': round(time.monotonic() - started, 3)}
        processes.check()
        audio.replace(folder / 'audio.wav')
        if repair_metadata:
            (staging / 'whisper.raw.json').replace(folder / 'whisper.raw.json')
        transcript.replace(folder / 'whisper.json')
        # Metadata is the completion marker; a crash between replacements is never
        # mistaken for a valid cache because both final file hashes are checked.
        atomic_json(folder / 'raw-metadata.json', meta)
    return meta, False


def local_runtime():
    binary = config.RUNTIME / 'whisper/bin/whisper-cli'
    model = config.RUNTIME / 'whisper/ggml-small.bin'
    ffmpeg = shutil.which('ffmpeg')
    if not binary.is_file() or not os.access(binary, os.X_OK) or not model.is_file() or not ffmpeg:
        raise ValueError('Install the local Whisper runtime, ggml-small.bin and ffmpeg before preparing recordings.')
    libraries = str(config.RUNTIME / 'whisper/lib')
    if os.environ.get('LD_LIBRARY_PATH'):
        libraries += os.pathsep + os.environ['LD_LIBRARY_PATH']
    return {'binary': binary, 'model': model, 'ffmpeg': ffmpeg,
            'hashes': {'model_sha256': digest(model), 'whisper_binary_sha256': digest(binary)},
            'env': dict(os.environ, LD_LIBRARY_PATH=libraries, OPENBLAS_NUM_THREADS='1')}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input_directory', type=Path, help='Directory containing chapter01.mp3 through chapterNN.mp3')
    parser.add_argument('output_directory', type=Path, help='Edition directory for decoded chapters and raw transcripts')
    parser.add_argument('--workers', type=int, choices=range(1, 5), default=3, help='Concurrent CPU jobs, four Whisper threads each (default: 3)')
    parser.add_argument('--chapters', type=int, default=27, help='Number of chapter recordings, 1–1000 (default: 27)')
    args = parser.parse_args(argv)
    if not 1 <= args.chapters <= 1000:
        parser.error('--chapters must be between 1 and 1000.')
    source, output = args.input_directory.resolve(), args.output_directory.resolve()
    missing = [f'chapter{n:02d}.mp3' for n in range(1, args.chapters + 1) if not (source / f'chapter{n:02d}.mp3').is_file()]
    if missing:
        parser.error('Missing input recordings: ' + ', '.join(missing))
    try:
        runtime = local_runtime()
    except ValueError as error:
        parser.error(str(error))
    output.mkdir(parents=True, exist_ok=True)
    with (output / '.raw-preparation.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.error('Another transcription job is using this output directory.')
        processes = Processes()
        report = {'version': VERSION, 'complete': False, 'chapters_complete': 0, 'errors': [], 'chapters': [],
                  'source': location(source), 'output': location(output), 'workers': args.workers, 'chapter_count': args.chapters,
                  'started_at': datetime.now(timezone.utc).isoformat()}
        atomic_json(output / 'raw-preparation.json', report)
        interrupted = None
        previous_handlers = {}

        def interrupt(signum, _frame):
            nonlocal interrupted
            interrupted = signum
            processes.stopped.set()
            raise KeyboardInterrupt

        for signum in (signal.SIGINT, signal.SIGTERM):
            previous_handlers[signum] = signal.signal(signum, interrupt)
        pool = ThreadPoolExecutor(max_workers=args.workers)
        try:
            futures = {pool.submit(prepare_chapter, n, source, output, runtime, processes): n for n in range(1, args.chapters + 1)}
            for future in as_completed(futures):
                number = futures[future]
                try:
                    meta, reused = future.result()
                    report['chapters'].append(meta)
                    report['chapters'].sort(key=lambda item: item['chapter'])
                    report['chapters_complete'] = len(report['chapters'])
                    print(json.dumps({'chapter': number, 'status': 'reused' if reused else 'complete',
                                      'seconds': meta['duration'], 'segments': meta['segments']}), flush=True)
                except Exception as error:
                    report['errors'].append({'chapter': number, 'error': str(error)})
                    print(json.dumps({'chapter': number, 'status': 'error', 'error': str(error)}), flush=True)
                atomic_json(output / 'raw-preparation.json', report)
        except KeyboardInterrupt:
            interrupted = interrupted or signal.SIGINT
        finally:
            # Finish bounded child cleanup even if another interrupt arrives.
            for signum in previous_handlers:
                signal.signal(signum, signal.SIG_IGN)
            try:
                processes.cancel()
                pool.shutdown(wait=True, cancel_futures=True)
            finally:
                for signum, previous in previous_handlers.items():
                    signal.signal(signum, previous)
            report['complete'] = not interrupted and not report['errors'] and report['chapters_complete'] == args.chapters
            report['interrupted'] = bool(interrupted)
            report['finished_at'] = datetime.now(timezone.utc).isoformat()
            atomic_json(output / 'raw-preparation.json', report)
        print(json.dumps({key: report[key] for key in ('complete', 'chapters_complete', 'interrupted', 'errors')}), flush=True)
        return 128 + interrupted if interrupted else 0 if report['complete'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
