#!/usr/bin/env python3
"""Open the teacher in a window of its own, without tabs and without an address bar."""
from pathlib import Path
import os
import shutil
import subprocess
import webbrowser
import launcher
from teacher import config

BROWSERS = ("/snap/bin/brave", "brave-browser", "google-chrome", "chromium", "chromium-browser", "microsoft-edge")


def window():
    """The browser gets a profile of its own, so that this window has nothing to do with everyday browsing."""
    browser = next(filter(None, map(shutil.which, BROWSERS)), None)
    if not browser:
        return webbrowser.open(launcher.URL)
    share = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    snap = Path.home() / "snap" / Path(browser).name / "common"         # the only folder that such a browser may use
    profile = snap / "gem-teacher/profile" if browser.startswith("/snap/") else share / "gem-teacher/browser"
    profile.mkdir(parents=True, exist_ok=True)
    with (config.DATA / "desktop.log").open("w") as log:
        process = subprocess.Popen([
            browser, f"--app={launcher.URL}", f"--user-data-dir={profile}", "--window-size=1280,900", "--class=gem-teacher", "--name=gem-teacher",
            "--ozone-platform=x11", "--no-first-run", "--no-default-browser-check", "--disable-background-networking",
            "--disable-component-update", "--disable-sync", "--disable-features=Translate,MediaRouter"],
            cwd=config.ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
    try:
        if process.wait(timeout=2):
            raise SystemExit(f"The window could not be opened. The reason is in {log.name}")
    except subprocess.TimeoutExpired:
        pass        # it stays open


if __name__ == "__main__":
    try:
        launcher.start()
        window()
    except (SystemExit, OSError) as problem:
        if shutil.which("notify-send"):
            subprocess.run(["notify-send", "--icon=gem-teacher", "Parliamo", str(problem)], check=False)
        raise
