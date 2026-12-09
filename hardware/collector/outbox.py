"""SQLite outbox: readings wait here until the server confirms them."""
import json
import logging
import sqlite3
import threading
from pathlib import Path

log = logging.getLogger("labtwin.outbox")


class Outbox:
    def __init__(self, path: Path, max_items: int = 200000):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.max_items = max_items
        self._lock = threading.Lock()
        self._db = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("CREATE TABLE IF NOT EXISTS outbox (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                         "endpoint TEXT NOT NULL, payload TEXT NOT NULL)")

    def put(self, endpoint: str, payload: dict):
        with self._lock:
            self._db.execute("INSERT INTO outbox (endpoint, payload) VALUES (?, ?)", (endpoint, json.dumps(payload)))
            (n,) = self._db.execute("SELECT COUNT(*) FROM outbox").fetchone()
            if n > self.max_items:
                self._db.execute("DELETE FROM outbox WHERE id IN (SELECT id FROM outbox ORDER BY id LIMIT ?)",
                                 (n - self.max_items,))
                log.warning("Outbox full: discarded %d oldest reading(s)", n - self.max_items)

    def peek(self, limit: int):
        with self._lock:
            rows = self._db.execute("SELECT id, endpoint, payload FROM outbox ORDER BY id LIMIT ?", (limit,)).fetchall()
        return [(i, e, json.loads(p)) for i, e, p in rows]

    def delete(self, item_id: int):
        with self._lock:
            self._db.execute("DELETE FROM outbox WHERE id=?", (item_id,))

    def count(self) -> int:
        with self._lock:
            return self._db.execute("SELECT COUNT(*) FROM outbox").fetchone()[0]

    def close(self):
        with self._lock:
            self._db.close()
