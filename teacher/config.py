from pathlib import Path
import os

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("PARLIAMO_DATA", ROOT / "data")).resolve()
RUNTIME = Path(os.environ.get("PARLIAMO_RUNTIME", ROOT / "runtime")).resolve()
PORT = int(os.environ.get("PARLIAMO_PORT", "8765"))
HTTPS_PORT = int(os.environ.get("PARLIAMO_HTTPS_PORT", "9443"))
OLLAMA = os.environ.get("PARLIAMO_OLLAMA", "http://127.0.0.1:11434").rstrip("/")
CONTAINER = os.environ.get("PARLIAMO_CONTAINER") == "1"
PUBLIC_PORT = int(os.environ.get("PARLIAMO_PUBLIC_PORT", str(PORT)))
PHONE_PORT = int(os.environ.get("PARLIAMO_PHONE_PORT", str(HTTPS_PORT)))
PHONE_HOST = os.environ.get("PARLIAMO_PHONE_HOST", "")
if not all(1 <= port <= 65535 for port in (PUBLIC_PORT, PHONE_PORT)):
    raise ValueError("Published ports must be between 1 and 65535.")
DEFAULT_MODEL = os.environ.get("PARLIAMO_MODEL", "gemma4:latest")
VOICES = {
    "it": (RUNTIME / "voices/it.onnx", None),
    "fr": (RUNTIME / "voices/fr.onnx", 0),
    "en": (RUNTIME / "voices/en.onnx", None),
}


def default_voice(language):
    """Prefer an upgraded voice only once its model and configuration are installed."""
    model, speaker = VOICES[language]
    upgrade = {"fr": "fr-siwis.onnx", "en": "en-cori.onnx"}.get(language)
    if upgrade:
        preferred = model.with_name(upgrade)
        if preferred.is_file() and preferred.with_suffix(".onnx.json").is_file():
            return preferred, None
    return model, speaker


TEACHERS = {
    "sofia": {"name": "Sofia", "initial": "S", "description": "Voix italienne familière · Paola",
              "persona": "patient, reassuring and gently humorous", "voice": VOICES["it"][0]},
    "serena": {"name": "Serena", "initial": "S", "description": "Voix féminine · italien standard",
               "persona": "warm, curious and encouraging", "voice": RUNTIME / "voices/it-serena.onnx"},
}
# Preserve historical speaker labels without exposing the retired voices.
TEACHER_NAMES = {"aurora": "Aurora", "leonardo": "Leonardo", **{key: value["name"] for key, value in TEACHERS.items()}}

def teacher_catalog():
    return [{"id": key, **{k: value[k] for k in ("name", "initial", "description")},
             "available": value["voice"].is_file() and value["voice"].with_suffix(".onnx.json").is_file()}
            for key, value in TEACHERS.items()]

LANGUAGES = {"it": "Italian", "fr": "French", "en": "English"}
LEVELS = ["A0", "A1", "A2", "B1", "B2"]

def prepare():
    DATA.mkdir(parents=True, exist_ok=True)
    (DATA / "speech").mkdir(exist_ok=True)
