from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import tempfile
import unicodedata
import unittest
from unittest.mock import patch

from teacher import config, engine, story_curriculum
from teacher.store import Store
from teacher.story import StoryLibrary, chapter_questions, prepare_chapters, split_sections


class StoryCurriculumTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        settings = patch.object(config, 'DATA', self.directory)
        settings.start()
        self.addCleanup(settings.stop)
        self.store = Store(self.directory / 'learner.sqlite3')
        self.library = StoryLibrary(self.store)
        self.curriculum = {'version': 1, 'sections': {}, 'chapters': {}}
        curriculum = patch.object(story_curriculum, 'load_curriculum', return_value=self.curriculum)
        curriculum.start()
        self.addCleanup(curriculum.stop)
        self.text = 'Il bambino guarda una stella e sorride.'
        self.original = 'Perché il bambino sorride?'

    def import_text(self, text=None):
        text = text or self.text
        self.library.import_book({'replace': True, 'chapters': [{'number': 1, 'text': text}],
            'questions': {'c1-s1': {'sha256': self.digest(split_sections(text, 1)[0]['text']), 'prompt': self.original}}})

    @staticmethod
    def digest(text):
        return hashlib.sha256(text.encode('utf-8')).hexdigest()

    def test_exact_hash_is_required_and_defaults_do_not_replace_custom_questions(self):
        self.import_text()
        self.curriculum['sections'][self.digest(self.text + ' Un’altra frase.')] = 'Che cosa significa «guarda»?'
        chapter = self.library.chapter('little-prince', 1)
        first, vocabulary, production = chapter['sections'][0]['questions']
        self.assertEqual(first, {'id': 'c1-s1-q1', 'prompt': self.original})
        self.assertEqual(vocabulary, split_sections(self.text, 1)[0]['questions'][1])
        self.assertEqual(production['prompt'], story_curriculum.LANGUAGE_PRODUCTION)
        self.curriculum['sections'][self.digest(self.text)] = 'Che cosa significa «guarda» in questa frase?'
        chapter = self.library.chapter('little-prince', 1)
        first = chapter['sections'][0]['questions'][0]
        self.assertEqual(first['id'], 'c1-s1-q1-language-v1')
        self.assertEqual(first['prompt'], self.curriculum['sections'][self.digest(self.text)])
        self.assertEqual(chapter['sections'][0]['text'], self.text)
        # A custom curriculum imported or saved by another tool owns its prompts.
        original = {**chapter, 'sections': split_sections(self.text, 1)}
        original['sections'][0]['questions'][1]['prompt'] = 'Una domanda personalizzata di vocabolario?'
        original['sections'][0]['questions'][2]['prompt'] = 'Una domanda personalizzata di grammatica?'
        revised = story_curriculum.apply_language_curriculum(original)
        self.assertEqual(revised['sections'][0]['questions'][1:], original['sections'][0]['questions'][1:])

    def test_old_answers_keep_their_original_prompts_and_database_records(self):
        self.import_text()
        with patch.object(story_curriculum, 'load_curriculum', return_value=None):
            original = self.library.chapter('little-prince', 1)
            saved = self.library.save_progress({'chapter': 1, 'section_id': 'c1-s1',
                'completed_sections': ['c1-s1'], 'completed': True, 'notes': 'My own notebook',
                'answers': {'c1-s1-q1': {'answer': 'È felice.', 'feedback': 'Bien.', 'language': 'fr'},
                    'c1-s1-q2': {'answer': '', 'feedback': 'Un indice enregistré.', 'language': 'fr'},
                    'c1-s1-q3': '', 'c1-q2': 'Una mia idea.'}})
        with self.store.connect() as db:
            db.execute('INSERT INTO story_exchanges(book,chapter,section,role,content,created) VALUES (?,?,?,?,?,?)',
                       ('little-prince', 1, 'c1-s1', 'user', 'Keep this conversation', 'now'))
        before = self.library.export()
        self.curriculum['sections'][self.digest(self.text)] = 'Quale verbo significa «sourit»?'
        self.curriculum['chapters']['1'] = [chapter_questions('little-prince', 1)[0]['prompt'],
                                          'Usa una parola del capitolo in una frase italiana.']
        revised = self.library.chapter('little-prince', 1)
        self.assertEqual(self.library.export(), before)
        self.assertEqual(revised['progress'], saved)
        self.assertEqual(revised['history'][0]['content'], 'Keep this conversation')
        archived = {q['id']: q for q in revised['previous_questions']}
        self.assertEqual(set(archived), {'c1-s1-q1', 'c1-q2'})
        self.assertEqual(archived['c1-s1-q1']['prompt'], self.original)
        self.assertEqual(archived['c1-s1-q1']['section_id'], 'c1-s1')
        self.assertEqual(archived['c1-q2']['prompt'], original['questions'][1]['prompt'])
        self.assertIsNone(archived['c1-q2']['section_id'])
        self.assertEqual(revised['questions'][0], original['questions'][0])
        vocabulary = revised['sections'][0]['questions'][1]
        self.assertEqual(vocabulary, original['sections'][0]['questions'][1])
        self.assertEqual(revised['progress']['answers'][vocabulary['id']], saved['answers'][vocabulary['id']])
        rewritten = [revised['sections'][0]['questions'][i] for i in (0, 2)] + revised['questions'][1:]
        for question in rewritten:
            self.assertTrue(question['id'].endswith('-language-v1'))
            self.assertNotIn(question['id'], revised['progress']['answers'])
        # Frontend reposts include empty legacy drafts as well as visible work.
        reposted = self.library.save_progress({'chapter': 1, 'answers': saved['answers']})
        self.assertEqual(reposted, saved)
        new_id = revised['sections'][0]['questions'][0]['id']
        updated = self.library.save_progress({'chapter': 1, 'answers': {new_id: 'Sorride.'}})
        self.assertEqual(updated['answers']['c1-s1-q1'], saved['answers']['c1-s1-q1'])
        self.assertEqual(updated['answers'][new_id], 'Sorride.')
        with self.assertRaisesRegex(ValueError, 'Unknown question'):
            self.library.save_progress({'chapter': 1, 'answers': {'made-up-question': 'No'}})

    def test_cached_seed_and_other_profiles_are_not_mutated(self):
        seed = self.library.seed()
        before = deepcopy(seed)
        section = seed[1]['sections'][0]
        self.curriculum['sections'][self.digest(section['text'])] = 'Quale parola indica un animale?'
        self.library.chapter('little-prince', 1)
        self.assertEqual(seed, before)
        self.assertIs(self.library.seed(), seed)
        with patch.object(story_curriculum, 'load_curriculum', return_value=None):
            self.library.save_progress({'chapter': 1, 'answers': {'c1-s1-q1': 'My old answer'}})
        revised = self.library.chapter('little-prince', 1)
        self.assertEqual([q['id'] for q in revised['previous_questions']], ['c1-s1-q1'])
        other = StoryLibrary(Store(self.directory / 'other.sqlite3'))
        self.assertEqual(other.chapter('little-prince', 1)['previous_questions'], [])
        self.assertEqual(seed, before)

    def test_unchanged_prompts_keep_question_ids_and_saved_answers(self):
        self.import_text()
        self.curriculum['sections'][self.digest(self.text)] = self.original
        self.library.save_progress({'chapter': 1, 'answers': {'c1-s1-q1': 'Il bambino è felice.'}})
        chapter = self.library.chapter('little-prince', 1)
        self.assertEqual(chapter['sections'][0]['questions'][0], {'id': 'c1-s1-q1', 'prompt': self.original})
        self.assertEqual(chapter['previous_questions'], [])
        self.assertEqual(chapter['progress']['answers']['c1-s1-q1'], 'Il bambino è felice.')

    def test_legacy_question_help_uses_original_prompt_and_chapter_context(self):
        first, second = 'La prima frase parla del bambino. ' * 18, 'La seconda frase parla della stella. ' * 18
        self.import_text(first + '\n\n' + second)
        with patch.object(story_curriculum, 'load_curriculum', return_value=None):
            self.library.save_progress({'chapter': 1, 'answers': {'c1-q2': 'Un ricordo.', 'c1-s1-q1': 'È felice.'}})
        self.curriculum['chapters']['1'] = [chapter_questions('little-prince', 1)[0]['prompt'], 'Usa «stella» in una frase.']
        section_text = split_sections(first + '\n\n' + second, 1)[0]['text']
        self.curriculum['sections'][self.digest(section_text)] = 'Che cosa significa «bambino»?'
        response = {'message': {'content': json.dumps({'text': 'Une réponse.', 'heard': ''})}}
        with patch.object(engine, 'model_info', return_value={}), patch.object(engine, 'query', return_value=response) as query:
            self.library.help({'chapter': 1, 'section_id': 'c1-s1', 'question_id': 'c1-q2',
                               'action': 'answer', 'text': 'Un ricordo personale.'})
            messages = query.call_args.args[1]['messages']
            self.assertIn(chapter_questions('little-prince', 1)[1]['prompt'], messages[-1]['content'])
            self.assertIn('Chapter context:', messages[-1]['content'])
            self.assertIn(second.strip(), messages[-1]['content'])
            self.library.help({'chapter': 1, 'section_id': 'c1-s1', 'question_id': 'c1-s1-q1', 'action': 'translate'})
            self.assertEqual(query.call_args.args[1]['messages'][-1]['content'], self.original)

    def test_language_feedback_accepts_meaning_and_checks_original_italian_examples(self):
        self.import_text()
        response = {'message': {'content': json.dumps({'text': 'Très bien.', 'heard': ''})}}
        with patch.object(engine, 'model_info', return_value={}), patch.object(engine, 'query', return_value=response) as query:
            self.library.help({'chapter': 1, 'action': 'answer', 'question_id': 'c1-s1-q3-language-v1',
                               'text': 'Guardo una stella dalla finestra.'})
        instructions = query.call_args.args[1]['messages'][0]['content']
        self.assertIn('First say whether the answer fits the question; if it does, clearly confirm it is correct', instructions)
        self.assertIn('Do not describe or classify the exercise instead of evaluating the answer', instructions)
        self.assertIn('Accept accurate meanings or translations in French or English', instructions)
        self.assertIn('not whether its invented events happened in the book', instructions)
        self.assertIn('at most one useful Italian improvement', instructions)

    def test_other_book_and_missing_resource_keep_original_behavior(self):
        with patch.object(story_curriculum, 'load_curriculum', return_value=None):
            original = self.library.chapter('hitchhikers-guide', 1)
            little_prince = self.library.chapter('little-prince', 1)
        self.assertEqual(self.library.chapter('hitchhikers-guide', 1), original)
        self.library.import_book({'book_id': 'hitchhikers-guide', 'chapters': [{'number': 1, 'text': self.text}]})
        chapter = self.library.chapter('hitchhikers-guide', 1)
        self.assertEqual(chapter['sections'], split_sections(self.text, 1))
        self.assertNotIn('previous_questions', chapter)
        self.assertNotIn('previous_questions', little_prince)

    def test_resource_loader_rejects_malformed_hashes_and_versions(self):
        path = self.directory / 'curriculum.json'
        document = {'version': 1, 'sections': {self.digest(self.text): self.original}, 'chapters': {}}
        path.write_text(json.dumps(document), encoding='utf-8')
        self.assertEqual(story_curriculum._read_curriculum(path, 1), document)
        for version, sections in ((2, {}), (True, {}), (1, {'c1-s1': self.original}), (1, {self.digest(self.text): ''})):
            path.write_text(json.dumps({**document, 'version': version, 'sections': sections}), encoding='utf-8')
            story_curriculum._read_curriculum.cache_clear()
            with self.assertRaises(ValueError):
                story_curriculum._read_curriculum(path, 1)


class StoryCurriculumCorpusTests(unittest.TestCase):
    def test_published_curriculum_covers_every_bundled_passage_with_grounded_quoted_targets(self):
        resource = config.ROOT / 'resources/story/little-prince-language-questions.json'
        curriculum = story_curriculum._read_curriculum(resource, resource.stat().st_mtime_ns)
        self.assertEqual(len(curriculum['sections']), 215)
        self.assertEqual(set(curriculum['chapters']), {str(n) for n in range(1, 28)})
        for digest, prompt in curriculum['sections'].items():
            with self.subTest(section_digest=digest):
                self.assertEqual(prompt, prompt.strip())
                self.assertTrue(15 <= len(prompt) <= 400)
                self.assertIn('?', prompt)
        for number, prompts in curriculum['chapters'].items():
            with self.subTest(chapter=number):
                self.assertEqual(len(prompts), 2)
                self.assertTrue(all(prompt == prompt.strip() and len(prompt) <= 400 for prompt in prompts))
        book = json.loads((config.ROOT / 'resources/story/little-prince.json').read_text(encoding='utf-8'))
        chapters = prepare_chapters(book['chapters'], {})
        self.assertEqual(set(chapters), set(range(1, 28)))
        sections = [section for chapter in chapters.values() for section in chapter['sections']]
        self.assertEqual(len(sections), 112)

        def normalized(value):
            # Capitalization and typographic apostrophes do not change the words.
            return ' '.join(unicodedata.normalize('NFKC', value).replace('’', "'").casefold().split())

        quotations_checked = 0
        for section in sections:
            with self.subTest(section=section['id']):
                digest = hashlib.sha256(section['text'].encode('utf-8')).hexdigest()
                self.assertIn(digest, curriculum['sections'])
                for quotation in re.findall(r'«([^»]+)»', curriculum['sections'][digest]):
                    self.assertIn(normalized(quotation), normalized(section['text']))
                    quotations_checked += 1
        self.assertGreater(quotations_checked, 50)


if __name__ == '__main__':
    unittest.main()
