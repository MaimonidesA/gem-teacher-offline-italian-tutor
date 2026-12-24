"""Local Italian Kokoro narration with the model's own phoneme durations."""
import json
import re
import wave
from pathlib import Path

if __package__:
    from .italian_dialogue import dialogue_reading, turns, voice_style
    from .story_voice import narration_phrases, narration_text, word_timings
else:  # The isolated speech worker runs outside the teacher package.
    from italian_dialogue import dialogue_reading, turns, voice_style
    from story_voice import narration_phrases, narration_text, word_timings


RATE = 24000
FRAME = 600  # Kokoro's duration predictor runs at 40 Hz.
MAX_PHONES = 510  # Two of 512 positions are the start and end markers.
SPEED = 1.055  # About 145 words per minute on mixed Italian prose and dialogue.


def _with_durations(model):
    """Expose the existing cumulative duration tensor of the pinned ONNX export.

    GraphProto.value_info (field 13) and GraphProto.output (field 12) both
    contain ValueInfoProto. Move this one declaration between them by changing
    its wire tag in memory, leaving every operation and weight untouched.
    This avoids shipping a second model or the ONNX editing package.
    """
    declaration = b'\x6a\x2e\x0a\x18/encoder/CumSum_output_0'
    if model.count(declaration) != 1:
        raise ValueError('Unsupported Nicola model. Reinstall the pinned ONNX export.')
    return model.replace(declaration, b'\x62' + declaration[1:])


def _chunks(phrase, phonemize):
    """Keep punctuation and original transcript indexes across long sentences."""
    phones = phonemize(narration_text(phrase.text))[0]
    if not phones:
        raise ValueError('No pronounceable text for Nicola.')
    if len(phones) <= MAX_PHONES:
        yield phrase, phones
        return
    gaps = list(re.finditer(r'\s+', phrase.text))
    if not gaps:
        raise ValueError('A single word exceeds the narrator input limit.')
    middle = len(phrase.text) / 2
    commas = [g for g in gaps if phrase.text[g.start() - 1] in ',;:'
              and abs(g.start() - middle) < middle / 2]
    cut = min(commas or gaps, key=lambda gap: abs(gap.start() - middle))
    left = phrase.text[:cut.start()]
    yield from _chunks(phrase._replace(text=left, pause_after=.18 if commas else .09), phonemize)
    yield from _chunks(phrase._replace(text=phrase.text[cut.end():],
                                     start_index=phrase.start_index + len(left.split())), phonemize)


def _delivery(text, phonemize):
    """Keep short sentences in context, with separate takes for dialogue turns."""
    starts = set()
    offset = 0
    for line in text.splitlines():
        starts.add(offset)
        offset += len(line.split())
    previous = None
    buffer = []
    for sentence in narration_phrases(text):
        for phrase, phones in _chunks(sentence, phonemize):
            if previous:
                # Combine the phonemes after eSpeak has preserved the terminal
                # punctuation of each individual sentence.
                if (phrase.start_index not in starts and not phrase.text.startswith(('–', '—', '-'))
                        and previous.pause_after >= .2 and len(buffer) + len(phones) < 200):
                    previous = previous._replace(text=previous.text + ' ' + phrase.text,
                                                 pause_after=phrase.pause_after)
                    buffer.extend([' ', *phones])
                    continue
                yield previous, buffer
            previous, buffer = phrase, phones
    if previous:
        yield previous, buffer


def _takes(text, phonemize, previous_roles, book_id=None):
    if previous_roles is None:
        for phrase, phones in _delivery(text, phonemize):
            yield phrase, phones, 'narrator'
        return
    for fragment, offset, role, gap in turns(text, previous_roles, book_id):
        for phrase, phones in _delivery(fragment, phonemize):
            yield phrase._replace(start_index=offset + phrase.start_index,
                                  pause_after=phrase.pause_after or gap), phones, role


def _sample_counts(ends, token_count, samples):
    """Convert cumulative 40 Hz frame positions into exact 24 kHz lengths."""
    cursor = 0
    counts = []
    for frame in ends:
        end = int(frame) * FRAME
        if end <= cursor:
            raise ValueError('Nicola duration frames must increase.')
        counts.append(end - cursor)
        cursor = end
    if len(counts) != token_count or cursor != samples:
        raise ValueError('Nicola audio and duration frames disagree.')
    return counts


class NicolaVoice:
    def __init__(self, model_path, options, providers=None):
        import numpy as np
        import onnxruntime
        from piper.phonemize_espeak import EspeakPhonemizer

        model = Path(model_path)
        self.vocab = json.loads(model.with_name('tokenizer.json').read_text('utf-8'))['model']['vocab']
        self.styles = np.fromfile(model.with_name('im_nicola.bin'), dtype='<f4').reshape(MAX_PHONES, 256)
        self.sara_file = model.with_name('if_sara.bin')
        self.sara = None
        self.espeak = EspeakPhonemizer()
        self.session = onnxruntime.InferenceSession(
            _with_durations(model.read_bytes()), sess_options=options,
            providers=providers or ['CPUExecutionProvider'])

    def phonemize(self, text):
        # Kokoro represents Italian affricates with one token each.
        phones = ' '.join(''.join(p) for p in self.espeak.phonemize('it', text)).strip()
        for pair, symbol in [('ts', 'ʦ'), ('dz', 'ʣ'), ('tʃ', 'ʧ'), ('dʒ', 'ʤ')]:
            phones = phones.replace(pair, symbol)
        return [[c for c in phones if c in self.vocab]]

    def _render(self, phones, scale, role, book_id=None):
        import numpy as np

        blend, duration = voice_style(role, book_id)
        style = self.styles[[len(phones) - 1]]
        if blend:
            if self.sara is None:
                self.sara = np.fromfile(self.sara_file, dtype='<f4').reshape(MAX_PHONES, 256)
            style = style * (1 - blend) + self.sara[[len(phones) - 1]] * blend
        ids = [0, *(self.vocab[p] for p in phones), 0]
        audio, ends = self.session.run(['waveform', '/encoder/CumSum_output_0'], {
            'input_ids': np.array([ids], dtype=np.int64),
            'style': style,
            'speed': np.array([SPEED / (scale * duration)], dtype=np.float32),
        })
        audio = audio.ravel()
        counts = _sample_counts(ends.ravel(), len(ids), len(audio))
        voiced = np.flatnonzero(np.abs(audio) > .008)
        if not len(voiced) or not np.isfinite(audio).all():
            raise ValueError('Nicola produced invalid audio.')
        # Remove only quiet padding inside the two model boundary markers.
        # Keep a guard around soft attacks and releases, including fricatives.
        lead = int(voiced[0])
        tail = len(audio) - int(voiced[-1]) - 1
        head_cut = min(counts[0], max(0, lead - 720))
        tail_cut = min(counts[-1], max(0, tail - 960))
        counts[0] -= head_cut
        counts[-1] -= tail_cut
        samples = zip(['^', *phones, '$'], counts)
        return audio[head_cut:len(audio) - tail_cut], samples, lead - head_cut, tail - tail_cut

    def write(self, text, output, length_scale=1.0, *, previous_roles=None, book_id=None):
        import numpy as np

        def spoken(value):
            return self.phonemize(dialogue_reading(value, book_id))

        parts, words = [], []
        cursor = rest = previous_tail = 0
        for phrase, phones, role in _takes(text, spoken, previous_roles, book_id):
            sound, samples, lead, tail = self._render(phones, length_scale * phrase.length_scale, role, book_id)
            gap = max(0, round(rest * RATE) - previous_tail - lead)
            if gap:
                parts.append(np.zeros(gap, dtype=np.float32))
                cursor += gap
            words.extend(word_timings(phrase.text, spoken, samples, RATE,
                                      frame_offset=cursor, token_offset=phrase.start_index))
            parts.append(sound)
            cursor += len(sound)
            previous_tail, rest = tail, phrase.pause_after
        if not parts:
            raise ValueError('No pronounceable text for Nicola.')
        # Use a single gain for the page to preserve changes of emphasis.
        pcm = np.concatenate(parts)
        pcm *= 31000 / np.max(np.abs(pcm))
        with wave.open(str(output), 'wb') as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(RATE)
            wav.writeframes(pcm.astype('<i2').tobytes())
        return words
