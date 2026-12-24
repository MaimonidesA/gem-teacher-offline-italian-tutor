"""Isolated, persistent Piper runtime. JSON lines in/out; never imports another app."""
import json
import os
import sys
import wave
from collections import OrderedDict


def thread_count():
    """Keep voice generation small enough to share a laptop with the teacher."""
    requested = os.environ.get("PARLIAMO_PIPER_THREADS", "2")
    try:
        return max(1, min(8, os.cpu_count() or 1, int(requested)))
    except ValueError as exc:
        raise ValueError("PARLIAMO_PIPER_THREADS doit être un entier de 1 à 8.") from exc


def main():
    from piper import PiperVoice, SynthesisConfig
    from piper.config import PiperConfig
    from support_voice import timed_model, write_english, write_french
    from story_voice import write_narration
    import onnxruntime
    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = thread_count()
    options.inter_op_num_threads = 1
    # OMP_NUM_THREADS does not bound ORT's own pools. Sleeping between jobs
    # avoids idle voice sessions competing with the teacher's model inference.
    options.add_session_config_entry('session.intra_op.allow_spinning', '0')
    options.add_session_config_entry('session.inter_op.allow_spinning', '0')
    voices = OrderedDict()
    print(json.dumps({"ready": True}), flush=True)
    for line in sys.stdin:
        try:
            req = json.loads(line)
            if req.get("quit"):
                break
            model = req["model"]
            nicola = os.path.basename(os.path.dirname(model)) == 'nicola'
            french = os.path.basename(model) in ('fr.onnx', 'fr-siwis.onnx')
            english = os.path.basename(model) in ('en.onnx', 'en-cori.onnx')
            if model not in voices:
                # At most three voices in CPU RAM, including support languages.
                # Keep the current teacher and frequently used translations hot.
                while len(voices) >= 3:
                    voices.popitem(last=False)
                if nicola:
                    from kokoro_voice import NicolaVoice
                    voices[model] = NicolaVoice(model, options)
                else:
                    with open(model + '.json', encoding='utf-8') as config_file:
                        voice_config = PiperConfig.from_dict(json.load(config_file))
                    voices[model] = PiperVoice(config=voice_config, session=onnxruntime.InferenceSession(
                        timed_model(model) if french or english else model,
                        sess_options=options, providers=['CPUExecutionProvider']))
            voices.move_to_end(model)
            voice = voices[model]
            if nicola:
                speaker = req.get("speaker")
                words = voice.write(req["text"], req["output"], req.get("rate", 1.0),
                                    previous_roles=speaker["previous_roles"] if speaker else None,
                                    book_id=speaker.get("book_id") if speaker else None)
                print(json.dumps({"ok": True, "words": words}), flush=True)
                continue
            syn = SynthesisConfig(speaker_id=req.get("speaker"), length_scale=req.get("rate", 1.0), normalize_audio=True)
            result = {"ok": True}
            with wave.open(req["output"], "wb") as wav:
                if french:
                    write_french(wav, voice, req["text"], syn)
                elif english:
                    write_english(wav, voice, req["text"], syn, cori=os.path.basename(model) == 'en-cori.onnx')
                elif os.path.basename(model) == 'it-giorgio.onnx':
                    result["words"] = write_narration(wav, voice, req["text"], syn)
                else:
                    voice.synthesize_wav(req["text"], wav, syn_config=syn)
                if not wav.getnframes():
                    raise RuntimeError("Piper n’a pas produit d’audio.")
            print(json.dumps(result), flush=True)
        except Exception as exc:
            print(json.dumps({"error": str(exc)}), flush=True)

if __name__ == "__main__":
    main()
