import sqlite3
from contextlib import closing
from pathlib import Path

from .models import History


class Store:
    def __init__(self, path: Path):
        self.path = path

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, kind TEXT NOT NULL, stamp TEXT NOT NULL, body TEXT NOT NULL)")
            db.execute("CREATE INDEX IF NOT EXISTS history_lookup ON events(kind,stamp DESC)")

    def ready(self):
        with closing(sqlite3.connect(self.path, timeout=1)) as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("SELECT id FROM events LIMIT 1")
            db.rollback()

    def record(self, event: History):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT OR IGNORE INTO events VALUES (?,?,?,?)", (event.id,event.event_type,event.timestamp.isoformat(),event.model_dump_json()))

    def read(self, kind: str, limit: int):
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("SELECT body FROM events WHERE kind=? ORDER BY stamp DESC,id LIMIT ?", (kind,limit))
            return [History.model_validate_json(row[0]) for row in rows]
