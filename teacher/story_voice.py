"""Italian audiobook phrasing and measured word boundaries."""
from dataclasses import replace
import re
from typing import NamedTuple

# Italian stress, length, vowel quality and glides vary with nearby words.
_BOUNDARIES = ' ^$.,:;?!'
_PHONE_KEY = str.maketrans('ɾɛɔɪʊjw', 'reoiuiu', 'ˈˌːʲ' + _BOUNDARIES)
_ABBREVIATION = re.compile(r'(?:[A-Z]|(?:[A-Z]\.)+[A-Z]|(?i:sig|sigg|dott|prof|ing|n|pag|cap|es|dr|mr|mrs))\.$')
_DASH = ('–', '—', '-')
# Speech-only spellings keep eSpeak from spelling out "Mc" or pronouncing
# silent English vowels. The reader and the teacher keep the printed names.
_READ_AS = {
    'NON': 'non', 'DAL': 'dal', 'McGonagall': 'Macgonagall', 'Snape': 'Sneip',
    'Granger': 'Grèinger', 'Voldemort': 'Voldemòrt', 'Weasley': 'Wìsli',
    'Neville': 'Nèvil', 'Moody': 'Mùdi', 'Tracey': 'Trèisi', 'Riddle': 'Ridol',
}
_SPELLINGS = re.compile(r'\b(?:' + '|'.join(_READ_AS) + r')\b')
_NUMBERS = re.compile(r'(?<=\d)(?:¾|,\d{4,}\b)')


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
            pause = .40 if dash or tokens[i + 1][0].startswith('«') else .52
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


def _read_number(match):
    part = match[0]
    if part == '¾':
        return ' e tre quarti'
    # eSpeak can drop the first digits of a long decimal fraction.
    return ' virgola ' + ' '.join(part[1:])


def _context_readings(text):
    """Resolve ambiguous signs without changing the number of printed tokens."""
    text = re.sub(r'(?<=\d )=(?=\s)', 'uguale', text)
    return re.sub(r'(?<=\d)°(?=\s+percentile\b)', 'º', text)


def _pronounce(text):
    # eSpeak otherwise joins the words on either side of an ellipsis and
    # reads layout marks in verse and glossaries as "barra" or "uguale".
    text = re.sub(r'(?<!\S)[/=](?!\S)|…', ',', text.replace('×', ' per '))
    text = _NUMBERS.sub(_read_number, text)
    return _SPELLINGS.sub(lambda match: _READ_AS[match[0]], text)


def narration_text(text):
    return _pronounce(_context_readings(text))


def word_timings(text, phonemize, samples, sample_rate, *, frame_offset=0, token_offset=0):
    """Map utterance phone boundaries to transcript tokens, including expansions.

    Italian eSpeak sometimes joins words like "tutto quanto" or expands one
    number into several words. Match each token's phonemes in order, ignoring
    the model's spaces. Only use durations from the actual utterance.
    """
    phones, spans = [], []
    prefix = None
    cursor = frame_offset
    for phone, length in samples:
        end = cursor + int(length)
        if phone in _BOUNDARIES:
            prefix = None
        elif phone in 'ˈˌ':
            prefix = cursor
        elif key := phone.translate(_PHONE_KEY):
            phones.append(key)
            spans.append((cursor if prefix is None else prefix, end))
            prefix = None
        elif spans:
            spans[-1] = (spans[-1][0], end)
        cursor = end
    stream = ''.join(phones)
    words = []
    offset = 0
    readings = _context_readings(text).split()
    for i, (token, reading) in enumerate(zip(text.split(), readings, strict=True)):
        lexical = any(c.isalnum() for c in token)
        # Spoken operators occupy time even though the UI skips punctuation.
        if not lexical and reading == token and token not in ('&', '$', '+', '×', '%'):
            continue
        expected = ''.join(''.join(seq) for seq in phonemize(_pronounce(reading))).translate(_PHONE_KEY)
        if not expected or not stream.startswith(expected, offset):
            return []
        first = spans[offset][0]
        offset += len(expected)
        if not lexical:
            continue
        last = spans[offset - 1][1]
        if last <= first:
            return []
        words.append({'index': i + token_offset, 'text': token, 'start': first / sample_rate, 'end': last / sample_rate})
    return words if offset == len(stream) else []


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
