"""Prevent accidental distribution of reader downloads with the public project."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]
APK = 'resources/reader/Parliamo-Reader.apk'


class PublicDistributionTests(unittest.TestCase):
    @unittest.skipUnless((ROOT / '.git').exists() and shutil.which('git'), 'Requires a Git checkout')
    def test_only_the_public_reader_and_reviewed_story_resources_are_tracked(self):
        names = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0')
        files = {path for path in names if path}
        self.assertEqual({name for name in files if name.lower().endswith('.apk')}, {APK})
        blocked = ('.epub', '.mobi', '.azw', '.azw3', '.pdf', '.mp3', '.wav', '.ogg', '.opus',
                   '.m4a', '.m4b', '.flac', '.keystore', '.jks', '.p12', '.key', '.sqlite3')
        self.assertEqual(sorted(name for name in files if name.lower().endswith(blocked)
                                or name.startswith(('data/', 'runtime/'))), [])
        self.assertEqual({name for name in files if name.startswith('resources/story/')}, {
            'resources/story/little-prince.json',
            'resources/story/little-prince-questions.json',
            'resources/story/little-prince-language-questions.json',
            'resources/story/hitchhikers-guide-paper.json',
        })

    def test_translation_attribution_and_license_remain_visible(self):
        book = json.loads((ROOT / 'resources/story/little-prince.json').read_text(encoding='utf-8'))
        source = book['source']
        notices = (ROOT / 'THIRD_PARTY_NOTICES.md').read_text(encoding='utf-8')
        for field in ('translator', 'url', 'license_url', 'permission_url'):
            self.assertIn(source[field], notices)
        self.assertIn('2016111410012419', source['rights'])
        self.assertIn('2016111410012419', notices)

    def test_every_quick_start_links_directly_to_the_same_public_apk(self):
        download = 'https://github.com/MaimonidesA/gem-teacher-offline-italian-tutor/raw/refs/heads/main/' + APK
        guides = {'QUICKSTART.md', 'AVVIO.md', 'DEMARRAGE.md'}
        for name in guides | {'README.md'}:
            guide = (ROOT / name).read_text(encoding='utf-8')
            self.assertIn(f']({download})', guide, name)
            for other in guides - {name}:
                self.assertIn(f']({other})', guide, name)
        self.assertIn(download, (ROOT / 'web/reader/install.js').read_text(encoding='utf-8'))
