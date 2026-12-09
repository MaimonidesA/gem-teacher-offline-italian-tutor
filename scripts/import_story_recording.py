#!/usr/bin/env python3
"""Verify a prepared human-read library book; use --install to activate it.

Example: python3 scripts/import_story_recording.py data/story/editions/reader/manifest.json --all-profiles --install
Stop the application before installation. Verification is the default and does
not open or change learner databases. Prepared originals are always retained.
"""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from teacher.profiles import Profiles
from teacher.store import Store
from teacher.story_recording import install_recording, validate_manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path, help='Version 1 prepared recording manifest')
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--verify-only', action='store_true', help='Validate without changing learner databases (default)')
    action.add_argument('--install', action='store_true', help='Back up and activate the edition for selected profiles')
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument('--all-profiles', action='store_true', help='Install for every existing learner')
    selection.add_argument('--profile', action='append', help='Profile ID; repeat to select several (default: default)')
    args = parser.parse_args(argv)
    try:
        prepared = validate_manifest(args.manifest)
        if args.install:
            profiles = Profiles(Store())
            ids = [row['id'] for row in profiles.list()] if args.all_profiles else args.profile or ['default']
            stores = {pid: profiles.resolve(pid)[1] for pid in ids}
            report = install_recording(args.manifest, stores)
        else:
            report = {**prepared.summary(), 'installed': False, 'mode': 'verify-only'}
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError) as exc:
        print(f'Recording import failed: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
