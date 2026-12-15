import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from teacher import config
from teacher.story import split_sections

spec = importlib.util.spec_from_file_location('prepare_story_questions', config.ROOT / 'scripts/prepare_story_questions.py')
questions = importlib.util.module_from_spec(spec)
spec.loader.exec_module(questions)


class QuestionPreparationTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.source = self.root / 'book.json'
        self.output = self.root / 'questions.json'

    def write_source(self, chapters):
        self.source.write_text(json.dumps({'chapters': chapters}))

    def cached(self, text, n=1):
        return {section['id']: {'sha256': hashlib.sha256(section['text'].encode()).hexdigest(),
                                'prompt': 'Che cosa succede in questo brano?'}
                for section in split_sections(text, n)}

    @staticmethod
    def reply(content, **extra):
        return {'message': {'content': json.dumps(content)}, 'done': True, 'done_reason': 'stop', **extra}

    def test_changed_text_with_same_section_id_regenerates_and_cli_uses_model(self):
        self.output.write_text(json.dumps(self.cached('Il bambino guarda una stella.')))
        text = 'Il bambino guarda un fiore.'
        self.write_source([{'number': 1, 'text': text}])
        reply = self.reply({'c1-s1': 'Che cosa guarda il bambino?'})
        with patch.object(questions.engine, 'model_info') as model_info, patch.object(questions.engine, 'query', return_value=reply) as query, patch('sys.stdout', new=io.StringIO()):
            self.assertEqual(questions.main(['--source', str(self.source), '--output', str(self.output), '--model', 'test-local']), 0)
        model_info.assert_called_once_with('test-local')
        self.assertEqual(query.call_args.args[1]['model'], 'test-local')
        self.assertIn(text, query.call_args.args[1]['messages'][-1]['content'])
        saved = json.loads(self.output.read_text())['c1-s1']
        self.assertEqual(saved, {'sha256': hashlib.sha256(text.encode()).hexdigest(), 'prompt': 'Che cosa guarda il bambino?'})

    def test_unchanged_valid_cache_skips_model_and_leaves_file_untouched(self):
        text = 'Il bambino guarda una stella.'
        self.write_source([{'number': 1, 'text': text}])
        self.output.write_text(json.dumps(self.cached(text), indent=4) + '\n')
        before, modified = self.output.read_bytes(), self.output.stat().st_mtime_ns
        with patch.object(questions.engine, 'model_info') as model_info, patch.object(questions.engine, 'query') as query:
            result = questions.prepare_questions(self.source, self.output)
        self.assertEqual(result['prepared'], 0)
        model_info.assert_not_called()
        query.assert_not_called()
        self.assertEqual(self.output.read_bytes(), before)
        self.assertEqual(self.output.stat().st_mtime_ns, modified)

    def test_other_book_chapter_beyond_27_uses_separate_default_cache(self):
        text = 'Una viaggiatrice osserva una luce blu.'
        self.source.write_text(json.dumps({'book_id': 'hitchhikers-guide', 'chapters': [{'number': 28, 'text': text}]}))
        response = self.reply({'c28-s1': 'Di quale colore è la luce?'})
        imported = self.root / 'library-import.json'
        with patch.object(questions.engine, 'model_info'), patch.object(questions.engine, 'query', return_value=response), patch('sys.stdout', new=io.StringIO()):
            self.assertEqual(questions.main(['--source', str(self.source), '--import-output', str(imported)]), 0)
        saved = json.loads(self.output.read_text())
        self.assertEqual(saved['c28-s1']['sha256'], hashlib.sha256(text.encode()).hexdigest())
        document = json.loads(imported.read_text())
        self.assertEqual(document['book_id'], 'hitchhikers-guide')
        self.assertEqual(document['questions'], saved)
        self.assertEqual(document['chapters'][0]['text'], text)

    def test_partial_chapter_failure_preserves_every_previous_question(self):
        text = ('Il bambino osserva una stella luminosa. ' * 14).strip() + '\n\n' + ('Il fiore apre lentamente i petali. ' * 15).strip()
        sections = split_sections(text, 1)
        self.assertEqual(len(sections), 2)
        self.write_source([{'number': 1, 'text': text}])
        previous = {section['id']: {'sha256': 'old-hash', 'prompt': 'Quale dettaglio ricordi del brano?'} for section in sections}
        self.output.write_text(json.dumps(previous, indent=4) + '\n')
        before = self.output.read_bytes()
        invalid = self.reply({'c1-s1': 'Che cosa osserva il bambino?', 'c1-s2': 'No'})
        with patch.object(questions.engine, 'model_info'), patch.object(questions.engine, 'query', return_value=invalid):
            with self.assertRaisesRegex(ValueError, 'Invalid question: c1-s2'):
                questions.prepare_questions(self.source, self.output)
        self.assertEqual(self.output.read_bytes(), before)
        self.assertEqual(list(self.root.glob('.questions-*')), [])

    def test_complete_chapter_checkpoint_survives_later_truncated_response(self):
        first, second = 'Il bambino osserva una stella.', 'Il fiore apre i petali.'
        self.write_source([{'number': 1, 'text': first}, {'number': 2, 'text': second}])
        previous = {'c2-s1': {'sha256': 'old-hash', 'prompt': 'Che cosa ricordi di questo fiore?'}}
        self.output.write_text(json.dumps(previous))
        responses = [self.reply({'c1-s1': 'Che cosa osserva il bambino?'}),
                     self.reply({'c2-s1': 'Che cosa apre il fiore?'}, done_reason='length')]
        with patch.object(questions.engine, 'model_info'), patch.object(questions.engine, 'query', side_effect=responses), patch('sys.stdout', new=io.StringIO()):
            with self.assertRaisesRegex(ValueError, 'Incomplete question response'):
                questions.prepare_questions(self.source, self.output)
        saved = json.loads(self.output.read_text())
        self.assertEqual(saved['c1-s1']['sha256'], hashlib.sha256(first.encode()).hexdigest())
        self.assertEqual(saved['c2-s1'], previous['c2-s1'])
        self.assertEqual(list(self.root.glob('.questions-*')), [])

    def test_long_digital_chapter_fits_in_multiple_requests_and_counts_once(self):
        text = '\n\n'.join(['Un viaggio in treno. ' * 29] * 11)
        self.source.write_text(json.dumps({'book_id': 'hitchhikers-guide-digital',
                                           'chapters': [{'number': 1, 'text': text}]}))
        def answer(endpoint, request, **kwargs):
            self.assertIn('B1+/B2', request['messages'][0]['content'])
            ids = request['format']['required']
            self.assertLessEqual(len(ids), 8)
            return self.reply({sid: 'Quale mezzo di trasporto viene usato?' for sid in ids})
        with patch.object(questions.engine, 'model_info'), patch.object(questions.engine, 'query', side_effect=answer) as query:
            result = questions.prepare_questions(self.source, self.output)
        self.assertEqual(query.call_count, 2)
        self.assertEqual((result['prepared'], result['chapters_prepared']), (11, 1))
        self.assertEqual(len(json.loads(self.output.read_text())), 11)


if __name__ == '__main__':
    unittest.main()
