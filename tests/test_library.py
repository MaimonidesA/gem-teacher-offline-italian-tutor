"""Books: downloads that stop and go on, wrong files, and the learner's own books."""
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import re
import threading
import time
import unittest
import support
from teacher import config, library

SOUND = bytes(range(256)) * 2000
NAME = sha256(SOUND).hexdigest()


class Source(ThreadingHTTPServer):
    """Where the published files come from. It can break off, lie, or refuse to continue a file."""
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), Shelf)
        self.sound, self.stops, self.ranges, self.pace, self.wanted = SOUND, len(SOUND), True, 0, []
        threading.Thread(target=self.serve_forever, daemon=True).start()


class Shelf(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        asked = re.fullmatch(r"bytes=(\d+)-", self.headers.get("Range", ""))
        first = int(asked[1]) if asked and self.server.ranges else 0
        self.server.wanted.append(first)
        self.send_response(206 if first else 200)
        self.send_header("Content-Length", str(len(self.server.sound) - first))
        self.end_headers()
        try:
            for at in range(first, min(len(self.server.sound), self.server.stops), 1 << 16):
                self.wfile.write(self.server.sound[at:min(at + (1 << 16), self.server.stops)])
                time.sleep(self.server.pace)
        except OSError:
            pass


class Books(unittest.TestCase):
    def setUp(self):
        self.source = Source()
        self.addCleanup(self.source.shutdown)
        library.FILES.mkdir(parents=True, exist_ok=True)
        for old in library.FILES.iterdir():
            old.unlink()
        library.PRIVATE.unlink(missing_ok=True)
        text = {"sha": "a" * 64, "size": 5, "url": "text"}
        library.REFRESHED.write_text(json.dumps({"updated": "9999", "base": f"http://127.0.0.1:{self.source.server_port}/", "books": [
            {"id": "one", "text": text, "tracks": [{"id": "t", "sha": NAME, "size": len(SOUND), "url": "t.m4a"}]}]}))
        self.addCleanup(library.REFRESHED.unlink)
        self.books = library.Library()
        self.file = library.file(NAME)

    def test_a_stopped_download_goes_on(self):
        self.source.stops = 100_000
        self.assertFalse(self.books.wait(NAME).is_file())
        self.assertEqual(self.books.inventory()["problem"], "network")
        self.assertEqual(self.books.inventory()["parts"], {NAME: 100_000})
        self.source.stops = len(SOUND)
        self.assertEqual(self.books.wait(NAME).read_bytes(), SOUND)
        self.assertEqual(self.source.wanted, [0, 100_000])

    def test_a_source_that_cannot_go_on_starts_again(self):
        self.file.with_suffix(".part").write_bytes(SOUND[:500])
        self.source.ranges = False
        self.assertEqual(self.books.wait(NAME).read_bytes(), SOUND)

    def test_a_wrong_file_is_never_kept(self):
        self.source.sound = SOUND[:-1] + b"?"
        self.assertFalse(self.books.wait(NAME).exists())
        self.assertEqual((len(self.source.wanted), self.books.inventory()["parts"]), (3, {}))

    def test_a_download_can_be_stopped(self):
        self.source.pace = .05
        self.books.get(NAME)
        while not self.books.inventory()["parts"].get(NAME):
            time.sleep(.01)
        self.assertIn(NAME, self.books.inventory()["waiting"])
        self.books.cancel(NAME)
        time.sleep(.15)
        self.assertEqual((self.books.inventory()["waiting"], self.file.exists()), ({}, False))

    def test_only_files_of_the_list(self):
        self.books.get("b" * 64)
        self.assertEqual(self.books.inventory()["waiting"], {})
        for name in ("../../learning.sqlite3", "", "A" * 64, None):
            with self.assertRaises(ValueError):
                library.file(name)

    def test_own_books(self):
        book = {"id": "local-0123456789", "title": "Mio", "language": "it"}
        self.books.add(book, {"chapters": []})
        [mine] = [other for other in self.books.catalog("http://here/")["books"] if other["id"] == book["id"]]
        self.assertTrue(mine["own"] and library.file(mine["text"]["sha"]).is_file())
        self.books.add(book, {"chapters": [1]})             # the same book again takes the place of the first
        self.assertEqual(len(self.books.lists()[1]["books"]), 1)
        self.books.remove(book_id=book["id"])
        self.books.remove(book_id="one")                    # published books stay
        self.assertEqual([other["id"] for other in self.books.catalog("")["books"]], ["one"])
        with self.assertRaises(ValueError):
            self.books.add({"id": "one"}, {})

    def test_published_list(self):
        """What the app downloads: complete, on GitHub or at the podcast's own address, every file once."""
        public = json.loads((config.ROOT / "resources/library.json").read_text())
        self.assertEqual(public["version"], 3)
        for book in public["books"]:
            self.assertTrue(book["credit"] and all(book["credit"]), book["id"])
            chapters = [number for number, *_ in book["chapters"]]
            for item in [book["text"], *book["tracks"]]:
                self.assertRegex(item["sha"], "^[0-9a-f]{64}$")
                self.assertTrue(item["size"] > 0 and re.match(r"https://hpmorpodcast\.com/|[\w.-]+$", item["url"]), item["url"])
            self.assertTrue(all(set(track["chapters"]) <= set(chapters) for track in book["tracks"]), book["id"])


if __name__ == "__main__":
    unittest.main()
