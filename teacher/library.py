"""The books of this computer: the published ones, the learner's own, and their recordings.

Every file is kept once in data/library/files, named by its SHA-256. Public files come from the
addresses in the published list; other devices at home read everything from here.
"""
from collections import deque
from hashlib import sha256
import errno
import json
import re
import threading
import urllib.request
from . import config
from .engine import Problem
from .store import now

FOLDER = config.DATA / "library"
FILES = FOLDER / "files"
BUNDLED, REFRESHED, PRIVATE = config.ROOT / "resources/library.json", FOLDER / "public.json", FOLDER / "private.json"
AGENT = {"User-Agent": "Parliamo"}


def read(path):
    try:
        return json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return {"updated": "", "books": []}


def save(private):
    draft = PRIVATE.with_suffix(".part")
    draft.write_text(json.dumps({**private, "updated": now()}, ensure_ascii=False), "utf-8")
    draft.replace(PRIVATE)


def file(name):
    if not re.fullmatch("[a-f0-9]{64}", name or ""):
        raise Problem("notFound")
    return FILES / name


class Library:
    def __init__(self):
        FILES.mkdir(parents=True, exist_ok=True)
        self.queue, self.current, self.problem = deque(), None, None        # what to download, what arrives now, and why it stopped
        self.lock = threading.Condition()
        threading.Thread(target=self.work, daemon=True, name="books").start()

    # ----- the list -----------------------------------------------------------------------------------

    def lists(self):
        """The published books, from the newest list, and the private ones."""
        return max(read(BUNDLED), read(REFRESHED), key=lambda found: found.get("updated", "")), read(PRIVATE)

    def items(self):
        """{sha: (address, size)} of every file that the lists name. Private files have no address."""
        public, private = self.lists()
        return {item["sha"]: (item["url"] if item["url"].startswith("https://") else base and base + item["url"], item["size"])
                for shelf, base in ((public, public.get("base")), (private, None)) for book in shelf["books"] for item in [book["text"], *book["tracks"]]}

    def catalog(self, base):
        """The list for browsers and paired phones: every file is on this computer, under its SHA."""
        public, private = self.lists()
        here = lambda item: {**item, "url": item["sha"]}
        return {**public, "base": base, "list": None, "updated": public.get("updated", "") + private.get("updated", ""),
                "books": [{**book, "text": here(book["text"]), "tracks": [*map(here, book["tracks"])]} for book in public["books"] + private["books"]]}

    def refresh(self):
        """Look for newly published books. Without internet the last list stays."""
        try:
            with urllib.request.urlopen(urllib.request.Request(self.lists()[0]["list"], headers=AGENT), timeout=20) as response:
                raw = response.read(8 << 20)
            if json.loads(raw)["updated"] > self.lists()[0]["updated"]:
                REFRESHED.write_bytes(raw)
        except (OSError, ValueError, KeyError):
            pass

    # ----- files --------------------------------------------------------------------------------------

    def inventory(self):
        files, parts = {}, {}
        for path in FILES.iterdir():
            (parts if path.suffix == ".part" else files)[path.stem] = path.stat().st_size
        with self.lock:
            waiting = {sha: parts.get(sha, 0) for sha in filter(None, [*self.queue, self.current])}
            return {"files": files, "parts": parts, "waiting": waiting, "problem": self.problem}

    def add(self, book, pack):
        """Keep the learner's own book, made by the page from an EPUB."""
        if not isinstance(book, dict) or not re.fullmatch("local-[a-f0-9]{8,40}", str(book.get("id"))) or not isinstance(pack, dict):
            raise Problem("badRequest")
        raw = json.dumps(pack, ensure_ascii=False).encode()
        sha = sha256(raw).hexdigest()
        file(sha).write_bytes(raw)
        with self.lock:
            private = read(PRIVATE)
            private["books"] = [other for other in private["books"] if other["id"] != book["id"]]
            private["books"].append({**book, "own": True, "text": {"sha": sha, "size": len(raw), "url": sha}, "tracks": []})
            save(private)

    def remove(self, book_id=None, sha=None):
        """Free the space of a recording, or forget one of the learner's own books."""
        if sha:
            self.cancel(sha)
            file(sha).unlink(missing_ok=True)
            file(sha).with_suffix(".part").unlink(missing_ok=True)
        with self.lock:
            private = read(PRIVATE)
            for book in [book for book in private["books"] if book["id"] == book_id and book.get("own")]:
                private["books"].remove(book)
                save(private)
                file(book["text"]["sha"]).unlink(missing_ok=True)

    # ----- downloads ----------------------------------------------------------------------------------

    def get(self, sha, urgent=False):
        if file(sha).is_file() or not self.items().get(sha, (None,))[0]:
            return
        with self.lock:
            if sha in self.queue:
                self.queue.remove(sha)
            if sha != self.current:
                (self.queue.appendleft if urgent else self.queue.append)(sha)
            self.problem = None
            self.lock.notify_all()

    def cancel(self, sha):
        with self.lock:
            if sha in self.queue:
                self.queue.remove(sha)
            if self.current == sha:
                self.current = None

    def wait(self, sha):
        """For a device that asks for a file which this computer does not have yet."""
        self.get(sha, urgent=True)
        with self.lock:
            self.lock.wait_for(lambda: self.problem or sha != self.current and sha not in self.queue, timeout=600)
        return file(sha)

    def work(self):
        while True:
            with self.lock:
                self.lock.wait_for(lambda: self.queue)
                sha = self.current = self.queue.popleft()
            try:
                self.fetch(sha, *self.items()[sha])
                problem = None
            except (OSError, ValueError, KeyError) as error:
                problem = "space" if getattr(error, "errno", 0) == errno.ENOSPC else "network"
            with self.lock:
                self.current, self.problem = None, problem
                if problem:
                    self.queue.clear()
                self.lock.notify_all()

    def fetch(self, sha, address, size):
        """Go on where an earlier download stopped; keep the file only if its content is right."""
        path, part = file(sha), file(sha).with_suffix(".part")
        for attempt in range(3):
            have = part.stat().st_size if part.is_file() else 0
            request = urllib.request.Request(address, headers={**AGENT, **({"Range": f"bytes={have}-"} if 0 < have < size else {})})
            with urllib.request.urlopen(request, timeout=30) as response, part.open("ab" if response.status == 206 else "wb") as out:
                while chunk := response.read(1 << 18):
                    if self.current != sha:
                        return
                    out.write(chunk)
            if part.stat().st_size < size:
                raise OSError("The connection has broken off.")
            digest = sha256()
            with part.open("rb") as done:
                while chunk := done.read(1 << 20):
                    digest.update(chunk)
            if digest.hexdigest() == sha:
                part.replace(path)
                return
            part.unlink()
        raise ValueError("The file has changed at its source.")
