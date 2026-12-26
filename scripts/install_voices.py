#!/usr/bin/env python3
"""Download the voices of the teacher, and Piper that speaks with them. Needed once, before the first lesson."""
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from teacher import config

FILES = json.loads((ROOT / "resources/voices.json").read_text())["files"]
FOLDER, PIPER = config.RUNTIME / "voices", config.RUNTIME / "piper"


def intact(path, item):
    return path.is_file() and path.stat().st_size == item["size"] and hashlib.sha256(path.read_bytes()).hexdigest() == item["sha256"]


def ready():
    """A quick look at each start. The files were checked when they arrived."""
    return (config.CONTAINER or PIPER.is_dir()) and all((FOLDER / item["name"]).is_file() for item in FILES if ".onnx" in item["name"])


def download(item):
    """A file gets its name only when it is complete and exactly the one we know."""
    path, draft = FOLDER / item["name"], FOLDER / (item["name"] + ".part")
    if item["size"] > 1e6:
        print(f"{item['name']} ({item['size'] / 1e6:.0f} MB)…", flush=True)
    for attempt in (1, 2, 3):
        try:
            with urllib.request.urlopen(item["url"], timeout=60) as response, draft.open("wb") as output:
                shutil.copyfileobj(response, output)
            if intact(draft, item):
                return draft.replace(path)
            problem = "this is not the expected file"
        except OSError as error:
            problem = error
        time.sleep(attempt)
    draft.unlink(missing_ok=True)
    raise OSError(f"{item['name']} could not be downloaded: {problem}. Start again to go on.")


def install():
    if not config.CONTAINER and not PIPER.is_dir():     # the image of the container has it already
        subprocess.run([sys.executable, "-m", "pip", "install", "--target", PIPER, "-r", ROOT / "requirements.txt"], check=True)
    FOLDER.mkdir(parents=True, exist_ok=True)
    for item in FILES:
        if not intact(FOLDER / item["name"], item):
            download(item)
    print("The voices are ready and work without internet.", flush=True)


def tidy():
    """In the container, make room again: earlier versions downloaded other voices and a separate listener."""
    keep = {FOLDER, *(FOLDER / item["name"] for item in FILES)}
    for path in [*config.RUNTIME.iterdir(), *FOLDER.iterdir()] if config.CONTAINER else []:
        if path not in keep:
            shutil.rmtree(path) if path.is_dir() and not path.is_symlink() else path.unlink()


if __name__ == "__main__":
    install()
