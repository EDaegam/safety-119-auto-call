"""SQLite 연결과 테이블. 시간은 모두 한국 시간 ISO 문자열로 저장해 문자열 비교로 정렬한다."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS sensor_readings (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    detector_id TEXT NOT NULL,
    sensor_type TEXT NOT NULL,
    value       REAL,              -- 비어 있으면 센서 고장
    measured_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_readings ON sensor_readings (detector_id, measured_at);

CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    reading_id  INTEGER NOT NULL REFERENCES sensor_readings (id),
    zone_id     TEXT NOT NULL,
    image_file  TEXT NOT NULL,
    received_at TEXT NOT NULL,
    status      TEXT NOT NULL CHECK (status IN ('WAITING', 'CONFIRMED', 'DISMISSED', 'NORMAL', 'MERGED')),
    merged_into INTEGER REFERENCES events (id),  -- 같은 구역의 알림에 묶였으면 그 알림의 id
    shown_id    INTEGER REFERENCES events (id),  -- 묶인 감지가 더 위험하면 화면에 대신 보여줄 감지의 id
    last_received_at TEXT NOT NULL,
    detected_count   INTEGER NOT NULL DEFAULT 1,
    dismiss_cause    TEXT CHECK (dismiss_cause IN ('WELDING', 'LIGHT', 'STEAM_DUST', 'SENSOR_FAULT', 'OTHER'))
);
CREATE INDEX IF NOT EXISTS ix_events_last ON events (last_received_at);
CREATE INDEX IF NOT EXISTS ix_events_waiting ON events (zone_id) WHERE status = 'WAITING';

CREATE TABLE IF NOT EXISTS judgments (
    event_id        INTEGER PRIMARY KEY REFERENCES events (id),
    decision        TEXT NOT NULL CHECK (decision IN ('REPORT', 'REVIEW', 'NORMAL')),
    reason          TEXT NOT NULL,
    image_score     REAL NOT NULL,
    sensor_score    REAL,          -- 센서 고장이면 비어 있음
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

SCHEMA_VERSION = 2

# 센서 고장과 알림 묶기가 생기기 전의 DB를 새 구조로 옮긴다. 도중에 실패하면 원래대로 남는다.
MIGRATE = f"""
PRAGMA foreign_keys = OFF;
PRAGMA legacy_alter_table = ON;
BEGIN IMMEDIATE;
DROP INDEX IF EXISTS ix_readings;
ALTER TABLE sensor_readings RENAME TO old_readings;
ALTER TABLE events RENAME TO old_events;
ALTER TABLE judgments RENAME TO old_judgments;
{SCHEMA}
INSERT INTO sensor_readings (id, detector_id, sensor_type, value, measured_at)
    SELECT id, detector_id, sensor_type, value, measured_at FROM old_readings;
INSERT INTO events (id, reading_id, zone_id, image_file, received_at, status, last_received_at)
    SELECT id, reading_id, zone_id, image_file, received_at, status, received_at FROM old_events;
INSERT INTO judgments SELECT * FROM old_judgments;
DROP TABLE old_judgments;
DROP TABLE old_events;
DROP TABLE old_readings;
PRAGMA user_version = {SCHEMA_VERSION};
COMMIT;
"""


class Database:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            has_data = conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'events'").fetchone()
            if has_data and version == 0:
                conn.executescript(MIGRATE)
            elif version == 1:  # 오탐 원인이 생기기 전
                conn.executescript(f"""
                    BEGIN IMMEDIATE;
                    ALTER TABLE events ADD COLUMN dismiss_cause TEXT
                        CHECK (dismiss_cause IN ('WELDING', 'LIGHT', 'STEAM_DUST', 'SENSOR_FAULT', 'OTHER'));
                    PRAGMA user_version = {SCHEMA_VERSION};
                    COMMIT;""")
            else:
                conn.executescript(SCHEMA + f"PRAGMA user_version = {SCHEMA_VERSION};")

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
