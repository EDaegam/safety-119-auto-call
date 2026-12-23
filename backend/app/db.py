"""SQLite 연결과 테이블. 시간은 모두 한국 시간 ISO 문자열로 저장해 문자열 비교로 정렬한다."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS sensor_readings (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    detector_id TEXT NOT NULL,
    sensor_type TEXT NOT NULL,
    value       REAL NOT NULL,
    measured_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_readings ON sensor_readings (detector_id, measured_at);

CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    reading_id  INTEGER NOT NULL REFERENCES sensor_readings (id),
    zone_id     TEXT NOT NULL,
    image_file  TEXT NOT NULL,
    received_at TEXT NOT NULL,
    status      TEXT NOT NULL CHECK (status IN ('WAITING', 'CONFIRMED', 'DISMISSED', 'NORMAL'))
);
CREATE INDEX IF NOT EXISTS ix_events_received ON events (received_at);

CREATE TABLE IF NOT EXISTS judgments (
    event_id        INTEGER PRIMARY KEY REFERENCES events (id),
    decision        TEXT NOT NULL CHECK (decision IN ('REPORT', 'REVIEW', 'NORMAL')),
    reason          TEXT NOT NULL,
    image_score     REAL NOT NULL,
    sensor_score    REAL NOT NULL,
    sensor_abnormal INTEGER NOT NULL,
    features        TEXT NOT NULL,
    boxes           TEXT NOT NULL,
    shap            TEXT,
    model_version   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reports (
    receipt_no  TEXT PRIMARY KEY,
    event_id    INTEGER NOT NULL UNIQUE REFERENCES events (id),
    status      TEXT NOT NULL,
    received_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS event_history (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id INTEGER NOT NULL REFERENCES events (id),
    at       TEXT NOT NULL,
    action   TEXT NOT NULL,
    actor    TEXT NOT NULL,
    detail   TEXT NOT NULL
);
"""


class Database:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def connect(self, write: bool = False):
        """요청마다 새로 연결한다. write=True면 처음부터 쓰기 잠금을 잡고, 오류가 나면 되돌린다."""
        conn = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            if write:
                conn.execute("BEGIN IMMEDIATE")
            yield conn
            if write:
                conn.execute("COMMIT")
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()
