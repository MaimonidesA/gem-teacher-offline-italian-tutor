"""Everything one learner has done, in one SQLite file."""
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
import json
import sqlite3
import uuid
from . import config, lessons
from .engine import Problem

TABLES = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY, topic TEXT NOT NULL, target TEXT NOT NULL, base TEXT NOT NULL,
    level TEXT NOT NULL, started TEXT NOT NULL, finished TEXT, turns INTEGER DEFAULT 0,
    xp INTEGER DEFAULT 0, summary TEXT DEFAULT '', difficulty INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id),
    role TEXT NOT NULL, content TEXT NOT NULL, payload TEXT DEFAULT '{}', created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS bookmarks (
    id TEXT PRIMARY KEY, target TEXT NOT NULL, text TEXT NOT NULL, translation TEXT DEFAULT '',
    english TEXT DEFAULT '', note TEXT DEFAULT '', created TEXT NOT NULL,
    due TEXT NOT NULL, stage INTEGER DEFAULT 0, reviews INTEGER DEFAULT 0, UNIQUE(target,text));
CREATE TABLE IF NOT EXISTS activity (day TEXT NOT NULL, target TEXT NOT NULL, xp INTEGER NOT NULL, PRIMARY KEY(day,target));
CREATE TABLE IF NOT EXISTS learner_notes (
    target TEXT PRIMARY KEY, session_id TEXT NOT NULL, notes TEXT NOT NULL, updated TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS messages_session ON messages(session_id,created);
CREATE INDEX IF NOT EXISTS sessions_language ON sessions(target,started);
"""
# Columns added since the first version.
LATER = {"bookmarks": {"italian": "TEXT DEFAULT ''"},
         "sessions": {"notes": "TEXT NOT NULL DEFAULT '{}'", "mode": "TEXT NOT NULL DEFAULT 'lesson'",
                      "subject": "TEXT NOT NULL DEFAULT ''", "lesson": "TEXT NOT NULL DEFAULT '{}'"}}

# Each setting: its first value and what it accepts (a list of choices, a range, a kind or a length of text).
SETTINGS = {
    "base": ("fr", tuple(config.LANGUAGES)), "target": ("it", tuple(config.LANGUAGES)), "level": ("A1", config.LEVELS),
    "teacher": ("sofia", tuple(config.TEACHERS)), "model": (config.MODEL, 160), "instructions": ("", 1500), "mic_device": ("", 256),
    "auto_speak": (True, bool), "daily_goal": (30, range(10, 101)), "pause_ms": (650, range(400, 1501)), "speech_rate": (1.0, (.7, 1.5)),
}
MEANING = {"fr": "translation", "en": "english", "it": "italian"}       # the column of a bookmark for each language
DAYS = (0, 1, 3, 7, 14, 30)                                             # before a word comes back
XP = 10


def now():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def database(path):
    db = sqlite3.connect(path, timeout=15)
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        with db:
            yield db
    finally:
        db.close()


def accepts(rule, value):
    if rule is bool:
        return type(value) is bool
    if isinstance(rule, int):
        return isinstance(value, str) and len(value) <= rule
    if isinstance(rule, range):
        return type(value) is int and value in rule
    if isinstance(rule[0], float):
        return type(value) in (int, float) and rule[0] <= value <= rule[1]
    return value in rule


def notes(text):
    """What the teacher remembers of the learner. Older notes may hold more than is used today."""
    saved = json.loads(text)
    return {"summary": saved.get("summary", ""), "next_step": saved.get("next_step", ""),
            "facts": saved.get("facts", [])[-8:], "practice": saved.get("practice", [])[-4:]}


class Store:
    def __init__(self, path=None):
        config.DATA.mkdir(parents=True, exist_ok=True)
        self.path = path or config.DATA / "learning.sqlite3"
        with self.open() as db:
            db.executescript(TABLES)
            for table, columns in LATER.items():
                known = {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}
                for name, kind in columns.items():
                    if name not in known:
                        db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")

    def open(self):
        return database(self.path)

    # ----- settings -----------------------------------------------------------------------------------

    def settings(self):
        with self.open() as db:
            saved = {row["key"]: json.loads(row["value"]) for row in db.execute("SELECT * FROM settings")}
        result = {name: saved[name] if name in saved and accepts(rule, saved[name]) else first for name, (first, rule) in SETTINGS.items()}
        # Each language learned has its own level. English once had its own support language too.
        result["level"] = saved.get("level_" + result["target"], result["level"])
        if result["target"] == "en" and "base_en" in saved:
            result["base"] = saved["base_en"]
        return result

    def update_settings(self, values):
        if any(name not in SETTINGS or not accepts(SETTINGS[name][1], value) for name, value in values.items()):
            raise Problem("badRequest")
        values = {**values}
        before = self.settings()
        base, target = values.get("base", before["base"]), values.get("target", before["target"])
        if base == target:      # nobody learns a language through itself
            if "base" in values:
                values["target"] = target = "it" if base == "en" else "en"
            else:
                values["base"] = "fr" if target != "fr" else "en"
        if "level" in values:
            values["level_" + target] = values.pop("level")
        with self.open() as db:
            if "base" in values:
                db.execute("DELETE FROM settings WHERE key='base_en'")
            db.executemany("INSERT OR REPLACE INTO settings VALUES (?,?)", [(name, json.dumps(value)) for name, value in values.items()])
        return self.settings()

    # ----- conversations ------------------------------------------------------------------------------

    def new_session(self, topic, mode="lesson", subject="", page=""):
        """A lesson on a topic, or a free conversation, perhaps about a subject or a page of a book."""
        if mode not in ("lesson", "coffee") or mode == "lesson" and topic not in lessons.TOPICS or len(subject) > 400 or len(page) > 4000:
            raise Problem("badRequest")
        sid, prefs = uuid.uuid4().hex, self.settings()
        with self.open() as db:
            db.execute("INSERT INTO sessions(id,topic,target,base,level,started,mode,subject,lesson,notes) VALUES(?,?,?,?,?,?,?,?,?,?)", (
                sid, topic if mode == "lesson" else "free", prefs["target"], prefs["base"], prefs["level"], now(), mode, subject.strip(),
                json.dumps({"page": page} if page else {}, ensure_ascii=False), json.dumps(self.memory(db, prefs["target"]), ensure_ascii=False)))
        return self.session(sid)

    def row(self, db, sid):
        row = db.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone()
        if not row:
            raise Problem("notFound")
        return row

    def session(self, sid, limit=80):
        """A conversation with its last messages. Explanations always follow the learner's present language."""
        base = self.settings()["base"]
        with self.open() as db:
            row = self.row(db, sid)
            rows = db.execute("SELECT * FROM messages WHERE session_id=? ORDER BY created DESC,rowid DESC LIMIT ?", (sid, limit)).fetchall()
        messages = [{**m, "payload": json.loads(m["payload"])} for m in reversed(rows)]
        for said, answer in zip(messages, messages[1:]):        # the first versions kept the correction with the answer
            if said["role"] == "user" and "assessment" in answer["payload"]:
                said["payload"].setdefault("assessment", answer["payload"].pop("assessment"))
        return {**row, "base": base if base != row["target"] else row["base"], "notes": notes(row["notes"]), "lesson": lessons.read(row),
                "page": json.loads(row["lesson"] or "{}").get("page", ""), "messages": messages}

    def add_turn(self, sid, action, said, segments):
        """Save one exchange. Speaking earns points at once, whatever the correction says later."""
        prefs, mine, theirs = self.settings(), uuid.uuid4().hex, uuid.uuid4().hex
        spoke = action == "reply"
        with self.open() as db:
            row = self.row(db, sid)
            if action == "topic":
                db.execute("UPDATE sessions SET subject=? WHERE id=?", (said, sid))
            if spoke:
                db.execute("INSERT INTO messages VALUES(?,?,'user',?,?,?)", (mine, sid, said, "{}", now()))
                db.execute("INSERT INTO activity VALUES(?,?,?) ON CONFLICT(day,target) DO UPDATE SET xp=xp+excluded.xp",
                           (date.today().isoformat(), row["target"], XP))
            db.execute("INSERT INTO messages VALUES(?,?,'assistant',?,?,?)", (theirs, sid, "\n".join(s["text"] for s in segments), json.dumps(
                {"action": action, "teacher": prefs["teacher"], "base": prefs["base"], "segments": segments}, ensure_ascii=False), now()))
            db.execute("UPDATE sessions SET turns=turns+?,xp=xp+?,difficulty=MAX(-3,difficulty-?) WHERE id=?",
                       (spoke, spoke * XP, action == "simplify", sid))
        return {"said": mine if spoke else None, "answer": theirs, "xp": spoke * XP}

    def add_review(self, sid, mid, review):
        """Attach the teacher's notes to a message and draw the consequences for the lesson and the learner's file."""
        base = self.settings()["base"]
        with self.open() as db:
            row = self.row(db, sid)
            message = db.execute("SELECT * FROM messages WHERE id=? AND session_id=? AND role='user'", (mid, sid)).fetchone()
            if not message:
                raise Problem("notFound")
            changed = lessons.normal(review["corrected"]) != lessons.normal(message["content"])
            assessment = {"verdict": "needs_work" if changed else "correct", "corrected": review["corrected"] if changed else "",
                          "explanation": review["why"] if changed else "", "language": base}
            word = {"text": review["word"], base: review["meaning"]}
            db.execute("UPDATE messages SET payload=? WHERE id=?", (json.dumps({"assessment": assessment, "word": word}, ensure_ascii=False), mid))
            db.execute("UPDATE sessions SET difficulty=MAX(-3,MIN(3,difficulty+?)) WHERE id=?", (-1 if changed else 1, sid))
            known = self.memory(db, row["target"])
            if review["fact"] and review["fact"] not in known["facts"]:
                known["facts"].append(review["fact"][:160])
            if changed:
                known["practice"].append(review["corrected"][:160])
            self.remember(db, row["target"], sid, known)
            plan = lessons.read(row)
            if plan:
                if lessons.progress(plan, message["content"], review, base):
                    plan["status"] = "achieved"
                    db.execute("UPDATE sessions SET finished=? WHERE id=?", (now(), sid))
                db.execute("UPDATE sessions SET lesson=? WHERE id=?", (lessons.write(row, plan), sid))
        return {"assessment": assessment, "word": word, "lesson": plan}

    def finish(self, sid):
        """Stop a lesson before all its goals are reached. They can be taken up again."""
        return self.change_lesson(sid, "active", "ended_early", now())

    def resume(self, sid):
        return self.change_lesson(sid, "ended_early", "active", None)

    def change_lesson(self, sid, before, after, finished):
        with self.open() as db:
            row = self.row(db, sid)
            plan = lessons.read(row)
            if plan and plan["status"] == before and row["turns"]:
                plan.update(status=after, summary=None)
                db.execute("UPDATE sessions SET finished=?,lesson=? WHERE id=?", (finished, lessons.write(row, plan), sid))
        return self.session(sid)

    def corrections(self, sid):
        """The learner's last corrected sentences: [(what they said, the right form)…]."""
        with self.open() as db:
            rows = db.execute("SELECT content,payload FROM messages WHERE session_id=? AND role='user' ORDER BY created DESC,rowid DESC LIMIT 80", (sid,))
            pairs = [(row["content"], (json.loads(row["payload"]).get("assessment") or {}).get("corrected")) for row in rows]
        return [pair for pair in pairs if pair[1]][:5]

    def add_summary(self, sid, summary):
        with self.open() as db:
            row = self.row(db, sid)
            plan = lessons.read(row)
            plan["summary"] = summary
            db.execute("UPDATE sessions SET lesson=? WHERE id=?", (lessons.write(row, plan), sid))
            known = {**self.memory(db, row["target"]), "summary": summary["overview"], "next_step": summary["next_step"]}
            self.remember(db, row["target"], sid, known)
        return self.session(sid)

    def practise(self, sid, index, remembered):
        """Note how well a word of a lesson was remembered."""
        with self.open() as db:
            row = self.row(db, sid)
            plan = lessons.read(row)
            if not plan or type(index) is not int or not 0 <= index < len(plan["words"]):
                raise Problem("badRequest")
            plan["words"][index].update(remembered=remembered is True, reviewed=date.today().isoformat())
            db.execute("UPDATE sessions SET lesson=? WHERE id=?", (lessons.write(row, plan), sid))
        return self.session(sid)

    # ----- the learner's file -------------------------------------------------------------------------

    def memory(self, db, target):
        row = db.execute("SELECT notes FROM learner_notes WHERE target=?", (target,)).fetchone()
        return notes(row["notes"] if row else "{}")

    def remember(self, db, target, sid, known):
        db.execute("INSERT OR REPLACE INTO learner_notes VALUES(?,?,?,?)", (target, sid, json.dumps(known, ensure_ascii=False), now()))

    def dashboard(self):
        prefs, today = self.settings(), date.today()
        target = prefs["target"]
        with self.open() as db:
            sessions = [{**row, "notes": None, "lesson": lessons.read(row)} for row in
                        db.execute("SELECT * FROM sessions WHERE target=? AND turns>0 ORDER BY started DESC LIMIT 200", (target,))]
            books = [dict(row) for row in db.execute("SELECT * FROM bookmarks WHERE target=? ORDER BY created DESC", (target,))]
            days = dict(db.execute("SELECT day,xp FROM activity WHERE target=?", (target,)).fetchall())
            known, started = self.memory(db, target), db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] > 0
        done = [s["topic"] for s in sessions if s["lesson"] and s["lesson"]["status"] in ("achieved", "legacy")]
        back = lambda n: (today - timedelta(days=n)).isoformat()
        first = 0 if back(0) in days else 1
        streak = next(n for n in range(first, len(days) + 2) if back(n) not in days) - first
        return {"settings": prefs, "sessions": sessions, "bookmarks": books, "notes": known, "completed": sorted(set(done)), "started": started,
                "stats": {"xp": sum(days.values()), "today": days.get(back(0), 0), "streak": streak, "lessons": len(done),
                          "week": [{"day": back(n), "xp": days.get(back(n), 0)} for n in range(6, -1, -1)],
                          "due": sum(book["due"] <= back(0) for book in books)}}

    def save_bookmark(self, target, text, note="", **meaning):
        """A word for the notebook, with its meaning in one or more languages."""
        columns = [MEANING[language] for language in meaning]
        with self.open() as db:
            db.execute("INSERT OR IGNORE INTO bookmarks(id,target,text,created,due) VALUES(?,?,?,?,?)",
                       (uuid.uuid4().hex, target, text, now(), date.today().isoformat()))
            db.execute(f"UPDATE bookmarks SET note=?{''.join(f',{column}=?' for column in columns)} WHERE target=? AND text=?",
                       (note, *meaning.values(), target, text))

    def delete_bookmark(self, bid):
        with self.open() as db:
            db.execute("DELETE FROM bookmarks WHERE id=?", (bid,))

    def review_bookmark(self, bid, remembered):
        with self.open() as db:
            book = db.execute("SELECT * FROM bookmarks WHERE id=?", (bid,)).fetchone()
            if book and book["due"] <= date.today().isoformat():
                stage = min(len(DAYS) - 1, book["stage"] + 1) if remembered else 0
                db.execute("UPDATE bookmarks SET stage=?,due=?,reviews=reviews+1 WHERE id=?",
                           (stage, (date.today() + timedelta(days=DAYS[stage])).isoformat(), bid))

    def export(self):
        with self.open() as db:
            tables = [row["name"] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
            return {"format": "parliamo", "version": 2, "exported": now(),
                    "tables": {name: [dict(row) for row in db.execute(f"SELECT * FROM {name}")] for name in tables}}
