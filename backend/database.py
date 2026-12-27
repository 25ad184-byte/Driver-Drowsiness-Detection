"""SQLite storage. Only numbers and event text are saved, never camera images."""
import sqlite3
import threading
from contextlib import closing

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions(
  id INTEGER PRIMARY KEY AUTOINCREMENT, driver_id TEXT, sensitivity TEXT,
  start REAL, end REAL, duration REAL DEFAULT 0, alerts INTEGER DEFAULT 0,
  warnings INTEGER DEFAULT 0, yawns INTEGER DEFAULT 0, blinks INTEGER DEFAULT 0,
  avg_score REAL DEFAULT 0, max_score REAL DEFAULT 0, max_level TEXT DEFAULT 'SAFE',
  max_perclos REAL DEFAULT 0, longest_closure REAL DEFAULT 0,
  frames INTEGER DEFAULT 0, face_pct REAL DEFAULT 0, avg_ms REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER, ts REAL, event TEXT, severity TEXT);
CREATE TABLE IF NOT EXISTS samples(
  session_id INTEGER, ts REAL, t REAL, score REAL, closure REAL, perclos REAL,
  blink_rate INTEGER, yawn_rate INTEGER, pitch REAL, confidence REAL, status TEXT);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE INDEX IF NOT EXISTS i_samples ON samples(session_id);
CREATE INDEX IF NOT EXISTS i_events ON events(session_id);
"""


class Database:
    def __init__(self, path=None):
        self.path = path or config.DB_PATH
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self._lock, closing(self._connect()) as con, con:
            con.executescript(SCHEMA)

    def _connect(self):
        con = sqlite3.connect(self.path, timeout=10)
        con.row_factory = sqlite3.Row
        return con

    def execute(self, sql, args=()):
        with self._lock, closing(self._connect()) as con, con:
            return con.execute(sql, args).lastrowid

    def query(self, sql, args=()):
        with self._lock, closing(self._connect()) as con, con:
            return [dict(r) for r in con.execute(sql, args)]
