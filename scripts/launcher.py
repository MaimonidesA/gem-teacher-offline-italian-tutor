#!/usr/bin/env python3
"""Start and stop the teacher on this computer."""
from pathlib import Path
import argparse
import os
import signal
import subprocess
import sys
import time
import urllib.request
import webbrowser
import install_voices
from teacher import config, network

PIDFILE = config.DATA / "server.pid"
URL = f"http://127.0.0.1:{config.PORT}"


def running():
    """The process number of our own server, if it is alive."""
    try:
        pid = int(PIDFILE.read_text())
        command = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
        return pid if Path(f"/proc/{pid}/cwd").resolve() == config.ROOT and b"teacher" in command else None
    except (OSError, ValueError):
        return None


def outdated():
    """Whether the program has changed since the server started, as after an update."""
    return any(file.stat().st_mtime > PIDFILE.stat().st_mtime for file in (config.ROOT / "teacher").glob("*.py"))


def answers():
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(URL + "/api/network", timeout=1) as response:
            return response.status == 200
    except OSError:
        return False


def wait(condition, seconds):
    end = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > end:
            return False
        time.sleep(.1)
    return True


def start():
    if running() and outdated():
        stop()
    if running():
        return
    if not install_voices.ready():
        install_voices.install()
    config.DATA.mkdir(parents=True, exist_ok=True)
    with (config.DATA / "server.log").open("a") as log:
        process = subprocess.Popen([sys.executable, "-m", "teacher"], cwd=config.ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                   start_new_session=True, env={**os.environ, "PYTHONNOUSERSITE": "1"})
    PIDFILE.write_text(str(process.pid))
    if not wait(lambda: answers() or process.poll() is not None, 20) or process.poll() is not None:
        process.kill()
        PIDFILE.unlink()
        raise SystemExit(f"The teacher did not start. The reason is at the end of {config.DATA / 'server.log'}")


def stop():
    if pid := running():
        os.kill(pid, signal.SIGTERM)
        if not wait(lambda: not running(), 10):
            raise SystemExit("The teacher is still finishing an answer. Try again in a moment.")
    PIDFILE.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("start", "stop", "status"), nargs="?", default="start")
    parser.add_argument("--no-browser", action="store_true")
    access = parser.add_mutually_exclusive_group()
    access.add_argument("--lan", action="store_true", help="let phones on the home network connect, from now on")
    access.add_argument("--localhost", action="store_true", help="keep the teacher on this computer, from now on")
    args = parser.parse_args()
    if args.command == "status":
        print(f"The teacher is running: {URL}" if running() else "The teacher is stopped.")
    elif args.command == "stop":
        stop()
        print("The teacher is stopped. Ollama frees its memory by itself after 15 minutes.")
    else:
        if args.lan or args.localhost:
            stop()
            network.save_enabled(args.lan)
        start()
        print(URL)
        if not args.no_browser:
            webbrowser.open(URL)


if __name__ == "__main__":
    main()
