# Little Prince language practice

The questions teach Italian through reading. A section combines:

1. A concrete comprehension question or a precise language question about that passage.
2. The meaning of a word or expression in context, with French or English allowed.
3. A short original Italian sentence using an expression from the passage.

Chapter endings pair comprehension with everyday Italian: requests, descriptions,
questions, time expressions and simple verb patterns. Personal and literary discussion
remains available, without requiring an interpretation of symbolism to pass an exercise.

The approach draws on the Council of Europe's [CEFR reception strategies](https://rm.coe.int/cefr-companion-volume-with-new-descriptors-2018/1680787989)
(A2/B1 use of context to understand unfamiliar words and sentences), and the British
Council's [work on expressions in reading texts](https://www.teachingenglish.org.uk/professional-development/teachers/knowing-subject/lexical-exploitation-texts)
(understand the text, notice useful phrases, then reuse them). These are teaching
references; our questions are independently written, not copied exercises. A2/B1 is
the intended exercise level, not a claim that the unabridged novel is graded A2 text.

## Maintaining the questions

- `resources/story/little-prince-language-questions.json` contains the revised
  chapter questions and section questions keyed by the exact passage's SHA-256.
  The bundled and separately prepared narration editions have different wording
  and section boundaries. Never match a question by section number alone.
- Keep useful literal questions. For revisions, prefer word meaning, a clear
  pronoun reference, negation, time, a familiar expression or simple paraphrase.
  Verify every quoted target and factual premise in that same passage. Do not
  require information from a later section or the model's memory of the novel.
- Keep production instructions short and explicit. A learner's invented example
  is language practice, not a claim about the plot. Give French/English support
  and correct Italian only when a correction is needed.
- `scripts/prepare_story_questions.py` uses the same principles for future locally
  generated questions. Generation is preparation work, not a reading-time request.
  Existing valid caches are resumable and are not automatically regenerated.

The original question caches and `LESSONS` prompts remain available to identify
earlier saved answers. The version-1 overlay assigns changed exercises new IDs,
keeps unchanged IDs, and exposes answered originals in `previous_questions`.
It does not rewrite learner databases, book text, audio or timing. Preserve earlier
revision prompts and IDs when adding a future curriculum revision; never silently
reuse a changed question's ID for another task.
