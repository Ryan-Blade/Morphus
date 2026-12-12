"""Local-only memory for reference solutions that passed generated test suites."""

from __future__ import annotations

import hashlib
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .paths import data_dir


class SolutionMemory:
    """Keep opt-in reference source locally with explicit validation evidence."""

    def __init__(self, db_path: str | Path | None = None):
        path = Path(db_path) if db_path is not None else data_dir() / "learned_solutions.sqlite3"
        if str(path) != ":memory:":
            path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(str(path), check_same_thread=False)
        self._connection.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        self._connection.execute(
            """CREATE TABLE IF NOT EXISTS learned_solutions (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                topic TEXT NOT NULL,
                statement TEXT NOT NULL,
                language TEXT NOT NULL,
                code TEXT NOT NULL,
                digest TEXT NOT NULL UNIQUE,
                validation_count INTEGER NOT NULL,
                validation_status TEXT NOT NULL,
                created_at TEXT NOT NULL
            )"""
        )
        self._connection.commit()

    def remember_solution(
        self,
        title: str,
        topic: str,
        statement: str,
        language: str,
        code: str,
        validation_count: int,
        validation_status: str = "passed_generated_tests",
    ) -> dict[str, Any]:
        digest = hashlib.sha256(code.encode("utf-8")).hexdigest()
        now = datetime.now(timezone.utc).isoformat()
        with self._lock:
            existing = self._connection.execute(
                "SELECT id FROM learned_solutions WHERE digest = ?", (digest,)
            ).fetchone()
            record_id = existing["id"] if existing else uuid.uuid4().hex
            self._connection.execute(
                """INSERT INTO learned_solutions
                (id, title, topic, statement, language, code, digest, validation_count, validation_status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(digest) DO UPDATE SET
                  title=excluded.title, topic=excluded.topic, statement=excluded.statement,
                  language=excluded.language, code=excluded.code,
                  validation_count=MAX(learned_solutions.validation_count, excluded.validation_count),
                  validation_status=excluded.validation_status, created_at=excluded.created_at""",
                (record_id, title, topic, statement, language, code, digest, max(0, validation_count), validation_status, now),
            )
            self._connection.commit()
        return self.get_solution(record_id)  # type: ignore[return-value]

    def list_solutions(self, topic: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
        with self._lock:
            if topic is None:
                rows = self._connection.execute(
                    "SELECT * FROM learned_solutions ORDER BY created_at DESC, id LIMIT ?", (max(0, limit),)
                ).fetchall()
            else:
                rows = self._connection.execute(
                    "SELECT * FROM learned_solutions WHERE topic = ? ORDER BY created_at DESC, id LIMIT ?",
                    (topic, max(0, limit)),
                ).fetchall()
        return [dict(row) for row in rows]

    def get_solution(self, record_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._connection.execute(
                "SELECT * FROM learned_solutions WHERE id = ?", (record_id,)
            ).fetchone()
        return dict(row) if row else None

    def close(self) -> None:
        with self._lock:
            self._connection.close()

    def __enter__(self) -> "SolutionMemory":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
