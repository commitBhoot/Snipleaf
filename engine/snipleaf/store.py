"""SQLite store for masked originals and savings statistics."""
import hashlib
import os
import sqlite3
import threading
import time
from pathlib import Path

from .safety import mask

_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS originals (ref TEXT PRIMARY KEY, hash TEXT NOT NULL, body BLOB NOT NULL, created REAL NOT NULL)",
    "CREATE TABLE IF NOT EXISTS stats (tool TEXT, method TEXT, calls INTEGER, before INTEGER, after INTEGER, "
    "PRIMARY KEY (tool, method))",
)


class Store:
    """One locked connection per instance; SQLite's own file lock (30 s wait) covers other processes."""

    def __init__(self, db_path, ttl_days: float = 7):
        self._ttl = ttl_days * 86400
        path = Path(db_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, timeout=30, isolation_level=None, check_same_thread=False)
        if os.name == "posix":
            os.chmod(path, 0o600)
        self._db.execute("PRAGMA secure_delete=ON")
        for statement in _SCHEMA:
            self._db.execute(statement)
        self._db.execute("DELETE FROM originals WHERE created < ?", (time.time() - self._ttl,))

    def put(self, text: str) -> str:
        """Store the masked text; return a short id. The same text gives the same id and renews its lifetime."""
        body = mask(text)[0].encode("utf-8", "surrogatepass")
        digest = self._digest(body)
        with self._lock:
            for size in range(8, len(digest) + 1, 4):  # lengthen the id if another text already owns it
                ref = digest[:size]
                # One atomic statement: no row comes back when `ref` belongs to a different text.
                row = self._db.execute(
                    "INSERT INTO originals VALUES (?, ?, ?, ?) ON CONFLICT(ref) DO UPDATE "
                    "SET created = excluded.created WHERE hash = excluded.hash RETURNING ref",
                    (ref, digest, body, time.time())).fetchall()
                if row:
                    return ref
        raise RuntimeError("hash collision")

    def get(self, ref: str) -> str | None:
        with self._lock:
            row = self._db.execute("SELECT body FROM originals WHERE ref = ? AND created >= ?",
                                   (ref, time.time() - self._ttl)).fetchone()
        return row[0].decode("utf-8", "surrogatepass") if row else None

    def record(self, tool: str, method: str, before: int, after: int) -> None:
        with self._lock:
            self._db.execute(
                "INSERT INTO stats VALUES (?, ?, 1, ?, ?) ON CONFLICT(tool, method) DO UPDATE SET "
                "calls = calls + 1, before = before + excluded.before, after = after + excluded.after",
                (mask(tool)[0], mask(method)[0], before, after))

    def totals(self) -> list[dict]:
        with self._lock:
            rows = self._db.execute("SELECT tool, method, calls, before, after FROM stats ORDER BY tool, method").fetchall()
        return [dict(zip(("tool", "method", "calls", "before", "after"), row)) for row in rows]

    def close(self) -> None:
        with self._lock:
            self._db.close()

    @staticmethod
    def _digest(body: bytes) -> str:
        return hashlib.sha256(body).hexdigest()
