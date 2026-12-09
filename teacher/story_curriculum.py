"""Read-only language curriculum overlays, preserving each learner's old work.

Book imports and narration remain tied to their original text. Revised prompts
have their own IDs so a saved answer can never appear under a different question.
"""
from copy import deepcopy
import functools
import hashlib
import json
import re

from . import config


LEGACY_DISCUSSION = 'Quale dettaglio del brano ti sembra più importante? Spiega la tua scelta.'
LANGUAGE_PRODUCTION = 'Scegli un’espressione utile del brano e usala in una tua frase breve in italiano.'


@functools.lru_cache(maxsize=2)
def _read_curriculum(path, modified):
    document = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(document, dict) or type(document.get('version')) is not int or document['version'] != 1:
        raise ValueError('Unsupported Little Prince language curriculum.')
    sections, chapters = document.get('sections'), document.get('chapters')
    if not isinstance(sections, dict) or not isinstance(chapters, dict):
        raise ValueError('Invalid Little Prince language curriculum.')

    def valid_prompt(value):
        return isinstance(value, str) and bool(value.strip()) and len(value) <= 1000 and '\0' not in value

    if any(not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest) or not valid_prompt(prompt)
           for digest, prompt in sections.items()):
        raise ValueError('Invalid language curriculum section.')
    if any(number not in {str(n) for n in range(1, 28)} or not isinstance(prompts, list)
           or len(prompts) != 2 or not all(valid_prompt(prompt) for prompt in prompts)
           for number, prompts in chapters.items()):
        raise ValueError('Invalid language curriculum chapter.')
    return document


def load_curriculum():
    path = config.ROOT / 'resources/story/little-prince-language-questions.json'
    return _read_curriculum(path, path.stat().st_mtime_ns) if path.is_file() else None


def apply_language_curriculum(chapter):
    """Return a revised view without modifying cached chapters or database rows."""
    if chapter['book_id'] != 'little-prince' or chapter.get('mode') == 'paper' or not chapter['sections']:
        return chapter
    curriculum = load_curriculum()
    if not curriculum:
        return chapter
    result = deepcopy(chapter)
    answers = result['progress']['answers']
    previous = []

    def revise(question, prompt, section_id):
        if not prompt or prompt == question['prompt']:
            return question
        saved = answers.get(question['id'], '')
        if isinstance(saved, dict):
            has_work = any(isinstance(saved.get(key), str) and saved[key].strip() for key in ('answer', 'feedback'))
        else:
            has_work = isinstance(saved, str) and bool(saved.strip())
        if has_work:
            previous.append({**question, 'section_id': section_id})
        return {**question, 'id': question['id'] + '-language-v1', 'prompt': prompt}

    for section in result['sections']:
        digest = hashlib.sha256(section['text'].encode('utf-8')).hexdigest()
        for i, question in enumerate(section['questions']):
            prompt = curriculum['sections'].get(digest) if i == 0 else None
            if i == 2 and question['prompt'] == LEGACY_DISCUSSION:
                prompt = LANGUAGE_PRODUCTION
            section['questions'][i] = revise(question, prompt, section['id'])
    prompts = curriculum['chapters'].get(str(result['number']), [])
    result['questions'] = [revise(question, prompts[i] if i < len(prompts) else None, None)
                           for i, question in enumerate(result['questions'])]
    result['previous_questions'] = previous
    result['curriculum_version'] = 'language-v1'
    return result
