import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional

import pandas as pd

from app.core.models import EVENT_COLUMNS

SCHEMA = """
CREATE TABLE IF NOT EXISTS raw_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    timestamp_ms INTEGER NOT NULL,
    section TEXT,
    tag TEXT,
    css_selector TEXT,
    text_snippet TEXT,
    x REAL,
    y REAL,
    value REAL NOT NULL DEFAULT 0,
    is_conversion INTEGER NOT NULL DEFAULT 0,
    source TEXT NOT NULL DEFAULT 'live'
);
CREATE INDEX IF NOT EXISTS idx_raw_events_session ON raw_events (session_id);
CREATE INDEX IF NOT EXISTS idx_raw_events_source ON raw_events (source);

CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS model_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    model_type TEXT NOT NULL,
    n_sessions INTEGER NOT NULL,
    metrics_json TEXT NOT NULL
);
"""


class Database:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self.connection() as conn:
            conn.executescript(SCHEMA)

    def insert_events(self, events: pd.DataFrame, source: str = "live") -> int:
        if events.empty:
            return 0
        frame = events.loc[:, list(EVENT_COLUMNS)].astype(object)
        frame = frame.where(frame.notna(), None)
        rows = [(*row, source) for row in frame.to_numpy().tolist()]
        columns = ", ".join((*EVENT_COLUMNS, "source"))
        placeholders = ", ".join("?" * (len(EVENT_COLUMNS) + 1))
        with self.connection() as conn:
            conn.executemany(
                f"INSERT INTO raw_events ({columns}) VALUES ({placeholders})", rows
            )
        return len(rows)

    def delete_events(self, source: Optional[str] = None) -> None:
        with self.connection() as conn:
            if source is None:
                conn.execute("DELETE FROM raw_events")
            else:
                conn.execute("DELETE FROM raw_events WHERE source = ?", (source,))

    def load_events(self) -> pd.DataFrame:
        columns = ", ".join(EVENT_COLUMNS)
        with self.connection() as conn:
            return pd.read_sql_query(
                f"SELECT {columns} FROM raw_events ORDER BY id", conn
            )

    def event_counts(self) -> dict[str, int]:
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT source, COUNT(*) AS n FROM raw_events GROUP BY source"
            ).fetchall()
        return {row["source"]: int(row["n"]) for row in rows}

    def replace_sessions(self, sessions: pd.DataFrame) -> None:
        with self.connection() as conn:
            sessions.to_sql("sessions", conn, if_exists="replace", index=False)

    def load_sessions(self) -> pd.DataFrame:
        with self.connection() as conn:
            return pd.read_sql_query("SELECT * FROM sessions", conn)

    def save_model_run(self, model_type: str, metrics: dict, n_sessions: int) -> None:
        created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self.connection() as conn:
            conn.execute(
                "INSERT INTO model_runs (created_at, model_type, n_sessions, metrics_json)"
                " VALUES (?, ?, ?, ?)",
                (created_at, model_type, n_sessions, json.dumps(metrics)),
            )

    def latest_model_run(self, model_type: str) -> Optional[dict]:
        with self.connection() as conn:
            row = conn.execute(
                "SELECT created_at, n_sessions, metrics_json FROM model_runs"
                " WHERE model_type = ? ORDER BY id DESC LIMIT 1",
                (model_type,),
            ).fetchone()
        if row is None:
            return None
        return {
            "created_at": row["created_at"],
            "n_sessions": row["n_sessions"],
            "metrics": json.loads(row["metrics_json"]),
        }
