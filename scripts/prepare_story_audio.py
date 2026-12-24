#!/usr/bin/env python3
"""Prepare durable Story Time narration and word timings using installed local models.

No downloads or external services. Safe to rerun: prepared audio/timings are reused.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
import os
from multiprocessing.util import Finalize
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from teacher import config, hpmor
from teacher.profiles import Profiles
from teacher.speech import Speech
from teacher.store import Store
from teacher.story import BOOK_ID, BOOKS, NARRATED_BOOKS, StoryLibrary
from teacher.story_audio import StoryAudio, dialogue_options, narration_settings

_speech = None


def prepare_section(job):
    global _speech
    if _speech is None:
        os.environ['PARLIAMO_PIPER_THREADS'] = '2'
        os.environ['OPENBLAS_NUM_THREADS'] = '1'
        _speech = Speech()
        Finalize(None, _speech.close, exitpriority=10)
    store = Store(Path(job['store']))
    # Preserve the preparation snapshot without changing the learner's settings.
    store.settings = lambda: job['settings']
    library = StoryLibrary(store)
    selected_book = job.get('book_id', BOOK_ID)
    chapter = library.chapter(selected_book, job['chapter'])
    if chapter.get('mode') == 'paper':
        raise ValueError('Paper-book lessons have no digital transcript to narrate.')
    section = next(s for s in chapter['sections'] if s['id'] == job['section_id'])
    if hashlib.sha256(section['text'].encode()).hexdigest() != job['text_sha256']:
        raise ValueError('The passage changed during preparation; run the command again.')
    # One profile's personal recording cannot satisfy another's fallback job.
    voice = job.get('voice', 'auto')
    result = StoryAudio(store, library, _speech).speech_for({
        'book_id': selected_book, 'chapter': job['chapter'], 'section_id': job['section_id'], 'voice': voice,
    }, use_imported=False)
    path = config.DATA / 'story/audio' / result['url'].rsplit('/', 1)[-1]
    return {'book_id': selected_book, 'chapter': job['chapter'], 'section_id': job['section_id'],
            'text_sha256': job['text_sha256'], 'teacher': result['narration'],
            'speech_rate': narration_settings(selected_book, job['settings'], voice)[1], 'url': result['url'],
            'audio_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
            'bytes': path.stat().st_size, 'duration': result['duration'],
            'timing': result['timing'], 'coverage': result.get('coverage', 0),
            'timed_words': len(result.get('words', []))}


def jobs_for(profiles, ids, book=BOOK_ID, voice='auto'):
    jobs = {}
    speech = Speech()
    for pid in ids:
        _, store = profiles.resolve(pid)
        prefs, library = store.settings(), StoryLibrary(store)
        narrator, rate = narration_settings(book, prefs, voice)
        selected = next((item for item in library.catalog()['books'] if item['id'] == book), None)
        if not selected:
            continue
        for chapter in selected['chapters']:
            if not chapter['ready']:
                continue
            resolved = library.chapter(book, chapter['number'])
            if resolved.get('mode') == 'paper':
                continue
            for section in resolved['sections']:
                # Identical editions/settings across profiles share one recording.
                path = speech.cached_path(section['text'], 'it', rate,
                                          teacher=narrator, cache_dir=config.DATA / 'story/audio',
                                          **dialogue_options(resolved, section, narrator))
                jobs.setdefault(path.name, {'book_id': book, 'voice': voice, 'store': str(store.path), 'settings': prefs,
                    'chapter': chapter['number'], 'section_id': section['id'],
                    'text_sha256': hashlib.sha256(section['text'].encode()).hexdigest()})
    return jobs


def readiness(profiles, ids, book=BOOK_ID, voice='auto'):
    result = {}
    for pid in ids:
        _, store = profiles.resolve(pid)
        result[pid] = StoryAudio(store, StoryLibrary(store), Speech()).readiness(book, voice)
    return result


def report_path(book, voice='auto'):
    suffix = '' if book == BOOK_ID else '-' + book
    if voice != 'auto':
        suffix += '-' + voice
    return config.DATA / 'story' / f'offline-preparation{suffix}.json'


def write_report(report):
    destination = report_path(report['book'], report.get('voice', 'auto'))
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix('.tmp')
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    temporary.replace(destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--book', choices=(*BOOKS, 'hpmor'), default=BOOK_ID,
                        help='One book ID, or hpmor for all six volumes (default: little-prince)')
    parser.add_argument('--voice', choices=('auto', 'nicola', 'giorgio', 'cast'), default='auto',
                        help='Prepare a specific installed story narrator without changing the selected teacher')
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument('--all-profiles', action='store_true', help='Prepare each existing learner’s edition and selected teacher')
    selection.add_argument('--profile', action='append', help='Profile ID; repeat for several learners (default: default)')
    parser.add_argument('--workers', type=int, choices=range(1, 5), default=2, help='Local CPU preparation processes (default: 2)')
    parser.add_argument('--verify-only', action='store_true', help='Check stored narration/timings without synthesizing audio')
    args = parser.parse_args()
    books = tuple(hpmor.VOLUMES) if args.book == 'hpmor' else (args.book,)
    if args.voice != 'auto' and args.book not in (*NARRATED_BOOKS, 'hpmor'):
        parser.error('Choose a digital Guida or HPMOR volume for a named narrator.')
    profiles = Profiles(Store())
    ids = [p['id'] for p in profiles.list()] if args.all_profiles else args.profile or ['default']
    if args.book == 'hpmor':
        installed = {b['id'] for b in StoryLibrary(profiles.resolve(ids[0])[1]).catalog()['books']}
        if not set(books) <= installed:
            parser.error('Install all six volumes first with scripts/install_hpmor.py.')
    results = []
    for book in books:
        result = prepare_book(profiles, ids, book, args.voice, args.verify_only, args.workers)
        results.append(result)
        if not result and not args.verify_only and (book in NARRATED_BOOKS or book == BOOK_ID):
            # The phone library only exports the installed edition. Profile
            # overrides stay on this computer even after a preparation run.
            from scripts.prepare_reader_audio import prepare
            prepare(book)
    return max(results)


def prepare_book(profiles, ids, book, voice, verify_only, workers):
    if verify_only:
        status = readiness(profiles, ids, book, voice)
        print(json.dumps(status, ensure_ascii=False, indent=2))
        return 0 if all(value['ready'] for value in status.values()) else 1
    jobs = jobs_for(profiles, ids, book, voice)
    if not jobs:
        raise ValueError('No digital reading sections are available. Paper-book lessons use your physical copy.')
    report = {'book': book, 'voice': voice, 'started': datetime.now(timezone.utc).isoformat(),
              'expected': len(jobs), 'recordings': {}, 'errors': {}, 'complete': False}
    write_report(report)
    print(f'Preparing {len(jobs)} recordings for {len(ids)} profile(s), using local CPU models. Slow playback shares these recordings.', flush=True)
    with ProcessPoolExecutor(max_workers=min(workers, len(jobs))) as pool:
        pending = {pool.submit(prepare_section, job): key for key, job in jobs.items()}
        for future in as_completed(pending):
            key = pending[future]
            try:
                item = future.result()
                report['recordings'][key] = item
                print(f"{len(report['recordings']) + len(report['errors'])}/{len(jobs)} {item['teacher']} {item['section_id']}: "
                      f"{item['timing']} ({item['coverage']:.0%} word coverage)", flush=True)
            except Exception as exc:
                report['errors'][key] = str(exc)
                print(f'Failed {key}: {exc}', file=sys.stderr, flush=True)
            # WAVs and timings are saved immediately. Avoid rewriting an
            # increasingly large manifest for each of thousands of pages.
            if (len(report['recordings']) + len(report['errors'])) % 25 == 0:
                write_report(report)
    report['profiles'] = readiness(profiles, ids, book, voice)
    report['complete'] = not report['errors'] and all(s['ready'] for s in report['profiles'].values())
    report['finished'] = datetime.now(timezone.utc).isoformat()
    write_report(report)
    print(json.dumps({'complete': report['complete'], 'profiles': report['profiles'],
                      'bytes': sum(x['bytes'] for x in report['recordings'].values()),
                      'report': str(report_path(book, voice))}, indent=2), flush=True)
    return 0 if report['complete'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
