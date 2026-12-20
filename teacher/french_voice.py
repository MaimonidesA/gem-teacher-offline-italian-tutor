"""Clear, paced French speech for translations, vocabulary and explanations."""
from dataclasses import replace
from pathlib import Path
import re
import unicodedata


_WORD = re.compile(r"""[\s«“‘"'(]*([^\W\d_]+(?:[-'’‑][^\W\d_]+)*)[\s»”’"').,!?;:…]*""")


def french_word(text):
    """Keep lexical apostrophes, hyphens and accents, ignoring surrounding quotes."""
    match = _WORD.fullmatch(text)
    return match[1].replace('‑', '-') if match else None


def french_model(path):
    """Expose the SIWIS and legacy UPMC models' phoneme durations to Piper.

    The pinned export declares its rounded duration tensor as ONNX GraphProto
    value_info (field 13). Like the Nicola reader, expose that declaration as
    an output (field 12) in memory. Leave other exports and the file untouched.
    """
    if Path(path).stat().st_size not in (63_201_294, 76_733_615):
        return path
    declaration = b'\x6a\x34\x0a\x0e/Ceil_output_0'
    model = Path(path).read_bytes()
    if model.count(declaration) != 1:
        return path
    return model.replace(declaration, b'\x62' + declaration[1:])


def _pause_cut(chunk):
    """Cut only inside verified quiet audio in the colon's timed pause."""
    marks = chunk.phoneme_alignments
    samples = chunk.audio_float_array
    if not marks or sum(int(m.num_samples) for m in marks) != len(samples):
        return None
    colon = next((i for i, m in enumerate(marks) if m.phoneme == ':'), None)
    if not colon or colon + 2 >= len(marks) or marks[colon + 1].phoneme != ' ':
        return None
    start = sum(int(m.num_samples) for m in marks[:colon])
    end = start + int(marks[colon].num_samples + marks[colon + 1].num_samples)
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


def _word_audio(voice, word, delivery):
    """Use sentence-final prosody without playing the spoken lead-in."""
    lead = 'Le mot est' if delivery.speaker_id is None else 'Répétez après moi'
    for prefix in (lead, 'Vous avez dit'):
        chunks = list(voice.synthesize(f'{prefix} : {word}.', syn_config=delivery, include_alignments=True))
        if len(chunks) != 1 or not chunks[0].phoneme_alignments:
            break
        chunk = chunks[0]
        cut = _pause_cut(chunk)
        if cut is not None:
            # Piper normalizes the entire sentence. A louder prefix can leave
            # short words like "ou" almost inaudible, so level just the word.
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
    rate = voice.config.sample_rate
    wav.setparams((1, 2, rate, 0, 'NONE', ''))
    # Guard the first and last sounds on devices that take time to start playback.
    pad = bytes(2 * round(rate * .08))
    audio = _word_audio(voice, word, delivery) if word else None
    if audio is None:
        # If timings are missing or unclear, read just the word directly.
        chunks = voice.synthesize(word + '.' if word else text, syn_config=delivery)
        pause = bytes(2 * round(rate * .14))
        audio = pause.join(c.audio_int16_bytes for c in chunks)
    if not audio:
        raise RuntimeError("Piper n’a pas produit d’audio.")
    wav.writeframes(pad + audio + pad)
