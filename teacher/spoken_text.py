"""Plain spoken text and explicit voice boundaries for multilingual teaching."""
import re

LANGUAGES = {'it', 'fr', 'en'}
MAX_SEGMENTS = 128
TAGS = re.compile(r'<(/?)(it|fr|en)>', re.I)


def speech_instructions(language):
    support, example = (
        ('French', 'Cette expression signifie mettre de côté. Exemple : <it>Metto da parte qualche soldo.</it>')
        if language == 'fr' else
        ('English', 'This expression means to set aside. Example: <it>Metto da parte qualche soldo.</it>'))
    return (f' Write explanations, definitions and transitions in {support} only, in plain prose without Markdown. '
            'Keep each explanation together. Avoid repeating the original phrase unnecessarily or switching '
            'languages word by word. Put each Italian word you quote, or each COMPLETE Italian expression, '
            'example or question, inside its language tag: <it>...</it>. Use ONE pair for the entire phrase '
            'including its final words and punctuation. Never put translated words or surrounding explanation '
            'inside Italian tags. Only if the learner explicitly requests another language, mark that phrase '
            'with <fr>...</fr> or <en>...</en>. Leave the default language untagged. '
            f'Example of the requested voice formatting: {example}')


def _untag(text, default):
    tokens = list(TAGS.finditer(text))
    stack, paired = [], set()
    for i, token in enumerate(tokens):
        language = token[2].lower()
        if not token[1]:
            stack.append((i, language))
        elif stack and stack[-1][1] == language:
            opening, _ = stack.pop()
            paired.update((opening, i))
    pieces, labels, explicit, stack, cursor = [], [], [], [], 0
    for i, token in enumerate(tokens):
        piece = text[cursor:token.start()]
        pieces.append(piece)
        labels.extend([stack[-1] if stack else default] * len(piece))
        explicit.extend([bool(stack)] * len(piece))
        if i in paired:
            if token[1]:
                stack.pop()
            else:
                stack.append(token[2].lower())
        cursor = token.end()
    pieces.append(text[cursor:])
    labels.extend([stack[-1] if stack else default] * (len(text) - cursor))
    explicit.extend([bool(stack)] * (len(text) - cursor))
    return ''.join(pieces), labels, explicit


def _plain(text, labels):
    """Remove presentation syntax while retaining each surviving character's voice."""
    def replace(pattern, group=None, flags=0):
        nonlocal text, labels
        for match in reversed(list(re.finditer(pattern, text, flags))):
            kept = match.group(group) if group is not None else ''
            kept_labels = labels[match.start(group):match.end(group)] if group is not None else []
            text = text[:match.start()] + kept + text[match.end():]
            labels = labels[:match.start()] + kept_labels + labels[match.end():]

    replace(r'\r(?=\n)')
    text = text.replace('\r', '\n')
    replace(r'(?m)^[ \t]*(?:```|~~~)[^\n]*$')
    replace(r'!?\[([^\]\n]+)\]\([^\n)]*\)', 1)
    replace(r'(?m)^[ \t]{0,3}#{1,6}[ \t]+')
    replace(r'(?m)^[ \t]*(?:\*{3,}|_{3,}|-{3,})[ \t]*$')
    replace(r'(?m)^[ \t]*(?:[-+*]|\d+[.)])[ \t]+')
    replace(r'(?m)^[ \t]*>[ \t]?')
    replace(r'`([^`]+)`', 1)
    replace(r'(\*\*|__)(\S(?:.*?\S)?)\1', 2, re.S)
    replace(r'(?<!\w)(\*|_)(\S(?:.*?\S)?)\1(?!\w)', 2, re.S)
    replace(r'[`*]+')
    start = len(text) - len(text.lstrip())
    end = len(text.rstrip())
    return text[start:end], labels[start:end]


def speech_text(text):
    """Remove supported voice tags and common Markdown, preserving paragraph breaks."""
    plain, labels, _ = _untag(text, 'fr')
    return _plain(plain, labels)[0]


def spoken_response(text, default_language, italian_phrases=(), italian_followup='', italian_reading='',
                    *, reading_language='it'):
    """Return display text plus a complete, ordered sequence of explicit voices.

    Quoted words may reuse the selected passage or a phrase from the reading.
    Explicit voice annotations take precedence over this match.
    """
    if default_language not in LANGUAGES or reading_language not in LANGUAGES:
        raise ValueError('Invalid speech language.')
    display, labels, explicit = _untag(text, default_language)
    known = {phrase.strip().casefold() for phrase in italian_phrases if isinstance(phrase, str) and phrase.strip()}
    start = None
    for i, (language, marked) in enumerate(zip(labels + [''], explicit + [False])):
        if language == reading_language and marked:
            if start is None:
                start = i
        elif start is not None:
            known.add(speech_text(display[start:i]).casefold())
            start = None
    if known or italian_reading:
        patterns = (r'«([^»]+)»', r'“([^”]+)”', r'"([^"\n]+)"', r'(?<!\w)\x27([^\x27\n]+)\x27(?!\w)',
                    r'\*\*([^*]+)\*\*', r'(?<!\*)\*([^*]+)\*(?!\*)', r'__([^_]+)__', r'`([^`]+)`')
        for pattern in patterns:
            for match in re.finditer(pattern, display):
                phrase = match[1].strip()
                from_reading = (italian_reading and any(character.isalpha() for character in phrase)
                                and re.search(r'(?<!\w)' + re.escape(phrase) + r'(?!\w)', italian_reading, re.I))
                if phrase.casefold() in known or from_reading:
                    for i in range(match.start(1), match.end(1)):
                        if not explicit[i]:
                            labels[i] = reading_language
    spoken, labels = _plain(display, labels)
    # This question comes from the application's Italian curriculum. Its known
    # language stays authoritative even if the model tagged only part of it.
    if italian_followup:
        for match in re.finditer(re.escape(italian_followup), spoken):
            labels[match.start():match.end()] = ['it'] * (match.end() - match.start())
    segments = []
    for character, language in zip(spoken, labels):
        if segments and segments[-1]['language'] == language:
            segments[-1]['text'] += character
        else:
            segments.append({'text': character, 'language': language})
    # Punctuation and whitespace have no voice of their own. Keep every
    # character, but avoid requesting a separate audio file for a closing quote.
    for i in range(len(segments) - 1, -1, -1):
        if len(segments) > 1 and not any(character.isalnum() for character in segments[i]['text']):
            punctuation = segments.pop(i)['text']
            if i:
                segments[i - 1]['text'] += punctuation
            elif segments:
                segments[0]['text'] = punctuation + segments[0]['text']
    for i in range(len(segments) - 1, 0, -1):
        if segments[i]['language'] == segments[i - 1]['language']:
            segments[i - 1]['text'] += segments.pop(i)['text']
    if len(segments) > MAX_SEGMENTS:
        segments = [{'text': spoken, 'language': default_language}] if spoken else []
    return display.strip(), segments


def validate_speech_segments(text, segments):
    """Accept saved voice metadata only when it covers exactly the feedback text."""
    if not isinstance(segments, list) or len(segments) > MAX_SEGMENTS:
        raise ValueError('Invalid speech segments.')
    clean = []
    for segment in segments:
        if (not isinstance(segment, dict) or set(segment) != {'text', 'language'}
                or not isinstance(segment['language'], str) or segment['language'] not in LANGUAGES
                or not isinstance(segment['text'], str) or not segment['text'].strip()
                or len(segment['text']) > 12000 or '\0' in segment['text']):
            raise ValueError('Invalid speech segment.')
        clean.append(dict(segment))
    joined = ''.join(segment['text'] for segment in clean)
    if len(joined) > 12000 or joined != speech_text(text):
        raise ValueError('Speech segments must cover the feedback exactly.')
    return clean
