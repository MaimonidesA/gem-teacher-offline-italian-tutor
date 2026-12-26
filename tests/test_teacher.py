"""The conversation, the learner's file and the server around them, with a stand-in for the model."""
import base64
import io
import json
import socket
import sqlite3
import struct
import time
import unittest
import wave
from datetime import date, timedelta
import support
from support import ollama
from teacher import config, engine, lessons, store
from teacher.engine import Problem

teacher = support.Teacher()


def recording(seconds=1, rate=16000):
    sound = io.BytesIO()
    with wave.open(sound, "wb") as wav:
        wav.setparams((1, 2, rate, 0, "NONE", ""))
        wav.writeframes(struct.pack("<h", 900) * int(seconds * rate))
    return base64.b64encode(sound.getvalue()).decode()


class Case(unittest.TestCase):
    def setUp(self):
        """Every test has a learner of its own."""
        teacher.profile = "default"
        teacher.profile = teacher.ask("/api/profile", name="Anna")["id"]
        ollama.asked.clear()
        self.addCleanup(ollama.says.update, dict(ollama.says))

    def lesson(self, **data):
        return teacher.ask("/api/session", **{"topic": "hello", **data})

    def turn(self, session, **data):
        return teacher.ask("/api/turn", id=session["id"], **data)

    def state(self):
        return teacher.get("/api/state").json()


class Words(unittest.TestCase):
    def test_sentences_are_ready_one_by_one(self):
        self.assertEqual(engine.sentences("Ciao! Il Sig. Rossi «dice: No. Mai.» e va. Poi"), ["Ciao!", "Il Sig. Rossi «dice: No. Mai.»", "e va.", "Poi"])
        parts = ['{"heard": "Ci', 'ao", "say": "Sì, dav', 'vero! 😀 Dimmi \\', '"tutto\\". E', ' poi?"}']
        raw = ["".join(parts[:i + 1]) for i in range(len(parts))]
        self.assertEqual(list(engine.spoken(raw, {"say": "it"})), [("heard", "Ciao"), ("say", "Sì, davvero!"), ("say", 'Dimmi "tutto".'), ("say", "E poi?"),
                         (None, {"heard": "Ciao", "say": 'Sì, davvero! 😀 Dimmi "tutto". E poi?'})])

    def test_silence_is_not_an_answer(self):
        with self.assertRaisesRegex(Problem, "notHeard"):
            list(engine.spoken(['{"heard": " ", "say": "Cosa?"}'], {"say": "it"}))

    def test_same_words(self):
        self.assertEqual(lessons.normal("I’m here, and I don't go!"), lessons.normal("i am here and I do not go"))
        self.assertNotEqual(lessons.normal("Its nice"), lessons.normal("It's nice"))

    def test_what_is_no_correction(self):
        for corrected, said, answer, astray in (("Ho vent’anni.", "Io sono venti anni.", "Ah, hai vent’anni!", False),
                                                ("Life is beautiful.", "The life is beautiful.", "Life is beautiful!", False),
                                                ("By card, please.", "By card, please. Thank you!", "You're welcome.", True),      # a sentence left out
                                                ("Costa tre euro.", "Quanto costa?", "Costa tre euro. Altro?", True)):             # the teacher's answer
            self.assertEqual(engine.astray(corrected, said, answer), astray, corrected)

    def test_course_is_complete(self):
        for topic in lessons.TOPICS.values():
            self.assertEqual(len(topic["goals"]), 3)
            for language in config.LANGUAGES:
                self.assertTrue(topic["about"][language] and all(goal[language] for goal in topic["goals"]) and all(phrase[language] for phrase in topic["phrases"]))
                self.assertEqual(len(topic["grammar"][language]), 2)


class Conversation(Case):
    def test_first_words_are_ready_in_the_learners_language(self):
        events = self.turn(self.lesson(), action="start")
        self.assertEqual([event["in"] for event in events[:3]], ["fr", "it", "it"])
        self.assertTrue(events[0]["say"].startswith("Bonjour ! Au programme"))
        self.assertEqual([event["say"] for event in events[1:3]], ["Certo!", "E tu, come stai?"])
        self.assertIsNone(events[3]["done"]["said"])
        self.assertEqual(len(ollama.asked), 1)

    def test_a_turn_is_saved_corrected_and_counted(self):
        session = self.lesson()
        ollama.says.update(corrected="Mi chiamo Anna.", goal0="chiamo Anna")
        *said, done, review = self.turn(session, text="Io chiamo Anna.")
        self.assertEqual("".join(event["say"] for event in said), "Certo!E tu, come stai?")
        self.assertEqual(done["done"]["xp"], 10)
        self.assertEqual(review["of"], done["done"]["said"])
        self.assertEqual(review["review"]["assessment"], {"verdict": "needs_work", "corrected": "Mi chiamo Anna.", "explanation": "En français.", "language": "fr"})
        self.assertEqual([goal["evidence"] for goal in review["review"]["lesson"]["goals"]], ["chiamo Anna", "", ""])
        self.assertIn("piacere", [word["text"] for word in review["review"]["lesson"]["words"]])
        saved = teacher.get("/api/session?id=" + session["id"]).json()
        self.assertEqual([message["role"] for message in saved["messages"]], ["user", "assistant"])
        self.assertEqual(self.state()["stats"]["today"], 10)

    def test_a_proof_must_be_the_learners_own_words(self):
        ollama.says.update(corrected="Ciao.", goal0="Mi chiamo Marco", goal1="iao")
        review = self.turn(self.lesson(), text="Ciao.")[-1]["review"]
        self.assertEqual(review["assessment"]["verdict"], "correct")
        self.assertEqual([goal["evidence"] for goal in review["lesson"]["goals"]], ["", "", ""])

    def test_a_goal_reached_with_a_mistake_counts(self):
        ollama.says.update(corrected="Mi chiamo Anna.", goal0="Mi chiamo Anna")
        review = self.turn(self.lesson(), text="Io chiamo Anna.")[-1]["review"]
        self.assertEqual(review["lesson"]["goals"][0]["evidence"], "Io chiamo Anna.")

    def test_a_correction_without_its_reason_is_asked_again(self):
        ollama.says["why_in_french"] = ""
        self.addCleanup(ollama.says.pop, "why_in_french")
        self.turn(self.lesson(), text="Io chiamo Anna.")
        self.assertEqual(list(ollama.asked[-1]["format"]["properties"]), ["why_in_french"])
        self.turn(self.lesson(), text="Mi chiamo Anna.")        # nothing to explain
        self.assertGreater(len(ollama.asked[-1]["format"]["properties"]), 1)

    def test_three_goals_end_the_lesson_and_bring_a_recap(self):
        session = self.lesson()
        ollama.says.update(corrected="Ciao.", goal0="Ciao", goal1="Ciao", goal2="Ciao")
        self.assertEqual(self.turn(session, text="Ciao.")[-1]["review"]["lesson"]["status"], "achieved")
        recap = teacher.ask("/api/finish", id=session["id"])
        self.assertEqual(recap["lesson"]["summary"]["points"], ["Un.", "Deux."])
        state = self.state()
        self.assertEqual((state["completed"], state["notes"]["next_step"]), (["hello"], "Continue."))

    def test_a_lesson_can_be_left_and_taken_up_again(self):
        session = self.lesson()
        self.turn(session, text="Ciao.")
        self.assertEqual(teacher.ask("/api/finish", id=session["id"])["lesson"]["status"], "ended_early")
        self.assertEqual(teacher.ask("/api/resume", id=session["id"])["lesson"]["status"], "active")
        word = teacher.ask("/api/practise", id=session["id"], index=0, remembered=True)["lesson"]["words"][0]
        self.assertEqual((word["remembered"], word["reviewed"]), (True, date.today().isoformat()))

    def test_a_recording_is_heard_by_the_model_itself(self):
        heard, *_, review = self.turn(self.lesson(), audio=recording())
        self.assertEqual(heard, {"heard": "Mi chiamo Anna."})
        self.assertEqual(review["review"]["assessment"]["verdict"], "correct")
        self.assertTrue(ollama.asked[0]["messages"][-1]["images"])
        self.assertFalse(any("images" in message for message in ollama.asked[1]["messages"]))

    def test_recordings_that_cannot_be_used(self):
        session = self.lesson()
        for audio in (recording(.1), recording(1, 8000), "nonsense"):
            self.assertEqual(self.turn(session, audio=audio), {"error": "badRequest"})
        engine.listens.cache_clear()
        ollama.abilities.remove("audio")
        try:
            self.assertEqual(self.turn(session, audio=recording()), {"error": "noEars"})
        finally:
            ollama.abilities.append("audio")
            engine.listens.cache_clear()
        ollama.says["heard"] = ""
        self.assertEqual(self.turn(session, audio=recording()), [{"error": "notHeard"}] if ollama.pace else {"error": "notHeard"})
        self.assertEqual(teacher.get("/api/session?id=" + session["id"]).json()["messages"], [])

    def test_an_answer_nobody_waits_for_is_forgotten(self):
        """The page sends a recording at the first silence, and leaves if the learner goes on speaking."""
        session = self.lesson()
        body = json.dumps({"id": session["id"], "text": "Ciao.", "hold": 300})
        with socket.create_connection(("127.0.0.1", teacher.port)) as line:
            line.sendall(f"POST /api/turn HTTP/1.1\r\nHost: 127.0.0.1:{teacher.port}\r\nX-Parliamo-Profile: {teacher.profile}\r\n"
                         f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n{body}".encode())
            line.recv(100)
        time.sleep(.6)
        self.assertEqual(teacher.get("/api/session?id=" + session["id"]).json()["messages"], [])

    def test_the_learner_never_waits_for_a_correction(self):
        session, ollama.pace = self.lesson(), .05
        self.addCleanup(setattr, ollama, "pace", 0)
        ollama.says["corrected"] = "Ciao. " * 30          # a long correction
        first = teacher.send("POST", "/api/turn", {"id": session["id"], "text": "Uno."})
        while b'"done"' not in first.readline():
            pass
        time.sleep(.2)
        start = time.monotonic()
        second = teacher.send("POST", "/api/turn", {"id": session["id"], "text": "Due."})
        self.assertIn(b"Certo!", second.readline())
        self.assertLess(time.monotonic() - start, 1)
        self.assertEqual(first.read(), b"")                  # the first correction gave way…
        ollama.pace = 0
        reviews = [json.loads(line) for line in second.read().splitlines() if b'"review"' in line]
        self.assertEqual(len(reviews), 2)                    # …and came with the second

    def test_coffee_and_books(self):
        coffee = self.lesson(topic=None, mode="coffee", subject="Il cinema")
        self.turn(coffee, action="topic", text="La cucina")
        self.assertEqual(teacher.get("/api/session?id=" + coffee["id"]).json()["subject"], "La cucina")
        book = self.lesson(topic=None, mode="coffee", subject="Il piccolo principe", page="Disegnami una pecora!")
        self.turn(book, action="start")
        self.assertIn("Disegnami una pecora!", ollama.asked[-1]["messages"][0]["content"])

    def test_help(self):
        session = self.lesson()
        hint = self.turn(session, action="hint")
        self.assertEqual([event["in"] for event in hint[:-1]], ["fr", "it", "fr"])
        self.assertEqual(teacher.ask("/api/translate", text="Buongiorno.", **{"from": "it", "to": "fr"}), {"text": "Bonjour."})
        words = {"learn": "it", "support": "fr", "page": "C’era una volta un re.", "selected": "un re"}
        self.assertEqual(teacher.ask("/api/passage", **words, talk=[{"role": "user", "text": "explain"}])[0], {"say": "Certo!", "in": "fr"})
        self.assertIn("un re", ollama.asked[-1]["messages"][-1]["content"])

    def test_what_makes_no_sense_is_refused(self):
        session = self.lesson()
        for wrong in ({"action": "english"}, {"text": ""}, {"text": "x" * 2501}, {"action": "topic", "text": "Il mare"}):
            self.assertEqual(self.turn(session, **wrong), {"error": "badRequest"})
        self.assertEqual(teacher.ask("/api/session", topic="unknown"), {"error": "badRequest"})
        self.assertEqual(teacher.ask("/api/turn", id="unknown", text="Ciao."), {"error": "notFound"})
        self.assertEqual(teacher.ask("/api/nothing"), {"error": "notFound"})


class Learner(Case):
    def test_nobody_learns_a_language_through_itself(self):
        change = lambda **settings: teacher.ask("/api/settings", **settings)
        self.assertEqual([change(base="it")[key] for key in ("base", "target")], ["it", "en"])
        self.assertEqual([change(target="it")[key] for key in ("base", "target")], ["fr", "it"])
        self.assertEqual([change(base="en")[key] for key in ("base", "target")], ["en", "it"])
        change(level="B1")
        self.assertEqual(change(base="fr", target="en")["level"], "A1")       # each language has its own level
        self.assertEqual(change(target="it")["level"], "B1")
        self.assertEqual(change(model="big:cloud"), {"error": "noModel"})
        self.assertEqual(change(pause_ms=5), {"error": "badRequest"})

    def test_a_word_comes_back_later_each_time(self):
        [word] = teacher.ask("/api/bookmark", text="piacere", fr="plaisir")["bookmarks"]
        self.assertEqual((word["translation"], word["due"]), ("plaisir", date.today().isoformat()))
        file = teacher.home.profiles.open(teacher.profile)[1]
        for days in (1, 3, 7):
            [word] = teacher.ask("/api/recall", id=word["id"], remembered=True)["bookmarks"]
            self.assertEqual(word["due"], (date.today() + timedelta(days)).isoformat())
            with file.open() as db:
                db.execute("UPDATE bookmarks SET due=?", (date.today().isoformat(),))
        [word] = teacher.ask("/api/recall", id=word["id"], remembered=False)["bookmarks"]
        self.assertEqual((word["stage"], word["due"]), (0, date.today().isoformat()))
        self.assertEqual(teacher.ask("/api/forget", id=word["id"])["bookmarks"], [])

    def test_days_in_a_row(self):
        file = teacher.home.profiles.open(teacher.profile)[1]
        for back, streak in ((1, 1), (2, 2), (4, 2), (0, 3)):
            with file.open() as db:
                db.execute("INSERT INTO activity VALUES(?,?,?)", ((date.today() - timedelta(back)).isoformat(), "it", 10))
            self.assertEqual(self.state()["stats"]["streak"], streak)

    def test_profiles_are_apart(self):
        self.turn(self.lesson(), text="Ciao.")
        other = teacher.ask("/api/profile", name="Marco", base="en", target="it")
        self.assertEqual(teacher.ask("/api/profile", name=" "), {"error": "badName"})
        self.assertEqual(teacher.ask("/api/rename", name="Anna B.")["name"], "Anna B.")
        teacher.profile = other["id"]
        self.assertEqual((self.state()["sessions"], self.state()["settings"]["base"]), ([], "en"))
        teacher.profile = "../default"
        self.assertEqual(self.state(), {"error": "noProfile"})

    def test_files_of_earlier_versions_open(self):
        path = config.DATA / "old.sqlite3"
        with sqlite3.connect(path) as db:
            db.executescript("""
CREATE TABLE sessions (id TEXT PRIMARY KEY, topic TEXT NOT NULL, target TEXT NOT NULL, base TEXT NOT NULL, level TEXT NOT NULL, started TEXT NOT NULL,
    finished TEXT, turns INTEGER DEFAULT 0, xp INTEGER DEFAULT 0, summary TEXT DEFAULT '', difficulty INTEGER DEFAULT 0, notes TEXT NOT NULL DEFAULT '{}',
    mode TEXT NOT NULL DEFAULT 'lesson', subject TEXT NOT NULL DEFAULT '', lesson TEXT NOT NULL DEFAULT '{}');
CREATE TABLE messages (id TEXT PRIMARY KEY, session_id TEXT NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL, payload TEXT DEFAULT '{}', created TEXT NOT NULL);
CREATE TABLE story_progress (id TEXT);
INSERT INTO sessions VALUES ('s','hello','it','fr','A1','2026-06-01','2026-06-01',1,10,'',0,'{}','lesson','',
    '{"status": "achieved", "objectives": [{"evidence": "Mi chiamo"}, {"evidence": ""}, {"evidence": ""}], "vocabulary": [{"text": "ciao", "translation": "salut", "base": "fr"}]}');
INSERT INTO messages VALUES ('a','s','user','Io sono fame','{}','1'), ('b','s','assistant','Anch’io!','{"assessment": {"verdict": "needs_work", "corrected": "Ho fame"}}','2');""")
        old = store.Store(path)
        session = old.session("s")
        self.assertEqual([goal["evidence"] for goal in session["lesson"]["goals"]], ["Mi chiamo", "", ""])
        self.assertEqual(session["lesson"]["words"], [{"text": "ciao", "en": "", "it": "", "fr": "salut"}])
        self.assertEqual(session["messages"][0]["payload"]["assessment"]["corrected"], "Ho fame")
        self.assertEqual(old.corrections("s"), [("Io sono fame", "Ho fame")] if "assessment" in json.dumps(old.export()["tables"]["messages"][0]) else [])
        self.assertIn("story_progress", old.export()["tables"])
        self.assertEqual(old.dashboard()["completed"], ["hello"])


class Doors(Case):
    def test_other_pages_and_other_names_stay_out(self):
        here = f"127.0.0.1:{teacher.port}"
        self.assertEqual(teacher.get("/api/state", Host="evil.example").status, 403)
        self.assertEqual(teacher.get("/api/state", **{"Sec-Fetch-Site": "cross-site"}).status, 403)
        self.assertEqual(teacher.get("/api/state", Origin="http://evil.example").status, 403)
        self.assertEqual(teacher.get("/api/state", Origin=f"http://{here}").status, 200)
        self.assertEqual(teacher.get("/", **{"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Dest": "document"}).status, 200)

    def test_a_phone_is_told_at_once_what_this_computer_lacks(self):
        self.assertEqual(teacher.get("/library/files/" + "0" * 64 + "?wait=0").status, 404)
        (config.DATA / "library/files" / ("1" * 64)).write_bytes(b"sound")
        self.assertEqual(teacher.get("/library/files/" + "1" * 64 + "?wait=0").body, b"sound")

    def test_pages(self):
        page = teacher.get("/")
        self.assertEqual((page.status, page.headers["Content-Type"]), (200, "text/html"))
        self.assertIn("default-src 'self'", page.headers["Content-Security-Policy"])
        self.assertEqual(teacher.get("/reader").headers["Location"], "/reader/")
        for hidden in ("/../teacher/server.py", "/%2e%2e/teacher/server.py", "/nothing", "/library/files/../library.json"):
            self.assertEqual(teacher.get(hidden).status, 404, hidden)
        self.assertEqual(teacher.get("/api/health").json()["models"], [{"name": "gemma4:latest", "size": 9}])

    def test_players_jump_inside_a_recording(self):
        whole = (config.ROOT / "web/style.css").read_bytes()
        for wanted, code, found in (("bytes=0-9", 206, whole[:10]), ("bytes=-5", 206, whole[-5:]), ("bytes=20-", 206, whole[20:]), ("bytes=99999999-", 416, b"")):
            answer = teacher.get("/style.css", Range=wanted)
            self.assertEqual((answer.status, answer.body), (code, found))

    def test_words_to_say(self):
        self.assertEqual(teacher.get("/voice?say=Ciao&in=xx").json(), {"error": "badRequest"})
        self.assertEqual(teacher.get("/voice?say=%20!&in=it").json(), {"error": "badRequest"})


if __name__ == "__main__":
    unittest.main()
