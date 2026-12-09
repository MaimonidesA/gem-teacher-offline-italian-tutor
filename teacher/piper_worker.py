"""Isolated, persistent Piper runtime. JSON lines in/out; never imports another app."""
import json
import os
import sys
import wave
from collections import OrderedDict

def main():
    from piper import PiperVoice, SynthesisConfig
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
                if os.environ.get('PARLIAMO_PIPER_THREADS'):
                    # Batch book preparation shares the CPU with several
                    # aligners; default ORT pools otherwise oversubscribe it.
                    import onnxruntime
                    from piper.config import PiperConfig
                    options = onnxruntime.SessionOptions()
                    options.intra_op_num_threads = max(1, min(8, int(os.environ['PARLIAMO_PIPER_THREADS'])))
                    options.inter_op_num_threads = 1
                    options.add_session_config_entry('session.intra_op.allow_spinning', '0')
                    options.add_session_config_entry('session.inter_op.allow_spinning', '0')
                    with open(model + '.json', encoding='utf-8') as config_file:
                        voice_config = PiperConfig.from_dict(json.load(config_file))
                    voices[model] = PiperVoice(config=voice_config, session=onnxruntime.InferenceSession(
                        model, sess_options=options, providers=['CPUExecutionProvider']))
                else:
                    voices[model] = PiperVoice.load(model, use_cuda=False)
            voices.move_to_end(model)
            voice = voices[model]
            syn = SynthesisConfig(speaker_id=req.get("speaker"), length_scale=req.get("rate", 1.0), normalize_audio=True)
            with wave.open(req["output"], "wb") as wav:
                first = True
                for chunk in voice.synthesize(req["text"], syn_config=syn):
                    if first:
                        wav.setframerate(chunk.sample_rate)
                        wav.setsampwidth(chunk.sample_width)
                        wav.setnchannels(chunk.sample_channels)
                        first = False
                    wav.writeframes(chunk.audio_int16_bytes)
                if first:
                    raise RuntimeError("Piper n’a pas produit d’audio.")
            print(json.dumps({"ok": True}), flush=True)
        except Exception as exc:
            print(json.dumps({"error": str(exc)}), flush=True)

if __name__ == "__main__":
    main()
