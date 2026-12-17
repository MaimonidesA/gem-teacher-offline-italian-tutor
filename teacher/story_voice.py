"""Italian audiobook phrasing and measured word boundaries."""
from dataclasses import replace
import re
from typing import NamedTuple

# Italian stress, length, vowel quality and glides vary with nearby words.
_PHONE_KEY = str.maketrans('ɾɛɔɪʊj', 'reoiui', 'ˈˌːʲ')
_BOUNDARIES = ' ^$.,:;?!'
_ABBREVIATION = re.compile(r'(?:[A-Z]|(?:[A-Z]\.)+[A-Z]|(?i:sig|sigg|dott|prof|ing|n|pag|cap|es|dr|mr|mrs))\.$')
_DASH = ('–', '—', '-')


class NarrationPhrase(NamedTuple):
    text: str
    start_index: int   # Original whitespace token, including punctuation.
    pause_after: float  # Desired total pause in seconds, including model silence.
    length_scale: float  # Multiplier on duration, not playback pitch.


def narration_phrases(text):
    """Keep punctuation at the end of each line of dialogue.

    eSpeak strips even question and exclamation marks before a blank line.
    Separating the paragraphs first also lets us distinguish a speaker change
    from a short attribution ('– disse lui') or a hesitation.
    """
    tokens = list(re.finditer(r'\S+', text))
    phrases = []
    start = 0
    attribution = False
    for i, token in enumerate(tokens):
        last = i + 1 == len(tokens)
        paragraph = not last and '\n' in text[token.end():tokens[i + 1].start()]
        word = token[0].rstrip("»”’\"')")
        if not (last or paragraph or word.endswith(('?', '!', '…')) or
                word.endswith('.') and not _ABBREVIATION.fullmatch(word)):
            continue
        fragment = text[tokens[start].start():token.end()]
        if not any(c.isalnum() for c in fragment):
            continue
        dash = not last and tokens[i + 1][0] in _DASH
        tag = dash and not paragraph and i + 2 < len(tokens) and tokens[i + 2][0][0].islower()
        hesitation = word.endswith(('…', '...'))
        if last:
            pause = 0
        elif tag:
            pause = .20
        elif paragraph:
            pause = .40 if dash else .52
        elif hesitation:
            pause = .42
        else:
            pause = .30 if dash else .34
        # A longer thought needs a little more breathing room.
        if pause:
            pause += min(.07, len(fragment) / 2300)
        scale = 1.0
        if attribution:
            scale = .96
        elif hesitation:
            scale = 1.05
        elif word.endswith('!'):
            scale = .97
        elif word.endswith('?'):
            scale = 1.025
        elif len(fragment) > 160:
            scale = 1.015
        phrases.append(NarrationPhrase(fragment, start, pause, scale))
        start, attribution = i + 1, tag
    return phrases


def narration_text(text):
    # eSpeak otherwise joins the words on either side of an ellipsis and
    # reads layout marks in verse and glossaries as "barra" or "uguale".
    text = re.sub(r'(?<!\S)[/=](?!\S)|…', ',', text)
    return re.sub(r'\b(?:NON|DAL)\b', lambda match: match[0].lower(), text)


def word_timings(text, phonemize, samples, sample_rate, *, frame_offset=0, token_offset=0):
    """Map utterance phone boundaries to transcript tokens, including expansions.

    Isolated phonemization tells us how many spoken words each written token
    represents. Only the full utterance supplies durations and pronunciation.
    Never estimate boundaries if the two streams do not agree.
    """
    spans, phones = [], []
    start = None
    cursor = frame_offset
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
    for index, token in enumerate(text.split(), token_offset):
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


def _quiet_frames(audio, rate):
    """Measure edge silence in 5 ms windows, ignoring low-level background noise."""
    size = max(1, round(rate * .005))
    for i in range(0, len(audio), size):
        frame = audio[i:i + size]
        if sum(float(x) ** 2 for x in frame) > .0001 * len(frame):
            return i
    return len(audio)


def write_narration(wav, voice, text, config):
    """Render Piper phrases at native pitch and place word marks on the final WAV."""
    words = []
    rest = tail = 0
    for phrase in narration_phrases(text):
        delivery = replace(config, length_scale=config.length_scale * phrase.length_scale)
        samples = []
        origin = None
        for chunk in voice.synthesize(narration_text(phrase.text), syn_config=delivery, include_alignments=True):
            rate = chunk.sample_rate
            if not wav.getnframes():
                wav.setframerate(rate)
                wav.setsampwidth(chunk.sample_width)
                wav.setnchannels(chunk.sample_channels)
            if origin is None:
                # Count the voice's own pauses on both sides of the join. Keep
                # the source audio intact, adding only the missing quiet frames.
                extra = round(rest * rate) - tail - _quiet_frames(chunk.audio_float_array, rate)
                if extra > 0:
                    wav.writeframes(b'\0' * (extra * chunk.sample_width * chunk.sample_channels))
                origin = wav.getnframes()
            wav.writeframes(chunk.audio_int16_bytes)
            tail = _quiet_frames(chunk.audio_float_array[::-1], rate)
            samples.extend((p.phoneme, int(p.num_samples)) for p in chunk.phoneme_alignments or ())
        if origin is None:
            raise RuntimeError("Piper n’a pas produit d’audio.")
        if sum(n for _, n in samples) == wav.getnframes() - origin:
            words.extend(word_timings(phrase.text, voice.phonemize, samples, rate,
                                      frame_offset=origin, token_offset=phrase.start_index))
        rest = phrase.pause_after
    return words
