"""The voices, in a process of their own: requests come in as JSON lines, WAV files go out.

Piper and its libraries stay in their own folder and never meet the code of the teacher.
"""
from collections import OrderedDict, namedtuple
from dataclasses import replace
from pathlib import Path
import hashlib
import json
import os
import re
import sys
import unicodedata
import wave

RATE = 22050        # samples per second in every voice we use
MARGIN = .025       # louder than this is speech

# How a voice speaks. `word` and `sentence`: length, liveliness and rhythm. `leads`: short sentences said before
# a lone word, and then cut away at `stop`, so that the word gets the melody of an ending. `lone`: what is a lone word.
# `edge` and `gap`: seconds of silence around the whole and between two sentences.
Manner = namedtuple("Manner", "word sentence lone leads stop edge gap")
LONE = r"""[\s«“‘"'(]*([^\W\d_]+(?:[-'’‑][^\W\d_]+)*{})[\s»”’"').,!?;:…]*"""
MANNERS = {
    "fr-siwis": Manner((1.10, .45, .65), (1.10, .48, .48), LONE.format(""), ("Le mot est :", "Vous avez dit :"), ":", .08, .14),
    "en-cori": Manner((1.20, .45, .60), (1.43, .47, .64), LONE.format(r"(?:[ \t]+[^\W\d_]+(?:[-'’‑][^\W\d_]+)*)?"),
                      ("[[ðɪs.]]", "[[wˈɜːd.]]"), ".", .12, .16)}
PLAIN = Manner(None, (1, None, None), None, (), "", .05, .10)


def timed(path):
    """The model with the length of each sound as a second result. Both files know it but do not show it."""
    model = Path(path).read_bytes()
    known = hashlib.sha256(model).hexdigest()
    if known == "641d1ab097da2b81128c076810edb052b385decc8be3381814802a64a73baf99":         # SIWIS: turn a note into a result
        note = b"\x6a\x34\x0a\x0e/Ceil_output_0"
        return model.replace(note, b"\x62" + note[1:])
    if known == "1899f98e5fb8310154f3c2973f4b8a929ba7245e722b3d3a85680b833d95f10d":         # Cori: add a result to the graph
        result = b"\x62\x10\x0a\x0e/Ceil_output_0"
        return b"".join((model[:19], bytes([model[19] + len(result)]), memoryview(model)[20:-4], result, model[-4:]))
    return model


def after_pause(chunk, stop):
    """Where the lone word starts: in the middle of the real silence after the lead."""
    marks, sound = chunk.phoneme_alignments, chunk.audio_float_array
    if not marks or sum(int(m.num_samples) for m in marks) != len(sound):
        return None
    at = next((i for i, m in enumerate(marks) if m.phoneme == stop), 0)
    if not at or at + 2 >= len(marks) or marks[at + 1].phoneme != " ":
        return None
    start = sum(int(m.num_samples) for m in marks[:at])
    end = start + int(marks[at].num_samples + marks[at + 1].num_samples)
    step = round(chunk.sample_rate * .01)
    if len(sound) - end < 6 * step or not (abs(sound[end:]) > MARGIN).any():
        return None
    cut, quiet, longest = None, 0, 0
    for i in range(start, end - step + 1, step):
        quiet = quiet + 1 if (sound[i:i + step] ** 2).mean() < .008 ** 2 else 0
        if quiet >= 3 and quiet > longest:
            cut, longest = i + step - min(quiet // 2, 8) * step, quiet
    return cut


def lone_word(voice, word, manner, config):
    """A single word with the melody of the end of a sentence, or None if the cut is not clean."""
    for lead in manner.leads:
        chunks = list(voice.synthesize(f"{lead} {word}.", syn_config=config, include_alignments=True))
        cut = after_pause(chunks[0], manner.stop) if len(chunks) == 1 else None
        if cut is not None:
            sound = chunks[0].audio_float_array[cut:]
            return sound * min(4, .9 / abs(sound).max())        # a loud lead can leave the word too soft
    return None


def speak(voice, name, text, rate, last):
    """The sound of one piece of text, without silence around it."""
    import numpy as np
    from piper import SynthesisConfig
    manner, text = MANNERS.get(name, PLAIN), unicodedata.normalize("NFC", text).strip()
    word = manner.lone and re.fullmatch(manner.lone, text)
    length, noise, rhythm = manner.word if word else manner.sentence
    config = SynthesisConfig(length_scale=min(2., rate * length), noise_scale=noise, noise_w_scale=rhythm, normalize_audio=True)
    sound = lone_word(voice, word[1].replace("‑", "-"), manner, config) if word else None
    if sound is None:
        if name == "fr-siwis":
            text = re.sub(r"\bphrases?[ \u00a0]+en\b", "phrase-en", text, flags=re.I)       # SIWIS drops the /z/ here
        if text[-1].isalnum():
            text += "." if last else ","        # a stop protects the last consonant, a comma keeps the voice up
        pause = np.zeros(round(RATE * manner.gap), "float32")
        pieces = [piece for chunk in voice.synthesize(text, syn_config=config) for piece in (chunk.audio_float_array, pause)]
        sound = np.concatenate(pieces[:-1])
    loud = np.flatnonzero(abs(sound) > MARGIN / 6)          # leave room for a soft first consonant and for the last breath
    return sound[max(0, loud[0] - RATE // 16):loud[-1] + RATE // 12] if len(loud) else sound


def main():
    import numpy as np
    import onnxruntime
    from piper import PiperVoice
    from piper.config import PiperConfig
    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = int(os.environ["VOICE_THREADS"])
    options.inter_op_num_threads = 1
    options.add_session_config_entry("session.intra_op.allow_spinning", "0")        # leave the processor to the model between two sentences
    voices = OrderedDict()

    def voice(path):
        if path not in voices:
            while len(voices) >= 3:
                voices.popitem(last=False)
            config = PiperConfig.from_dict(json.loads(Path(path + ".json").read_text(encoding="utf-8")))
            voices[path] = PiperVoice(config=config, session=onnxruntime.InferenceSession(timed(path), sess_options=options,
                                                                                          providers=["CPUExecutionProvider"]))
        voices.move_to_end(path)
        return voices[path]

    print(json.dumps({"ready": True}), flush=True)
    for line in sys.stdin:
        try:
            request = json.loads(line)
            parts, edge, sounds = request["parts"], 0, []
            for i, (path, text) in enumerate(parts):
                name = Path(path).stem
                edge = max(edge, MANNERS.get(name, PLAIN).edge)
                sounds += [speak(voice(path), name, text, request["rate"], i == len(parts) - 1), np.zeros(RATE // 25, "float32")]
            silence = np.zeros(round(RATE * edge), "float32")
            sound = np.concatenate([silence, *sounds, silence])
            with wave.open(request["output"], "wb") as wav:
                wav.setparams((1, 2, RATE, 0, "NONE", ""))
                wav.writeframes((np.clip(sound, -1, 1) * 32767).astype("<i2").tobytes())
            print(json.dumps({"ok": True}), flush=True)
        except Exception as error:
            print(json.dumps({"error": repr(error)}), flush=True)


if __name__ == "__main__":
    main()
