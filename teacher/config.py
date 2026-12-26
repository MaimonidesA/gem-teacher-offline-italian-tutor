"""Folders, ports and names shared by the whole teacher."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("PARLIAMO_DATA", ROOT / "data")).resolve()
RUNTIME = Path(os.environ.get("PARLIAMO_RUNTIME", ROOT / "runtime")).resolve()
VERSION = "2.0.1"


def number(name, default, lower, upper):
    value = int(os.environ.get(name) or default)
    if not lower <= value <= upper:
        raise ValueError(f"{name} must be between {lower} and {upper}.")
    return value


PORT = number("PARLIAMO_PORT", 8765, 1, 65535)
HTTPS_PORT = number("PARLIAMO_HTTPS_PORT", 9443, 1, 65535)

# Inside a container the ports and the address seen by a phone belong to the host.
CONTAINER = os.environ.get("PARLIAMO_CONTAINER") == "1"
PUBLIC_PORT = number("PARLIAMO_PUBLIC_PORT", PORT, 1, 65535)
PHONE_PORT = number("PARLIAMO_PHONE_PORT", HTTPS_PORT, 1, 65535)
PHONE_HOST = os.environ.get("PARLIAMO_PHONE_HOST", "")

OLLAMA = os.environ.get("PARLIAMO_OLLAMA", "http://127.0.0.1:11434").rstrip("/")
MODEL = os.environ.get("PARLIAMO_MODEL") or "gemma4:latest"
MODEL += "" if ":" in MODEL.rsplit("/", 1)[-1] else ":latest"       # as Ollama writes it
KEEP_ALIVE = os.environ.get("PARLIAMO_KEEP_ALIVE", "15m")
MODEL_THREADS = number("PARLIAMO_NUM_THREADS", 0, 0, 64)      # 0: Ollama decides
VOICE_THREADS = number("PARLIAMO_PIPER_THREADS", 2, 1, 8)

LANGUAGES = {"fr": "French", "en": "English", "it": "Italian"}
LEVELS = ("A0", "A1", "A2", "B1", "B2")
TEACHERS = {"sofia": {"name": "Sofia", "nature": "patient and reassuring, with a gentle sense of humour"},
            "serena": {"name": "Serena", "nature": "warm, curious and full of energy"}}
