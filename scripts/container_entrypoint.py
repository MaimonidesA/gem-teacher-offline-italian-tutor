#!/usr/bin/env python3
"""Inside the container: the first setup, which needs internet, and every later start, which does not."""
import argparse
import json
import os
import ssl
import sys
import urllib.request
import install_voices
from teacher import config, engine, network

WORDS = {"noOllama": "Ollama, which runs the teacher, does not answer.", "noModel": f"There is no model called {config.MODEL}."}


def model_ready():
    return config.MODEL in [model["name"] for model in engine.models()]


def pull():
    """Download the model. Ollama goes on where an interrupted download stopped."""
    said = None
    with engine.query("/api/pull", {"model": config.MODEL}, timeout=300) as response:
        for event in map(json.loads, response):
            if event.get("error"):
                raise ValueError(event["error"])
            news = event["status"] + (f" {event.get('completed', 0) * 100 // event['total']} %" if event.get("total") else "")
            if news != said:
                print(news, flush=True)
            said = news


def answer(url, **options):
    with urllib.request.urlopen(url, timeout=12, **options) as response:
        return json.load(response)


def health():
    """The page, the model and the voices; and for phones the secure door, opened with the certificate that they trust."""
    found = answer(f"http://127.0.0.1:{config.PORT}/api/health")
    if not found["online"] or not all(found["voices"].values()):
        raise ValueError("The teacher is not ready yet.")
    if network.enabled():
        answer(f"https://127.0.0.1:{config.HTTPS_PORT}/api/network", context=ssl.create_default_context(cafile=network.CERTIFICATE))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("setup", "check", "serve", "health"), default="serve", nargs="?")
    command = parser.parse_args().command
    try:
        if command == "setup":
            install_voices.install()
            install_voices.tidy()
            if not model_ready():
                print(f"The teacher itself, {config.MODEL}, is several GB…", flush=True)
                pull()
        elif command == "health":
            health()
        elif not install_voices.ready() or command == "check" and not model_ready():
            raise ValueError("Something is still missing. The start script downloads it.")
        elif command == "serve":
            os.chdir(config.ROOT)
            os.execv(sys.executable, [sys.executable, "-m", "teacher"])
    except (OSError, ValueError) as error:
        raise SystemExit("Parliamo: " + WORDS.get(str(error), str(error))) from error


if __name__ == "__main__":
    main()
