"""What the tests share: throwaway data, a stand-in for Ollama, and a running teacher.

    python3 tests/support.py     starts such a teacher for pages.cjs and prints its address
"""
from array import array
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import atexit
import http.client
import json
import math
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import wave
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DATA = Path(tempfile.mkdtemp(prefix="parliamo-test-"))
atexit.register(shutil.rmtree, DATA, ignore_errors=True)


class Ollama(ThreadingHTTPServer):
    """Answers at once with the words prepared in `says`, by the name of the field that is asked for."""
    daemon_threads = True
    says = {"say": "Certo! E tu, come stai?", "heard": "Mi chiamo Anna.", "learner_could_say": "Un caffè, per favore.", "simpler_words": "Ciao!",
            "corrected": "Mi chiamo Anna.", "word": "piacere", "translation": "Bonjour.", "overview": "Bravo !", "next_step": "Continue.",
            "points": ["Un.", "Deux."]}

    def __init__(self):
        super().__init__(("127.0.0.1", 0), Answer)
        self.asked, self.pace, self.abilities = [], 0, ["completion", "audio"]
        threading.Thread(target=self.serve_forever, daemon=True).start()


class Answer(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, *lines):
        self.send_response(200)
        self.end_headers()
        for line in lines:
            self.wfile.write(json.dumps(line).encode() + b"\n")
            self.wfile.flush()
            time.sleep(self.server.pace)

    def do_GET(self):
        self.reply({"models": [{"name": "gemma4:latest", "model": "gemma4:latest", "size": 9, "size_vram": 9}, {"name": "big:cloud", "size": 1}]})

    def do_POST(self):
        asked = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/show":
            return self.reply({"capabilities": self.server.abilities})
        self.server.asked.append(asked)
        fields = asked.get("format", {}).get("properties", {})
        text = json.dumps({name: self.server.says.get(name, "En français." if name.endswith("_in_french") else "") for name in fields}, ensure_ascii=False)
        try:
            self.reply(*({"message": {"content": part}} for part in re.findall(".{1,6}", text)), {"message": {"content": ""}, "done": True})
        except OSError:
            pass            # the teacher has hung up


ollama = Ollama()
os.environ.update(PARLIAMO_DATA=str(DATA), PARLIAMO_OLLAMA=f"http://127.0.0.1:{ollama.server_port}", PARLIAMO_LAN="0", PARLIAMO_MODEL="gemma4:latest")
os.environ.pop("PARLIAMO_CONTAINER", None)


class Teacher:
    """A running server, and a client that speaks to it as the pages do."""
    def __init__(self):
        from teacher import server
        home, (self.door,) = server.open_doors(0, False)
        home.port = self.port = self.door.server_port
        self.home, self.profile = home, "default"
        threading.Thread(target=self.door.serve_forever, daemon=True).start()

    def send(self, method, path, data=None, **headers):
        """The answer as it arrives."""
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        connection.request(method, path, data and json.dumps(data), {
            "X-Parliamo-Profile": self.profile, "Connection": "close", **({"Content-Type": "application/json"} if data is not None else {}), **headers})
        return connection.getresponse()

    def get(self, path, **headers):
        """The complete answer: its status, headers and body, or json()."""
        with self.send("GET", path, **headers) as answer:
            answer.body = answer.read()
            answer.json = lambda: json.loads(answer.body)
            return answer

    def ask(self, path, **data):
        """What the server says to a request; a list of events where it answers bit by bit."""
        with self.send("POST", path, data) as answer:
            lines = [json.loads(line) for line in answer.read().splitlines()]
            return lines if answer.headers["Content-Type"].startswith("application/x-ndjson") else lines[0]


# ----- for the browser ------------------------------------------------------------------------------

def sound(path, seconds, spoken):
    """A WAV file that hums; for the first `spoken` seconds in syllables, like a voice."""
    beat = lambda t: max(0, math.sin(8 * math.pi * t)) if t < spoken else 0 if spoken else .1
    with wave.open(str(path), "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", ""))
        wav.writeframes(array("h", (int(9000 * beat(i / 16000) * sum(math.sin(math.tau * 140 * n * i / 16000) / n for n in range(1, 9)))
                                    for i in range(int(seconds * 16000)))).tobytes())
    return path


def book():
    """A small private book with one recording for each of its two chapters."""
    from teacher import library
    library.FILES.mkdir(parents=True, exist_ok=True)
    chapters = [{"number": 1, "title": "La pioggia", "text": "Anna guarda la pioggia.\n\n«Andiamo al mare?» chiede a suo fratello.",
                 "voices": [[0, "narrator"], [4, "anna"], [7, "narrator"]]},
                {"number": 2, "title": "Il mare", "text": "Il mare è calmo.\n\nAnna ride.", "voices": [[0, "narrator"]]}]
    times = {f"{c['number']}": {f"{c['number']}": [40 + 35 * i for i in range(len(c["text"].split()))]} for c in chapters}

    def keep(raw):
        name = sha256(raw).hexdigest()
        library.file(name).write_bytes(raw)
        return {"sha": name, "size": len(raw), "url": name}
    text = keep(json.dumps({"cast": {"anna": "Anna"}, "chapters": chapters, "times": times}, ensure_ascii=False).encode())
    tracks = [{"id": f"{c['number']}", "chapters": [c["number"]], "seconds": 4 + n, **keep(sound(DATA / "track.wav", 4 + n, 0).read_bytes())}
              for n, c in enumerate(chapters)]
    library.save({"books": [{"id": "sea", "title": "Anna e il mare", "author": "Nessuno", "language": "it", "voice": "cast",
                             "text": text, "chapters": [[c["number"], c["number"], c["title"]] for c in chapters], "tracks": tracks}]})


def epub(path):
    page = "<html><body><h1>{}</h1><p>{}</p></body></html>".format
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as pack:
        pack.writestr("META-INF/container.xml", '<container><rootfiles><rootfile full-path="book.opf"/></rootfiles></container>')
        pack.writestr("book.opf", '<package xmlns:dc="d"><metadata><dc:title>Il gatto</dc:title><dc:creator>Io</dc:creator><dc:language>it</dc:language></metadata>'
                      '<manifest><item id="a" href="a.html"/><item id="b" href="b.html"/></manifest><spine><itemref idref="a"/><itemref idref="b"/></spine></package>')
        pack.writestr("a.html", page("Mattina", "Il gatto dorme sul letto. " * 12))
        pack.writestr("b.html", page("Sera", "Il gatto esce di casa. " * 12))
    return path


if __name__ == "__main__":
    from teacher import speech
    hum = sound(DATA / "hum.wav", .4, .4)
    speech.Speech.say = lambda *_, **__: hum
    book()
    teacher = Teacher()
    names = teacher.door.hosts()
    teacher.door.hosts = lambda: {*names, f"parliamo.localhost:{teacher.port}"}        # for the browser, another device
    print(json.dumps({"port": teacher.port, "speech": str(sound(DATA / "speech.wav", 30, 1.3)), "epub": str(epub(DATA / "gatto.epub"))}), flush=True)
    sys.stdin.read()        # until the browser check is over
