"""The people who learn on this computer. Each has their own database; the first one keeps the original."""
import threading
import unicodedata
import uuid
from . import config
from .engine import Problem
from .store import Store, database, now


def name(value):
    value = value.strip() if isinstance(value, str) else ""
    if not 1 <= len(value) <= 40 or any(unicodedata.category(sign).startswith("C") for sign in value):
        raise Problem("badName")
    return value


class Profiles:
    def __init__(self):
        self.stores, self.lock = {"default": Store()}, threading.Lock()
        with self.open_list() as db:
            db.execute("CREATE TABLE IF NOT EXISTS profiles (id TEXT PRIMARY KEY, name TEXT NOT NULL, created TEXT NOT NULL)")
            db.execute("INSERT OR IGNORE INTO profiles VALUES (?,?,?)", ("default", "Mon profil", now()))

    def open_list(self):
        return database(config.DATA / "profiles.sqlite3")

    def list(self):
        with self.open_list() as db:
            return [dict(row) for row in db.execute("SELECT * FROM profiles ORDER BY created,id")]

    def open(self, pid):
        """A profile and its store. Only a name of the list ever becomes the name of a file."""
        profile = next((profile for profile in self.list() if profile["id"] == pid), None)
        if not profile:
            raise Problem("noProfile")
        with self.lock:
            if pid not in self.stores:
                self.stores[pid] = Store(config.DATA / "profiles" / f"{pid}.sqlite3")
            return profile, self.stores[pid]

    def create(self, value, settings):
        profile = {"id": uuid.uuid4().hex, "name": name(value), "created": now()}
        (config.DATA / "profiles").mkdir(exist_ok=True)
        Store(config.DATA / "profiles" / f"{profile['id']}.sqlite3").update_settings(settings)
        with self.open_list() as db:
            db.execute("INSERT INTO profiles VALUES (:id,:name,:created)", profile)
        return profile

    def rename(self, pid, value):
        with self.open_list() as db:
            db.execute("UPDATE profiles SET name=? WHERE id=?", (name(value), pid))
        return self.open(pid)[0]
