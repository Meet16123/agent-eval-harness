"""SQLite-backed results store. One row per rollout."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


@dataclass
class RolloutRecord:
    run_id: str
    task_id: str
    model: str
    tier: str
    failure_mode: str
    passed: bool
    n_tool_calls: int
    wall_time_s: float
    prompt_tokens: int | None
    completion_tokens: int | None
    trajectory_path: str  # path to JSONL on disk
    created_at: str


SCHEMA = """
CREATE TABLE IF NOT EXISTS rollouts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    task_id TEXT NOT NULL,
    model TEXT NOT NULL,
    tier TEXT NOT NULL,
    failure_mode TEXT NOT NULL,
    passed INTEGER NOT NULL,
    n_tool_calls INTEGER NOT NULL,
    wall_time_s REAL NOT NULL,
    prompt_tokens INTEGER,
    completion_tokens INTEGER,
    trajectory_path TEXT NOT NULL,
    created_at TEXT NOT NULL,
    extra_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_rollouts_run ON rollouts(run_id);
CREATE INDEX IF NOT EXISTS idx_rollouts_model ON rollouts(model);
CREATE INDEX IF NOT EXISTS idx_rollouts_task ON rollouts(task_id);
"""


class ResultsStore:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            c.executescript(SCHEMA)

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def insert(self, record: RolloutRecord, *, extra: dict | None = None) -> None:
        with self._conn() as c:
            c.execute(
                """
                INSERT INTO rollouts
                (run_id, task_id, model, tier, failure_mode, passed,
                 n_tool_calls, wall_time_s, prompt_tokens, completion_tokens,
                 trajectory_path, created_at, extra_json)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    record.run_id, record.task_id, record.model, record.tier,
                    record.failure_mode, int(record.passed), record.n_tool_calls,
                    record.wall_time_s, record.prompt_tokens, record.completion_tokens,
                    record.trajectory_path, record.created_at,
                    json.dumps(extra) if extra else None,
                ),
            )

    def fetch_run(self, run_id: str) -> list[dict]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT * FROM rollouts WHERE run_id = ? ORDER BY task_id",
                (run_id,),
            ).fetchall()
        return [dict(r) for r in rows]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
