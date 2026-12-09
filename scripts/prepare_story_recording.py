#!/usr/bin/env python3
"""Prepare chapter recordings against a checked reference text, entirely locally.

Input directory: canonical-text.json, corrections.json, chapterNN/audio.wav and
chapterNN/whisper.json. Output book.json feeds prepare_story_questions.py; the
final manifest.json feeds import_story_recording.py. Preparation never changes
learner databases. Raw recognition is used for timing, not as the lesson text.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from teacher.story import BOOK_ID, book_id, clean_source, prepare_chapters, split_sections, string
from teacher.story_audio import duration_of, match_words, normal, validate_timings
from teacher.story_recording import load_timing_supplements, supplemental_timings, validate_manifest, validate_raw_chapter


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, value):
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    temporary.replace(path)


def reference_book(folder):
    path = folder / 'canonical-text.json'
    book = json.loads(path.read_text())
    selected_book = book_id(book.get('book_id', BOOK_ID))
    adjustments = json.loads((folder / 'corrections.json').read_text())
    if adjustments.get('canonical_sha256') != digest(path):
        raise ValueError('Corrections refer to a different reference text.')
    checked = prepare_chapters(book.get('chapters'), {}, selected_book)
    chapters = {int(c['number']): {'number': int(c['number']), 'text': string(c['text'], 'Reference chapter', 150000),
                **({'title': checked[int(c['number'])]['title']} if selected_book != BOOK_ID else {})}
                for c in book['chapters']}
    count = 27 if selected_book == BOOK_ID else len(chapters)
    if set(chapters) != set(range(1, count + 1)):
        raise ValueError(f'The reference must contain all {count} chapters in sequence.')
    changes = adjustments.get('corrections', []) + adjustments.get('recording_variants', [])
    for change in changes:
        chapter = chapters[change['chapter']]
        old, new = change['old'], change['new']
        if not old or chapter['text'].count(old) != 1:
            raise ValueError(f"Correction is not unique in chapter {change['chapter']}: {old[:60]}")
        chapter['text'] = chapter['text'].replace(old, new, 1)
    # Keep the existing Di Grande preparation compatible. Other editions supply
    # their own attribution, never inheriting the Little Prince's narrator.
    source = book.get('recording_source')
    if source is None and selected_book == BOOK_ID:
        source = {
            'title': 'Il piccolo principe — lettura di Giuseppe Di Grande',
            'url': 'https://www.digrande.it/it/Blogs/audiobooks/antoine-de-saint-exupery-il-piccolo-principe-audiolibro-completo',
            'narrator': 'Giuseppe Di Grande', 'translator': book['translator'],
            'text_url': book['source']['url'], 'text_sha256': book['source']['sha256'],
            'rights': 'Enregistrement et texte importés pour étude personnelle hors connexion. Tous droits réservés.',
        }
    if not isinstance(source, dict):
        raise ValueError('Add recording_source metadata for this edition, including its title and narrator.')
    source = clean_source(source)
    string(source.get('title'), 'Recording source title', 500)
    string(source.get('narrator'), 'Recording narrator', 500)
    source.update({
        'transcript_kind': 'reference',
        'preparation': 'Published reference text checked against the recording; documented wording and typography adjustments. Automatic measured word timings.',
        'corrections_sha256': digest(folder / 'corrections.json'),
        'canonical_sha256': digest(path),
    })
    return {'book_id': selected_book, 'edition_id': book.get('edition_id', 'digrande' if selected_book == BOOK_ID else folder.name),
            'chapter_count': count, 'source': source, 'chapters': list(chapters.values())}, adjustments.get('complete') is True


def boundaries(sections, measured, frames, rate):
    """Partition every source sample once, at measured adjacent word boundaries.

    A missing timestamp on one side uses the other word's measured edge. If
    neither edge is known, stop for review instead of guessing a cut.
    """
    by_index = {word['index']: word for word in measured}
    result, offset = [0], 0
    for section in sections[:-1]:
        offset += len(section['text'].split())
        before, after = by_index.get(offset - 1), by_index.get(offset)
        if before and after:
            seconds = (before['end'] + after['start']) / 2
        elif after:
            seconds = after['start']
        elif before:
            seconds = before['end']
        else:
            raise ValueError(f"No measured word edge at the end of {section['id']}; review this boundary.")
        boundary = round(seconds * rate)
        if not result[-1] < boundary < frames:
            raise ValueError('Chapter timing order is invalid.')
        result.append(boundary)
    return result + [frames]


def section_timings(section, measured, offset, start, end):
    result, previous = [], 0.0
    count = len(section['text'].split())
    for word in measured:
        if not offset <= word['index'] < offset + count:
            continue
        if word['start'] < start - .02 or word['end'] > end + .02:
            raise ValueError(f"A measured word crosses the clip boundary: {section['id']}")
        left, right = max(previous, 0, word['start'] - start), min(end - start, word['end'] - start)
        if left < right:
            result.append({**word, 'index': word['index'] - offset, 'start': left, 'end': right})
            previous = right
    coverage = len(result) / max(1, sum(bool(normal(w)) for w in section['text'].split()))
    if coverage < .70:
        result = []
    if result:
        result = validate_timings(section['text'], result, end - start)
    return {'timing': 'aligned' if result else 'unavailable', 'words': result,
            'duration': end - start, 'coverage': round(coverage, 3), 'timing_source': 'whisper-reference'}


def prepare_chapter(folder, chapter, questions, supplements=None):
    number, text = chapter['number'], chapter['text']
    if supplements is None:
        supplements, _ = load_timing_supplements(folder)
    provenance = validate_raw_chapter(folder, number)
    source = provenance['audio']
    raw_bytes = provenance['transcription'].read_bytes()
    if hashlib.sha256(raw_bytes).hexdigest() != provenance['transcription_sha256']:
        raise ValueError(f'Chapter {number}: transcription changed during preparation.')
    raw = json.loads(raw_bytes)
    measured, coverage = match_words(text, raw['transcription'], duration_of(source))
    if not measured:
        raise ValueError(f'Chapter {number} does not match the recording reliably ({coverage:.0%}).')
    sections, prepared, missing = split_sections(text, number), [], []
    source_hash = provenance['audio_sha256']
    with wave.open(str(source), 'rb') as audio:
        params = audio.getparams()
        cuts = boundaries(sections, measured, params.nframes, params.framerate)
        offset = 0
        for section, first, last in zip(sections, cuts, cuts[1:]):
            duration = (last - first) / params.framerate
            if not 0 < duration <= 180:
                raise ValueError(f"Section exceeds three minutes: {section['id']}")
            key = hashlib.sha256(f'{source_hash}|{first}|{last}'.encode()).hexdigest()
            path = folder / 'clips' / (key + '.wav')
            path.parent.mkdir(exist_ok=True)
            audio.setpos(first)
            source_frames = audio.readframes(last - first)
            if len(source_frames) != (last - first) * params.nchannels * params.sampwidth:
                raise ValueError(f'Chapter {number} source audio is truncated.')
            if not path.is_file():
                temporary = path.with_suffix('.tmp')
                with wave.open(str(temporary), 'wb') as clip:
                    clip.setparams(params)
                    clip.writeframes(source_frames)
                temporary.replace(path)
            with wave.open(str(path), 'rb') as clip:
                if (clip.getparams()[:3] != params[:3] or clip.getcomptype() != 'NONE'
                        or clip.getnframes() != last - first
                        or clip.readframes(last - first) != source_frames):
                    raise ValueError(f'Prepared clip does not match the source frames: {path.name}')
            timings = section_timings(section, measured, offset, first / params.framerate, last / params.framerate)
            timings['duration'] = duration_of(path)
            supplement = supplements.get(section['id'])
            if supplement is not None:
                timings = supplemental_timings(folder, section, path, supplement)
            text_hash = hashlib.sha256(section['text'].encode()).hexdigest()
            question = questions.get(section['id'], {})
            if question.get('sha256') != text_hash or not isinstance(question.get('prompt'), str) or not question['prompt'].strip():
                missing.append(section['id'])
                question = None
            prepared.append({'id': section['id'], 'text_sha256': text_hash,
                'audio_path': str(path.relative_to(folder)), 'audio_sha256': digest(path),
                'source_start_frame': first, 'source_end_frame': last, 'source_audio_sha256': source_hash,
                'source_transcription_sha256': provenance['transcription_sha256'],
                'source_metadata_sha256': provenance['metadata_sha256'],
                'timings': timings, 'question': question,
                **({'timing_supplement': supplement} if supplement is not None else {})})
            offset += len(section['text'].split())
        if offset != len(text.split()) or sum(b - a for a, b in zip(cuts, cuts[1:])) != params.nframes:
            raise ValueError('Preparation did not preserve the whole chapter.')
    return {**chapter, 'sections': prepared}, missing, coverage


def archive_manifest(folder):
    """Remove a previous final from the activation path, retaining its contents."""
    final = folder / 'manifest.json'
    if final.exists():
        digest_value = digest(final)
        archive = folder / ('manifest.previous-' + digest_value + '.json')
        if archive.exists():
            if digest(archive) != digest_value:
                raise ValueError('An archived manifest has an unexpected content hash.')
            final.unlink()
        else:
            final.replace(archive)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('edition', type=Path)
    args = parser.parse_args(argv)
    folder = args.edition.resolve()
    archive_manifest(folder)
    book, reviewed = reference_book(folder)
    supplements, supplement_hash = load_timing_supplements(folder)
    if supplement_hash is not None:
        book['source']['timing_supplements_sha256'] = supplement_hash
    write_json(folder / 'book.json', book)
    questions_path = folder / 'questions.json'
    questions = json.loads(questions_path.read_text()) if questions_path.exists() else {}
    ready, pending, failures, missing, coverage = [], [], {}, [], {}
    for chapter in book['chapters']:
        n = chapter['number']
        if not (folder / f'chapter{n:02d}/whisper.json').is_file():
            pending.append(n)
            continue
        try:
            prepared, absent, value = prepare_chapter(folder, chapter, questions, supplements)
            ready.append(prepared)
            missing.extend(absent)
            coverage[n] = value
        except (ValueError, KeyError, OSError, wave.Error) as exc:
            failures[n] = str(exc)
    document = {'version': 1, 'edition_id': book['edition_id'], 'book_id': book['book_id'], 'language': 'it',
                'chapter_count': book['chapter_count'],
                'source': book['source'], 'chapters': ready}
    complete = reviewed and not pending and not missing and not failures and len(ready) == book['chapter_count']
    draft = folder / 'manifest.draft.json'
    write_json(draft, document)
    if complete:
        try:
            validate_manifest(draft)
            draft.replace(folder / 'manifest.json')
        except (ValueError, KeyError, OSError, wave.Error) as exc:
            failures['manifest'] = str(exc)
            complete = False
    report = {'complete': complete, 'review_complete': reviewed, 'chapters_prepared': len(ready),
              'sections_prepared': sum(len(c['sections']) for c in ready), 'pending_chapters': pending,
              'missing_questions': missing, 'failures': failures, 'word_coverage': coverage}
    write_json(folder / 'preparation.json', report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if complete else 1


if __name__ == '__main__':
    raise SystemExit(main())
