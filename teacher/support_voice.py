"""Paced French and British English speech for translations and explanations."""
from dataclasses import replace
import hashlib
from pathlib import Path
import re
import unicodedata


_WORD = r"[^\W\d_]+(?:[-'’‑][^\W\d_]+)*"
_QUOTED = r"""[\s«“‘"'(]*({})[\s»”’"').,!?;:…]*"""
_FRENCH = re.compile(_QUOTED.format(_WORD))
_ENGLISH = re.compile(_QUOTED.format(rf"{_WORD}(?:[ \t]+{_WORD})?"))


def french_word(text):
    """Keep lexical apostrophes, hyphens and accents, ignoring surrounding quotes."""
    match = _FRENCH.fullmatch(text)
    return match[1].replace('‑', '-') if match else None


def timed_model(path):
    """Expose the pinned models' existing phoneme durations in memory.

    SIWIS, UPMC and Jenny declare the duration tensor as GraphProto value_info
    (field 13). Change it to output (field 12). Cori needs a new output
    declaration, like the Giorgio narrator. Leave other exports untouched.
    """
    if Path(path).stat().st_size not in (63_201_294, 76_733_615, 63_531_379):
        return path
    model = Path(path).read_bytes()
    if len(model) == 63_531_379:
        if hashlib.sha256(model).hexdigest() != '1899f98e5fb8310154f3c2973f4b8a929ba7245e722b3d3a85680b833d95f10d':
            return path
        output = b'\x62\x10\x0a\x0e/Ceil_output_0'
        # The first graph length byte has room for the 18 extra bytes in this export.
        return b''.join((model[:19], bytes([model[19] + len(output)]), memoryview(model)[20:-4], output, model[-4:]))
    declaration = b'\x6a\x34\x0a\x0e/Ceil_output_0'
    if model.count(declaration) != 1:
        return path
    return model.replace(declaration, b'\x62' + declaration[1:])


def _pause_cut(chunk, boundary=':'):
    """Cut only inside verified quiet audio in the lead-in's timed pause."""
    marks = chunk.phoneme_alignments
    samples = chunk.audio_float_array
    if not marks or sum(int(m.num_samples) for m in marks) != len(samples):
        return None
    stop = next((i for i, m in enumerate(marks) if m.phoneme == boundary), None)
    if not stop or stop + 2 >= len(marks) or marks[stop + 1].phoneme != ' ':
        return None
    start = sum(int(m.num_samples) for m in marks[:stop])
    end = start + int(marks[stop].num_samples + marks[stop + 1].num_samples)
    # The predicted boundary alone can include the release of the previous
    # vowel. Keep a little room before quiet consonants such as f and s.
    frame = max(1, round(chunk.sample_rate * .01))
    if len(samples) - end < 6 * frame or not any(abs(float(x)) > .025 for x in samples[end:]):
        return None  # The word itself must be audible after the pause.
    longest = quiet = 0
    cut = None
    for i in range(start, end - frame + 1, frame):
        block = samples[i:i + frame]
        quiet = quiet + frame if sum(float(x)**2 for x in block) < frame * .008**2 else 0
        if quiet >= 3 * frame and quiet > longest:
            longest = quiet
            cut = i + frame - min(quiet // 2, 8 * frame)
    return cut


def _word_audio(voice, word, delivery, prefixes, boundary):
    """Use sentence-final prosody without playing the spoken lead-in."""
    for prefix in prefixes:
        chunks = list(voice.synthesize(f'{prefix} {word}.', syn_config=delivery, include_alignments=True))
        if len(chunks) != 1 or not chunks[0].phoneme_alignments:
            break
        chunk = chunks[0]
        cut = _pause_cut(chunk, boundary)
        if cut is not None:
            # Piper normalizes the entire sentence. A louder prefix can leave
            # short words almost inaudible, so level just the word.
            samples = chunk.audio_float_array[cut:]
            peak = max(float(samples.max()), -float(samples.min()))
            gain = min(4.0, .90 / peak)
            return (samples * (32767 * gain)).astype('<i2').tobytes()
    return None


def write_french(wav, voice, text, config):
    """Keep the learner's speed control and give French consonants room."""
    text = unicodedata.normalize('NFC', text)
    word = french_word(text)
    # UPMC uses a speaker ID and its own duration settings. Applying SIWIS's
    # reduced duration noise to that voice can make it race through sentences.
    delivery = config
    if word or config.speaker_id is None:
        delivery = replace(config, length_scale=min(2.0, config.length_scale * 1.10),
                           noise_scale=.45 if word else .48, noise_w_scale=.65 if word else .48)
    if not word and config.speaker_id is None:
        # SIWIS drops the /z/ in “une phrase en italien”. Ask eSpeak to link
        # the sounds, with a single /z/ even in the plural. Speech only.
        text = re.sub(r'\bphrases?[ \u00a0]+en\b', 'phrase-en', text, flags=re.I)
    lead = 'Le mot est' if delivery.speaker_id is None else 'Répétez après moi'
    _write_paced(wav, voice, text, delivery, word, (lead + ' :', 'Vous avez dit :'), ':', .08, .14)


def write_english(wav, voice, text, config, *, cori):
    """Keep short vocabulary clear and give full explanations a listening pace."""
    text = unicodedata.normalize('NFC', text).strip()
    match = _ENGLISH.fullmatch(text)
    word = match[1].replace('‑', '-') if match else None
    # A terminal pause helps Piper finish the last consonant of a fragment.
    if text and text[-1].isalnum():
        text += '.'
    delivery = replace(config, length_scale=min(2.0, config.length_scale * (1.20 if word else 1.43)),
                       noise_scale=.45 if word else .47, noise_w_scale=.60 if word else .64)
    # Cori runs words together after a colon. A raw phoneme block keeps the
    # full stop after "this" or "word" inside the same timed Piper utterance.
    prefixes = ('[[ðɪs.]]', '[[wˈɜːd.]]') if cori else ('Please repeat:', 'The word is:')
    _write_paced(wav, voice, text, delivery, word, prefixes, '.' if cori else ':', .12, .16)


def _write_paced(wav, voice, text, delivery, word, prefixes, boundary, padding, gap):
    rate = voice.config.sample_rate
    wav.setparams((1, 2, rate, 0, 'NONE', ''))
    # Guard the first and last sounds on devices that take time to start playback.
    pad = bytes(2 * round(rate * padding))
    audio = _word_audio(voice, word, delivery, prefixes, boundary) if word else None
    if audio is None:
        # If timings are missing or unclear, read just the word directly.
        chunks = voice.synthesize(word + '.' if word else text, syn_config=delivery)
        pause = bytes(2 * round(rate * gap))
        audio = pause.join(c.audio_int16_bytes for c in chunks)
    if not audio:
        raise RuntimeError("Piper n’a pas produit d’audio.")
    wav.writeframes(pad + audio + pad)
