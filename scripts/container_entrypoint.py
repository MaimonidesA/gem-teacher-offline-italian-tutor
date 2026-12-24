#!/usr/bin/env python3
"""Explicit first setup and network-free speech startup for the portable image."""
import argparse
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import ssl
import sys
import urllib.request
from xml.etree.ElementTree import ParseError

from install_speech_assets import install, install_upgrades, ready

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
RUNTIME = Path(os.environ.get("PARLIAMO_RUNTIME", "/opt/parliamo-runtime"))
OLLAMA = os.environ.get("PARLIAMO_OLLAMA", "http://ollama:11434").rstrip("/")
MODEL = os.environ.get("PARLIAMO_MODEL", "gemma4:e2b")
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def query(path, payload=None):
    request = urllib.request.Request(OLLAMA + path,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={"Content-Type": "application/json"})
    with OPENER.open(request, timeout=20) as response:
        return json.load(response)


def model_name():
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_./:-]{0,159}", MODEL) or "cloud" in MODEL.lower() or "://" in MODEL:
        raise ValueError("Choose a local Ollama model name, for example gemma4:e2b.")
    return MODEL if ":" in MODEL.rsplit("/", 1)[-1] else MODEL + ":latest"


def model_ready():
    name = model_name()
    return any(item.get("name") == name and not item.get("remote_host") and not item.get("remote_model")
               for item in query("/api/tags").get("models", []))


def pull_model():
    name = model_name()
    if model_ready():
        print(f"Local model {name} is already installed.", flush=True)
        return
    print(f"Downloading {name} into this installation's private Docker volume…", flush=True)
    request = urllib.request.Request(OLLAMA + "/api/pull", data=json.dumps({"model": name, "stream": True}).encode(),
                                     headers={"Content-Type": "application/json"})
    last, success = None, False
    with OPENER.open(request, timeout=120) as response:
        for line in response:
            event = json.loads(line)
            if event.get("error"):
                raise ValueError(event["error"])
            status = event.get("status", "Downloading")
            if event.get("total"):
                status += f" {int(event.get('completed', 0) * 100 / event['total'])}%"
            if status != last:
                print(status, flush=True)
                last = status
            success = event.get("status") == "success" or success
    if not success or not model_ready():
        raise ValueError("The model download did not finish. Start again to resume it.")


def link_whisper():
    folder = RUNTIME / "whisper"
    folder.mkdir(parents=True, exist_ok=True)
    for name in ("bin", "lib", "LICENSE"):
        path, target = folder / name, Path("/opt/whisper") / name
        if path.is_symlink():
            if path.readlink() == target:
                continue
            path.unlink()
        elif path.exists():
            raise ValueError(f"Unexpected file in the isolated runtime: {path}")
        path.symlink_to(target, target_is_directory=target.is_dir())


def speech_ready():
    return ready(RUNTIME) and (RUNTIME / "whisper/bin/whisper-cli").is_file()


def install_reading():
    """Fetch both editions and the narrator independently on setup or update."""
    from scripts import install_hpmor, install_story_narrator
    from teacher import reader_english
    missing = []
    for label, prepare in (
        ("HPMOR (6 Italian volumes)", install_hpmor.install),
        ("HPMOR (6 English volumes)", reader_english.install),
        ("Nicola (Italian narration)", lambda: install_story_narrator.install_nicola(RUNTIME / "voices/nicola")),
    ):
        print(f"Preparing {label}…", flush=True)
        try:
            prepare()
        except (OSError, ValueError, HTTPException, ParseError) as exc:
            missing.append(label)
            print(f"{label} unavailable ({exc}). Existing files were kept.", flush=True)
    return missing


def health():
    with OPENER.open("http://127.0.0.1:8765/api/health", timeout=12) as response:
        result = json.load(response)
    if not (result.get("online") and all(result.get("voices", {}).values()) and result.get("whisper")):
        raise ValueError("The local teacher is not ready yet.")
    if os.environ.get("PARLIAMO_LAN") == "1":
        # Trust this installation's CA, never bypass certificate verification.
        ca = Path(os.environ.get("PARLIAMO_DATA", "/var/lib/parliamo")) / "tls/phone-ca.crt"
        context = ssl.create_default_context(cafile=str(ca))
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                             urllib.request.HTTPSHandler(context=context))
        with opener.open("https://127.0.0.1:9443/api/network", timeout=8) as response:
            phone = json.load(response)
        if not phone.get("enabled"):
            raise ValueError("Phone access is not ready yet.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("setup", "reading", "check", "serve", "health"), default="serve", nargs="?")
    args = parser.parse_args()
    try:
        if args.command in ("setup", "reading"):
            if args.command == "setup":
                model_ready()  # Validate the model name before downloading anything.
                missing = install(RUNTIME)
                link_whisper()
            else:
                missing = install_upgrades(RUNTIME)
            missing.extend(install_reading())
            if args.command == "setup":
                pull_model()
            if missing:
                print("Teacher available without " + ", ".join(missing) + ". "
                      "Retry online with update_windows.cmd or bash start_portable.sh --update.", flush=True)
            else:
                print("Six volumes in Italian and English, Nicola, Cori and SIWIS are ready for offline use. "
                      "Download the English podcast separately in the reader.", flush=True)
        elif args.command == "check":
            if not speech_ready() or not model_ready():
                raise ValueError("First-time setup or repair is needed.")
        elif args.command == "health":
            health()
        else:
            # Ollama's inventory includes the tag; the fresh teacher's default must match it.
            os.environ["PARLIAMO_MODEL"] = model_name()
            if not speech_ready():
                raise ValueError("Run the portable launcher to finish setup before starting the teacher.")
            os.chdir(ROOT)
            os.execv(sys.executable, [sys.executable, "-m", "teacher"])
    except (OSError, ValueError) as exc:
        print(f"Parliamo: {exc}", file=sys.stderr, flush=True)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
