import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

from scripts import prepare_story_audio
from teacher import config, hpmor
from teacher.profiles import Profiles
from teacher.speech import Speech
from teacher.store import Store
from teacher.story import StoryLibrary, split_sections
from teacher.story_audio import book_voices, narration_settings


class ReadingSeriesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        for field in ('RUNTIME', 'DATA'):
            context = patch.object(config, field, root / field)
            context.start()
            self.addCleanup(context.stop)
        config.prepare()
        self.path = config.DATA / 'story/editions'
        self.path.mkdir(parents=True)
        self.store = Store()
        self.books = StoryLibrary(self.store)

    def install(self, key):
        volume = hpmor.VOLUMES[key]
        text = 'In realtà, vorrei venire a casa. Però non ho ancora finito il lavoro.'
        chapters = [{'number': i, 'title': f'Una prova {i}', 'text': text}
                    for i in range(1, volume['chapter_count'] + 1)]
        path = self.path / (key + '.json')
        path.write_text(json.dumps({'book_id': key, 'language': 'it', 'chapters': chapters}))
        return path

    def test_six_optional_volumes_preserve_omnibus_order_and_quarantine_invalid_files(self):
        for key in hpmor.VOLUMES:
            self.install(key)
        series = [b for b in self.books.catalog()['books'] if b.get('series')]
        self.assertEqual([b['chapter_count'] for b in series], [21, 16, 27, 21, 14, 23])
        self.assertEqual([b['volume'] for b in series], list(range(1, 7)))
        self.assertEqual([self.books.chapter(b['id'], c['number'])['original_number']
                          for b in series for c in b['chapters']], list(range(1, 123)))
        (self.path / 'hpmor-3.json').write_text('[]')
        (self.path / 'hpmor-2.json').write_bytes((self.path / 'hpmor-1.json').read_bytes())
        self.assertEqual([b['volume'] for b in self.books.catalog()['books'] if b.get('series')], [1, 4, 5, 6])
        with self.assertRaises(ValueError):
            self.books.chapter('hpmor-6', 24)

    def test_one_lesson_per_chapter_exercises_use_exact_local_words(self):
        self.install('hpmor-6')
        chapter = self.books.chapter('hpmor-6', 1)
        page = chapter['sections'][0]
        self.assertEqual(chapter['original_number'], 100)
        self.assertEqual(len(chapter['questions']), 2)
        self.assertEqual(len(page['questions']), 3)
        self.assertIn('«In realtà»', page['questions'][1]['prompt'])
        for question in page['questions'] + chapter['questions']:
            for quote in re.findall('«([^»]+)»', question['prompt']):
                self.assertIn(quote, page['text'])
        self.assertEqual(chapter['progress']['completed_sections'], [])

    def test_combined_pdf_links_use_physical_pages_and_optional_files(self):
        self.install('hpmor-6')
        self.assertNotIn('pdf_page', self.books.chapter('hpmor-6', 1))
        self.assertEqual(len(hpmor.PDF_PAGES), 122)
        self.assertEqual(list(hpmor.PDF_PAGES), sorted(set(hpmor.PDF_PAGES)))
        hpmor.original_path('pdf').parent.mkdir(parents=True)
        hpmor.original_path('pdf').touch()
        self.assertEqual(self.books.chapter('hpmor-6', 1)['pdf_page'], 1905)
        self.assertEqual(self.books.chapter('hpmor-6', 23)['pdf_page'], 2225)

    def test_italian_dubs_follow_omnibus_numbers_and_actual_episode_parts(self):
        self.install('hpmor-1')
        self.install('hpmor-2')
        # The opening episode has other languages but no Italian audio.
        self.assertNotIn('italian_dubs', self.books.chapter('hpmor-1', 1))
        for n in (4, 5):
            self.assertEqual(self.books.chapter('hpmor-1', n)['italian_dubs'],
                             [{'id': '45VTIwDrhMw', 'label': '4–5'}])
        self.assertEqual(self.books.chapter('hpmor-1', 6)['italian_dubs'],
                         [{'id': '2-fOGj_Jx_w', 'label': '6b'}])
        self.assertEqual(self.books.chapter('hpmor-2', 6)['italian_dubs'],
                         [{'id': 'E1kgHL7vRDw', 'label': '27a'}, {'id': 'WMTRoobE5L8', 'label': '27b'}])
        for n in (115, 116):
            self.assertEqual(hpmor.italian_dubs(n), [{'id': 'H3CVd3EfvEc', 'label': '115b–116'}])
        for number in (0, 11, 64, 123):
            self.assertEqual(hpmor.italian_dubs(number), [])

    def test_series_command_visits_every_volume_without_creating_files_on_verify(self):
        for key in hpmor.VOLUMES:
            self.install(key)
        calls = []

        def verify(profiles, ids, book, voice):
            calls.append(book)
            return {'default': {'ready': book != 'hpmor-3'}}

        with patch.object(prepare_story_audio, 'readiness', side_effect=verify), patch('builtins.print'), \
                patch('sys.argv', ['prepare_story_audio', '--book', 'hpmor', '--verify-only']):
            self.assertEqual(prepare_story_audio.main(), 1)
        self.assertEqual(calls, list(hpmor.VOLUMES))
        self.assertFalse((config.DATA / 'story/audio').exists())

    def test_progress_answers_and_notes_are_separate_per_volume_and_profile(self):
        self.install('hpmor-1')
        self.install('hpmor-2')
        self.books.save_progress({'book_id': 'hpmor-1', 'chapter': 1, 'section_id': 'c1-s1',
                                  'notes': 'Rileggere', 'answers': {'c1-s1-q1': 'Una risposta.'}})
        first = self.books.notebook('hpmor-1', 1)['chapters'][0]
        self.assertEqual(first['progress']['notes'], 'Rileggere')
        other = StoryLibrary(Store(config.DATA / 'other.sqlite3'))
        for library, key in [(other, 'hpmor-1'), (self.books, 'hpmor-2')]:
            progress = library.chapter(key, 1)['progress']
            self.assertEqual((progress['notes'], progress['answers']), ('', {}))

    def test_installed_voices_and_preparation_use_the_correct_book(self):
        folder = config.RUNTIME / 'voices'
        (folder / 'nicola').mkdir(parents=True)
        for model in ('nicola/model.onnx', 'nicola/im_nicola.bin', 'nicola/tokenizer.json',
                      'it-giorgio.onnx', 'it-giorgio.onnx.json'):
            (folder / model).write_bytes(b'test')
        self.install('hpmor-4')
        self.assertEqual(book_voices('hpmor-4'), ['nicola', 'giorgio'])
        self.assertEqual(narration_settings('hpmor-4', self.store.settings()), ('nicola', 1.0))
        jobs = prepare_story_audio.jobs_for(Profiles(self.store), ['default'], 'hpmor-4', 'giorgio')
        self.assertEqual(len(jobs), 1)  # Identical pages share audio.
        name, job = next(iter(jobs.items()))
        self.assertEqual((job['book_id'], job['voice']), ('hpmor-4', 'giorgio'))
        page = self.books.chapter('hpmor-4', 1)['sections'][0]
        self.assertEqual(name, Speech.cached_path(page['text'], 'it', teacher='giorgio').name)

    def test_no_word_cut_after_an_early_full_stop_in_a_long_paragraph(self):
        text = 'Sì. ' + 'centinaia ' * 140 + 'di parole.'
        pages = split_sections(text, 1)
        self.assertEqual(' '.join(p['text'] for p in pages).split(), text.split())
        self.assertTrue(all(0 < len(p['text']) <= 900 for p in pages))
