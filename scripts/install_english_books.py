#!/usr/bin/env python3
"""Install the English HPMOR edition for the offline reader, optionally with podcast audio."""
import argparse
from http.client import HTTPException
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from teacher import reader_english


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    audio = parser.add_mutually_exclusive_group()
    audio.add_argument('--episode', action='append', help='Podcast ID, e.g. 1, 2-3 or 6a. Repeat for more episodes.')
    audio.add_argument('--all-audio', action='store_true', help='Download every available episode (about 4 GB).')
    args = parser.parse_args(argv)
    episodes = reader_english.list_episodes()
    ids = [e['id'] for e in episodes] if args.all_audio else args.episode or []
    try:
        for key in ids:
            reader_english.audio_path(key)  # Reject unknown IDs before any downloads.
        path = reader_english.install()
        print(f'English HPMOR · 6 books, 122 chapters · {path}', flush=True)
        for i, key in enumerate(ids, 1):
            print(f'[{i}/{len(ids)}] Episode {key}', flush=True)
            reader_english.fetch_episode(key)
        if ids:
            print('Audio ready. Chapter 11 has no episode. Chapter 64 has three short bonus readings.')
    except (OSError, ValueError, HTTPException) as exc:
        parser.exit(1, f'English library setup failed. Completed downloads were kept. {exc}\n')


if __name__ == '__main__':
    main()
