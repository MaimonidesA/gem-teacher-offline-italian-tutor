"""Validate paper-lesson navigation and content contracts, not literary facts."""
import json
from pathlib import Path
import unittest
from urllib.parse import urlsplit


class PaperCurriculumTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / 'resources/story/hitchhikers-guide-paper.json'
        cls.book = json.loads(path.read_text(encoding='utf-8'))

    def test_complete_ordered_lessons_with_stable_question_ids(self):
        self.assertEqual(self.book['book_id'], 'hitchhikers-guide')
        self.assertEqual(self.book['mode'], 'paper')
        self.assertEqual(self.book['language'], 'it')
        self.assertEqual(self.book['level'], 'B1+/B2')
        self.assertEqual([c['number'] for c in self.book['chapters']], list(range(1, 36)))
        self.assertEqual(self.book['source']['chapter_count'], len(self.book['chapters']))
        for chapter in self.book['chapters']:
            n = chapter['number']
            with self.subTest(chapter=n):
                self.assertEqual([q['id'] for q in chapter['questions']], [f'c{n}-paper-q{i}' for i in range(1, 5)])
                self.assertEqual([q['kind'] for q in chapter['questions']],
                                 ['comprehension', 'inference', 'language', 'discussion'])
                self.assertEqual(len({q['prompt'] for q in chapter['questions']}), 4)

    def test_paper_support_is_complete_without_claiming_embedded_book_text(self):
        self.assertTrue(self.book['source']['edition_note'].strip())
        for chapter in self.book['chapters']:
            with self.subTest(chapter=chapter['number']):
                for key in ('title', 'context', 'pre_read', 'language_focus', 'teacher_notes'):
                    self.assertIsInstance(chapter[key], str)
                    self.assertTrue(chapter[key].strip())
                self.assertLess(len(chapter['context'].split()), 50)
                self.assertLessEqual(len(chapter['teacher_notes']), 1500)
                self.assertTrue(chapter['support']['fr'].strip())
                self.assertTrue(chapter['support']['en'].strip())
                for key in ('text', 'transcript', 'audio_path', 'audio_url'):
                    self.assertNotIn(key, chapter)
                self.assertTrue(chapter['sources'])
                for source in chapter['sources']:
                    parsed = urlsplit(source)
                    self.assertEqual(parsed.scheme, 'https')
                    self.assertTrue(parsed.netloc)
                for question in chapter['questions']:
                    self.assertTrue(question['prompt'].strip())
                # Count even the original exercises conservatively against the
                # individual source page's 200-word summary allowance.
                prose = [chapter[k] for k in ('title', 'context', 'pre_read',
                                             'language_focus', 'teacher_notes')]
                prose += list(chapter['support'].values())
                prose += [q['prompt'] for q in chapter['questions']]
                self.assertLess(sum(len(text.split()) for text in prose), 200)


if __name__ == '__main__':
    unittest.main()
