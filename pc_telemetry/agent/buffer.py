"""Local outbox (SQLite) so nothing is lost while the server is unreachable.

Every telemetry sample and status event is written here first and deleted
only after the server confirms it. Status events (sleep, shutdown, lock...)
are never dropped; if the outbox grows past its limit, the oldest telemetry
samples are discarded first and the loss is logged.
"""
import json
import logging
import sqlite3
import threading
from pathlib import Path

log = logging.getLogger("labtwin.buffer")

KINDS = ("telemetry", "status")


class Outbox:
    def __init__(self, path: Path, max_samples: int = 60000):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.max_samples = max_samples
        self._lock = threading.Lock()
        self._db = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS outbox (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, "
            "payload TEXT NOT NULL)"
        )

    def put(self, kind: str, payload: dict):
        assert kind in KINDS
        with self._lock:
            self._db.execute("INSERT INTO outbox (kind, payload) VALUES (?, ?)", (kind, json.dumps(payload)))
            if kind == "telemetry":
                self._trim()

    def _trim(self):
        (n,) = self._db.execute("SELECT COUNT(*) FROM outbox WHERE kind='telemetry'").fetchone()
        excess = n - self.max_samples
        if excess > 0:
            self._db.execute(
                "DELETE FROM outbox WHERE id IN (SELECT id FROM outbox WHERE kind='telemetry' ORDER BY id LIMIT ?)",
                (excess,),
            )
            log.warning("Outbox full: discarded %d oldest telemetry sample(s)", excess)

    def peek(self, kind: str, limit: int):
        with self._lock:
            rows = self._db.execute(
                "SELECT id, payload FROM outbox WHERE kind=? ORDER BY id LIMIT ?", (kind, limit)
            ).fetchall()
        return [(i, json.loads(p)) for i, p in rows]

    def delete(self, ids):
        if not ids:
            return
        with self._lock:
            self._db.executemany("DELETE FROM outbox WHERE id=?", [(i,) for i in ids])

    def count(self, kind: str | None = None) -> int:
        with self._lock:
            if kind:
                return self._db.execute("SELECT COUNT(*) FROM outbox WHERE kind=?", (kind,)).fetchone()[0]
            return self._db.execute("SELECT COUNT(*) FROM outbox").fetchone()[0]

    def close(self):
        with self._lock:
            self._db.close()
