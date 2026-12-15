"""Use the Italian narrator's measured phoneme lengths for read-along."""
import re

# Italian stress, length, vowel quality and glides vary with nearby words.
_PHONE_KEY = str.maketrans('ɾɛɔɪʊj', 'reoiui', 'ˈˌːʲ')
_BOUNDARIES = ' ^$.,:;?!'


def narration_text(text):
    # eSpeak otherwise joins the words on either side of an ellipsis and
    # reads layout marks in verse and glossaries as "barra" or "uguale".
    text = re.sub(r'(?<!\S)[/=](?!\S)|…', ',', text)
    return re.sub(r'\b(?:NON|DAL)\b', lambda match: match[0].lower(), text)


def word_timings(text, phonemize, samples, sample_rate):
    """Map utterance phone boundaries to transcript tokens, including expansions.

    Isolated phonemization tells us how many spoken words each written token
    represents. Only the full utterance supplies durations and pronunciation.
    Never estimate boundaries if the two streams do not agree.
    """
    spans, phones = [], []
    start = None
    cursor = 0
    for phone, length in samples:
        if phone in _BOUNDARIES:
            if start is not None:
                spans.append((start, cursor, ''.join(phones).translate(_PHONE_KEY)))
                phones.clear()
                start = None
        else:
            if start is None:
                start = cursor
            phones.append(phone)
        cursor += int(length)
    if start is not None:
        spans.append((start, cursor, ''.join(phones).translate(_PHONE_KEY)))
    words = []
    offset = 0
    for index, token in enumerate(text.split()):
        if not any(c.isalnum() for c in token):
            continue
        expected = [part.translate(_PHONE_KEY) for sentence in phonemize(narration_text(token))
                    for part in re.findall(f'[^{_BOUNDARIES}]+', ''.join(sentence))]
        count = len(expected)
        if not count or [span[2] for span in spans[offset:offset + count]] != expected:
            return []
        first, last = spans[offset][0], spans[offset + count - 1][1]
        if last <= first:
            return []
        words.append({'index': index, 'text': token, 'start': first / sample_rate, 'end': last / sample_rate})
        offset += count
    return words if offset == len(spans) else []
