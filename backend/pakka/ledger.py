"""Append-only event log in SQLite. Each entry carries the hash of the one before it."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone

GENESIS = "0" * 64


@dataclass(frozen=True)
class Event:
    seq: int
    at: str
    type: str
    payload: dict
    prev: str
    hash: str


def _hash(case_id: str, seq: int, at: str, type_: str, body: str, prev: str) -> str:
    return hashlib.sha256("\x1f".join([case_id, str(seq), at, type_, body, prev]).encode()).hexdigest()


class Ledger:
    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path, timeout=10, isolation_level=None,
                                  check_same_thread=False)   # one request, one connection
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS events(
            case_id TEXT, seq INTEGER, at TEXT, type TEXT, payload TEXT, prev TEXT, hash TEXT,
            PRIMARY KEY(case_id, seq));
        CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events
            BEGIN SELECT RAISE(ABORT, 'the ledger is append-only'); END;
        CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events
            BEGIN SELECT RAISE(ABORT, 'the ledger is append-only'); END;
        """)

    def append(self, case_id: str, type_: str, payload: dict) -> Event:
        body = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        at = datetime.now(timezone.utc).isoformat()
        self.db.execute("BEGIN IMMEDIATE")     # two requests can never take the same place in the chain
        try:
            row = self.db.execute(
                "SELECT seq, hash FROM events WHERE case_id=? ORDER BY seq DESC LIMIT 1", (case_id,)).fetchone()
            seq, prev = (row[0] + 1, row[1]) if row else (1, GENESIS)
            digest = _hash(case_id, seq, at, type_, body, prev)
            self.db.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?)",
                            (case_id, seq, at, type_, body, prev, digest))
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        return Event(seq, at, type_, json.loads(body), prev, digest)

    def events(self, case_id: str) -> list[Event]:
        rows = self.db.execute("SELECT seq,at,type,payload,prev,hash FROM events WHERE case_id=? ORDER BY seq",
                               (case_id,))
        return [Event(s, a, t, json.loads(p), pr, h) for s, a, t, p, pr, h in rows]

    def case_ids(self) -> list[str]:
        """Newest activity first."""
        return [r[0] for r in self.db.execute("SELECT case_id FROM events GROUP BY case_id ORDER BY MAX(at) DESC")]

    def close(self) -> None:
        self.db.close()

    def verify(self, case_id: str) -> bool:
        prev = GENESIS
        for n, (seq, at, type_, body, p, h) in enumerate(self.db.execute(
                "SELECT seq,at,type,payload,prev,hash FROM events WHERE case_id=? ORDER BY seq", (case_id,)), 1):
            if seq != n or p != prev or h != _hash(case_id, seq, at, type_, body, p):
                return False
            prev = h
        return True

    def photo_seen_elsewhere(self, sha256: str, case_id: str) -> bool:
        for (body,) in self.db.execute("SELECT payload FROM events WHERE type='evidence' AND case_id<>?", (case_id,)):
            if json.loads(body).get("sha256") == sha256:
                return True
        return False
