"""The local web server: the pages, the conversation, the voices, the books, and phones on the home network."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, unquote
import argparse
import json
import logging
import mimetypes
import os
import re
import select
import signal
import socket
import ssl
import subprocess
import sys
import threading
import time
from . import config, engine, lessons, library, network
from .config import LANGUAGES
from .engine import Interrupted, Problem
from .profiles import Profiles
from .speech import Speech, recording, voice

WEB = (config.ROOT / "web").resolve()
APK = "application/vnd.android.package-archive"
POLICY = ("default-src 'self'; connect-src 'self' blob:; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' blob:; "
          "frame-ancestors 'self'; base-uri 'none'; form-action 'self'")
BIG = {"/library/add": 22_000_000}      # the only request that may exceed the size of half a minute of speech


class Home:
    """What the two doors of the server share: the plain one of this computer and the secure one for phones."""
    def __init__(self, port):
        self.profiles, self.speech, self.library = Profiles(), Speech(), library.Library()
        self.port = config.PUBLIC_PORT if config.CONTAINER else port        # as seen from outside
        self.interfaces, self.phone = (), {"enabled": False, "portable": config.CONTAINER}
        self.again = False          # start again after closing the doors

    def share(self, interfaces):
        """Phones can come in from these networks."""
        self.interfaces = interfaces
        self.phone = {"enabled": True, "portable": config.CONTAINER, "hosts": [str(i.ip) for i in interfaces],
                      "name": network.local_name() if interfaces else "", "http": self.port, "https": config.PHONE_PORT}


class Door(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, home, tls=None):
        self.home, self.tls, self.scheme = home, tls, "https" if tls else "http"
        super().__init__(address, Handler)

    def hosts(self):
        """The addresses under which this door may be called."""
        ports = {self.server_port, *([config.PHONE_PORT if self.tls else config.PUBLIC_PORT] if config.CONTAINER else [])}
        names = {"127.0.0.1", "localhost", *(str(i.ip) for i in self.home.interfaces), *filter(None, [self.home.phone.get("name")])}
        return {f"{name}:{port}" for name in names for port in ports}

    def process_request_thread(self, request, client_address):
        if not self.tls:
            return super().process_request_thread(request, client_address)
        # The handshake happens here, in the thread of the request, so that an idle phone cannot stop the others.
        try:
            request.settimeout(20)
            if request.recv(5, socket.MSG_PEEK).startswith((b"GET ", b"HEAD ")):
                Upgrade(request, client_address, self)
            else:
                request = self.tls.wrap_socket(request, server_side=True)
                self.finish_request(request, client_address)
        except OSError:
            pass        # browsers open spare connections, and phones refuse a certificate they do not know yet
        finally:
            self.shutdown_request(request)

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], OSError):      # a browser may hang up whenever it likes
            logging.exception("A request from %s has failed.", client_address[0])


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"       # phones keep their secure connection from one sentence to the next
    timeout = 60
    streaming = False

    def log_message(self, form, *args):
        """Only what was asked for, never what was said."""
        logging.info("%s %s", self.address_string(), re.sub(r"\?\S*", "", form % args))

    # ----- who may come in ----------------------------------------------------------------------------

    def welcome(self):
        host, origin = self.headers.get("Host", ""), self.headers.get("Origin")
        if host not in self.server.hosts() or not network.client_allowed(self.client_address[0], self.server.home.interfaces):
            return False
        # A link on another page may open ours. Other pages may not send us requests.
        link = self.command == "GET" and self.headers.get("Sec-Fetch-Mode") == "navigate" and self.headers.get("Sec-Fetch-Dest") == "document"
        return (link or self.headers.get("Sec-Fetch-Site") != "cross-site") and origin in (None, f"{self.server.scheme}://{host}")

    def dispatch(self, prefix, *data):
        path, _, query = self.path.partition("?")
        self.path_only, self.query = unquote(path), dict(parse_qsl(query))
        action = re.fullmatch(r"/api/([a-z]+)", self.path_only)
        try:
            if not self.welcome():
                return self.json({"error": "refused"}, 403)
            if action:
                self.profile, self.store = self.server.home.profiles.open(self.headers.get("X-Parliamo-Profile", "default"))
                answer = getattr(self, f"{prefix}_{action[1]}", None)
                if not answer:
                    raise Problem("notFound")
                result = answer(*[self.body() for _ in range(prefix == "post")])
                return None if result is None else self.json(result)
            return self.page() if prefix == "get" else self.books(self.body())
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True        # the page was closed, or asked for something else
        except Interrupted:
            self.json({"error": "busy"}, 409)
        except Problem as problem:
            self.json({"error": str(problem)}, 409 if str(problem) == "busy" else 404 if str(problem) == "notFound" else 400)
        except (ValueError, KeyError, TypeError, AttributeError, OSError, subprocess.SubprocessError):
            logging.exception("%s %s", self.command, self.path_only)
            self.json({"error": "badRequest"}, 400)

    def do_GET(self):
        self.dispatch("get")

    def do_POST(self):
        self.dispatch("post")

    # ----- answers ------------------------------------------------------------------------------------

    def begin(self, code, kind, size=None, **headers):
        self.close_connection |= code >= 400 or size is None
        self.send_response(code)
        for name, value in {"Content-Type": kind, "Content-Length": size, "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                            "Referrer-Policy": "no-referrer", "Content-Security-Policy": POLICY, "Connection": "close" if self.close_connection else None,
                            **headers}.items():
            if value is not None:
                self.send_header(name.replace("_", "-"), str(value))
        self.end_headers()

    def json(self, value, code=200):
        if self.streaming:
            return self.emit(**value)
        raw = json.dumps(value, ensure_ascii=False).encode()
        self.begin(code, "application/json; charset=utf-8", len(raw))
        self.wfile.write(raw)

    def emit(self, **event):
        """One line of an answer that arrives bit by bit."""
        if not self.streaming:
            self.streaming = True
            self.begin(200, "application/x-ndjson; charset=utf-8")
        self.wfile.write((json.dumps(event, ensure_ascii=False) + "\n").encode())
        self.wfile.flush()

    def body(self):
        size = int(self.headers.get("Content-Length") or 0)
        if "application/json" not in self.headers.get("Content-Type", "") or not 0 < size <= BIG.get(self.path_only, 1_500_000):
            raise Problem("badRequest")
        data = json.loads(self.rfile.read(size))
        if not isinstance(data, dict):
            raise Problem("badRequest")
        return data

    def file(self, path, kind=None, **headers):
        """A file, or the range of bytes asked for: players jump inside long recordings."""
        with path.open("rb") as source:
            size = os.fstat(source.fileno()).st_size
            first, last, code = 0, size - 1, 200
            wanted = self.headers.get("Range")
            if wanted and not self.headers.get("If-Range"):
                match = re.fullmatch(r"bytes=(\d*)-(\d*)", wanted.strip())
                if match and match[1]:
                    first, last, code = int(match[1]), min(int(match[2] or last), last), 206
                elif match and match[2]:
                    first, code = max(0, size - int(match[2])), 206
                if code != 206 or first > last:
                    return self.begin(416, "text/plain", 0, Content_Range=f"bytes */{size}")
                headers["Content_Range"] = f"bytes {first}-{last}/{size}"
            self.begin(code, kind or mimetypes.guess_type(path.name)[0] or "application/octet-stream", last - first + 1, Accept_Ranges="bytes", **headers)
            source.seek(first)
            left = last - first + 1
            while left and (chunk := source.read(min(1 << 16, left))):
                self.wfile.write(chunk)
                left -= len(chunk)

    # ----- pages, voices and books --------------------------------------------------------------------

    def page(self):
        home, path = self.server.home, self.path_only
        if path == "/voice":
            return self.file(self.speak(**self.query))
        if path.startswith("/library/"):
            return self.shelf(path[9:])
        if path == "/course.json":
            return self.file(lessons.COURSE)
        if path == "/reader/android.apk":
            return self.file(network.installer(), APK, Content_Disposition='attachment; filename="Parliamo-Reader.apk"')
        if path == "/reader/pair.json":
            return self.json(network.pairing() if home.phone["enabled"] else {})
        if path == "/phone-ca.crt" and home.phone["enabled"]:
            return self.file(network.CERTIFICATE, "application/x-x509-ca-cert")
        file = (WEB / path.lstrip("/")).resolve()
        if file.is_relative_to(WEB) and file.is_dir():
            if not path.endswith("/"):
                return self.begin(308, "text/plain", 0, Location=path + "/")
            file /= "index.html"
        if not file.is_relative_to(WEB) or not file.is_file():
            raise Problem("notFound")
        return self.file(file)

    def speak(self, say, by="sofia", rate="1", slow="", quotes=None, **language):
        """The sentence `say` in the language `in`. Words between « and » are read in the language `quotes`."""
        spoken = language.get("in")
        if spoken not in LANGUAGES or quotes not in (None, *LANGUAGES) or by not in config.TEACHERS or not 0 < len(say) <= 1600 or not .5 <= float(rate) <= 2:
            raise Problem("badRequest")
        pace = min(2, max(1.45, float(rate) * 1.35)) if slow else float(rate)
        return self.server.home.speech.say(engine.plain(say), spoken, by, pace, quotes if quotes != spoken else None)

    def shelf(self, name):
        books = self.server.home.library
        if name == "library.json":
            return self.json(books.catalog(f"{self.server.scheme}://{self.headers['Host']}/library/files/"))
        if name == "inventory.json":
            return self.json(books.inventory())
        file = library.file(name.removeprefix("files/"))
        if not file.is_file() and (self.query.get("wait") == "0" or not books.wait(file.name).is_file()):
            raise Problem("notFound")
        return self.file(file, "application/octet-stream")

    def books(self, data):
        action = re.fullmatch("/library/(get|cancel|remove|add)", self.path_only)
        if not action:
            raise Problem("notFound")
        getattr(self.server.home.library, action[1])(**data)
        return self.json({"ok": True})

    # ----- the learner's file -------------------------------------------------------------------------

    def get_state(self):
        return {**self.store.dashboard(), "profile": self.profile, "profiles": self.server.home.profiles.list(), "phone": self.server.home.phone}

    def get_network(self):
        return self.server.home.phone

    def get_session(self):
        return self.store.session(self.query.get("id"))

    def get_export(self):
        return {**self.store.export(), "profile": self.profile}

    def get_health(self):
        """What works on this computer, for the settings page and for the start scripts."""
        model = self.store.settings()["model"]
        found = {"version": config.VERSION, "model": model, "online": False, "models": [], "listens": False, "graphics": None,
                 "voices": {language: voice(language).is_file() for language in LANGUAGES}}
        try:
            found.update(online=True, models=[{"name": m["name"], "size": m["size"]} for m in engine.models()])
            found["listens"] = engine.listens(model)
            with engine.query("/api/ps") as response:
                loaded = next((m for m in json.load(response).get("models", []) if m["name"] == model), None)
            found["graphics"] = loaded and round(100 * loaded.get("size_vram", 0) / loaded["size"])
        except Problem as problem:
            found["error"] = str(problem)
        return found

    def post_settings(self, data):
        if data.get("model") and data["model"] not in [m["name"] for m in engine.models()]:
            raise Problem("noModel")
        return self.store.update_settings(data)

    def post_profile(self, data):
        return self.server.home.profiles.create(data["name"], {key: data[key] for key in ("base", "target") if key in data})

    def post_rename(self, data):
        return self.server.home.profiles.rename(self.profile["id"], data["name"])

    def post_bookmark(self, data):
        """Keep a word: {text, target, note, fr, en, it}. Without `target` it belongs to the language of the lessons."""
        text, note = data["text"].strip(), data.get("note", "")
        meaning = {language: data[language] for language in LANGUAGES if language in data}
        target = data.get("target") or self.store.settings()["target"]
        if target not in LANGUAGES or not 0 < len(text) <= 1600 or any(not isinstance(value, str) or len(value) > 2000 for value in (note, *meaning.values())):
            raise Problem("badRequest")
        self.store.save_bookmark(target, text, note, **meaning)
        return self.store.dashboard()

    def post_forget(self, data):
        self.store.delete_bookmark(data["id"])
        return self.store.dashboard()

    def post_phones(self, data):
        """Let the phones on the home network in, or no longer: {on}. The server starts again with other doors."""
        if config.CONTAINER or self.client_address[0] != "127.0.0.1":
            raise Problem("refused")
        network.save_enabled(data["on"] is True)
        self.server.home.again = True
        threading.Timer(.2, os.kill, (os.getpid(), signal.SIGTERM)).start()
        return {"ok": True}

    def post_recall(self, data):
        self.store.review_bookmark(data["id"], data["remembered"] is True)
        return self.store.dashboard()

    # ----- the conversation ---------------------------------------------------------------------------

    def post_session(self, data):
        return self.store.new_session(data.get("topic"), **{key: str(data[key]) for key in ("mode", "subject", "page") if key in data})

    def post_warm(self, data):
        """Prepare the first answer of a conversation while the learner is still looking at the page."""
        settings = self.store.settings()
        session = self.store.session(data["id"]) if data.get("id") else None
        engine.warm(settings["model"], engine.history(session, settings) if session else ())
        return {"ok": True}

    def post_turn(self, data):
        """What the teacher says, sentence by sentence, then its notes about what the learner said."""
        settings, session = self.store.settings(), self.store.session(data["id"])
        action, text = data.get("action", "reply"), data.get("text", "").strip()
        audio, ready = recording(data["audio"]) if data.get("audio") else None, time.monotonic() + min(2, data.get("hold", 0) / 1000)
        if (action != "reply" and action not in engine.SILENT or len(text) > 2500 or action == "reply" and not (text or audio)
                or action == "topic" and (session["mode"] != "coffee" or not 0 < len(text) <= 400) or action == "start" and session["messages"]):
            raise Problem("badRequest")
        if audio and not engine.listens(settings["model"]):
            raise Problem("noEars")
        for kind, said in engine.reply(session, settings, action, text, audio):
            if kind:
                self.emit(**{"heard": said} if kind == "heard" else {"say": said, "in": kind})
        time.sleep(max(0, ready - time.monotonic()))        # the learner may still go on speaking, and the page then leaves
        if self.left():
            return
        saved = self.store.add_turn(session["id"], action, said["heard"], said["segments"])
        self.emit(done={**saved, "segments": said["segments"]}, heard=said["heard"])
        self.review(session["id"], settings)

    def left(self):
        """Whether the page has stopped waiting: it sends nothing more, so any news is the end of the connection."""
        return bool(select.select([self.connection], [], [], 0)[0])

    def review(self, sid, settings):
        """Look at the learner's last sentences. If they speak again before the end, it is done after the next answer."""
        messages = self.store.session(sid)["messages"]
        for said in [m for m, answer in zip(messages, messages[1:]) if m["role"] == "user" and "assessment" not in m["payload"]][-3:]:
            try:
                notes = engine.review(self.store.session(sid), settings, said["id"])
            except Interrupted:
                return
            except Problem as problem:
                logging.warning("No notes for this sentence: %s", problem)
                continue
            self.emit(review=self.store.add_review(sid, said["id"], notes), of=said["id"])

    def post_finish(self, data):
        """Close a lesson and write its recap."""
        session = self.store.finish(data["id"])
        if session["lesson"] and session["turns"] and not session["lesson"]["summary"]:
            summary = engine.summarise(session, self.store.settings(), self.store.corrections(session["id"]))
            session = self.store.add_summary(session["id"], summary)
        return session

    def post_resume(self, data):
        return self.store.resume(data["id"])

    def post_practise(self, data):
        return self.store.practise(data["id"], data["index"], data["remembered"])

    def post_translate(self, data):
        """A sentence in another language: {text, from, to}."""
        text, source, language = data["text"].strip(), data["from"], data["to"]
        if source not in LANGUAGES or language not in LANGUAGES or not 0 < len(text) <= 1600:
            raise Problem("badRequest")
        return {"text": engine.translate(self.store.settings()["model"], text, source, language)}

    def post_passage(self, data):
        """Help with a book: {learn, support, page, selected, talk: [{role, text}…], audio}."""
        learn, support, page, selected, talk = (data[key] for key in ("learn", "support", "page", "selected", "talk"))
        if (learn not in LANGUAGES or support not in LANGUAGES or not 0 < len(selected) <= 1500 or len(page) > 4000 or not talk
                or sum(len(turn["text"]) for turn in talk) > 6000 or any(turn["role"] not in ("user", "assistant") for turn in talk)):
            raise Problem("badRequest")
        audio, model = recording(data["audio"]) if data.get("audio") else None, self.store.settings()["model"]
        if audio and not engine.listens(model):
            raise Problem("noEars")
        for kind, said in engine.passage(model, learn, support, page, selected, talk, audio):
            self.emit(**{"heard": said} if kind == "heard" else {"say": said, "in": kind})


class Upgrade(Handler):
    """Someone typed http:// in front of the secure address."""
    def do_GET(self):
        if not self.welcome() or not re.fullmatch(r"/(?!/)\S*", self.path):
            return self.send_error(403)
        self.begin(308, "text/plain", 0, Location=f"https://{self.headers['Host']}{self.path}")

    do_HEAD = do_GET


def open_doors(port, lan):
    """The server, and the secure door if phones are welcome."""
    home = Home(port)
    interfaces = (network.host_interface() if config.CONTAINER else network.interfaces()) if lan else ()
    tls = network.prepare_tls(interfaces) if lan else None
    doors = [Door(("0.0.0.0" if lan or config.CONTAINER else "127.0.0.1", port), home)]
    if lan:
        doors.append(Door(("0.0.0.0", config.HTTPS_PORT), home, tls))
        home.share(interfaces)

        def moved(current):
            if current:
                network.prepare_tls(current, context=tls)
            home.share(current)
        if not config.CONTAINER:
            threading.Thread(target=network.follow, args=(interfaces, moved), daemon=True).start()
    return home, doors


def main():
    parser = argparse.ArgumentParser(description="Parliamo: a language teacher on your own computer")
    parser.add_argument("--port", type=int, default=config.PORT)
    parser.add_argument("--lan", action="store_true", default=network.enabled())
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%d/%m %H:%M:%S")
    home, doors = open_doors(args.port, args.lan)
    threading.Thread(target=home.library.refresh, daemon=True).start()

    def stop(*_):
        for door in doors:
            threading.Thread(target=door.shutdown).start()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    for door in doors[1:]:
        threading.Thread(target=door.serve_forever, daemon=True).start()
    print(f"Parliamo is ready at http://127.0.0.1:{home.port}", flush=True)
    doors[0].serve_forever()
    home.speech.close()
    if home.again:
        os.environ.pop("PARLIAMO_LAN", None)
        os.execv(sys.executable, [sys.executable, "-m", "teacher", *(word for word in sys.argv[1:] if word != "--lan")])
