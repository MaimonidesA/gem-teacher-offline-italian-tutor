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
    from story_voice import narration_text, word_timings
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
            if model not in voices:
                # At most three voices in CPU RAM, including support languages.
                # Keep the current teacher and frequently used translations hot.
                while len(voices) >= 3:
                    voices.popitem(last=False)
                with open(model + '.json', encoding='utf-8') as config_file:
                    voice_config = PiperConfig.from_dict(json.load(config_file))
                voices[model] = PiperVoice(config=voice_config, session=onnxruntime.InferenceSession(
                    model, sess_options=options, providers=['CPUExecutionProvider']))
            voices.move_to_end(model)
            voice = voices[model]
            syn = SynthesisConfig(speaker_id=req.get("speaker"), length_scale=req.get("rate", 1.0), normalize_audio=True)
            narrator = os.path.basename(model) == 'it-giorgio.onnx'
            text = narration_text(req["text"]) if narrator else req["text"]
            samples = []
            with wave.open(req["output"], "wb") as wav:
                first = True
                for chunk in voice.synthesize(text, syn_config=syn, include_alignments=narrator):
                    if first:
                        wav.setframerate(chunk.sample_rate)
                        wav.setsampwidth(chunk.sample_width)
                        wav.setnchannels(chunk.sample_channels)
                        first = False
                    wav.writeframes(chunk.audio_int16_bytes)
                    if narrator and chunk.phoneme_alignments:
                        samples.extend((p.phoneme, int(p.num_samples)) for p in chunk.phoneme_alignments)
                if first:
                    raise RuntimeError("Piper n’a pas produit d’audio.")
                result = {"ok": True}
                if samples and sum(n for _, n in samples) == wav.getnframes():
                    result["words"] = word_timings(req["text"], voice.phonemize, samples, wav.getframerate())
            print(json.dumps(result), flush=True)
        except Exception as exc:
            print(json.dumps({"error": str(exc)}), flush=True)

if __name__ == "__main__":
    main()
