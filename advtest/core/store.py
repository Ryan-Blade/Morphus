"""SQLite-backed misconception store with deterministic hybrid search."""

from __future__ import annotations

import json
import re
import sqlite3
import threading
from pathlib import Path
from typing import Any, Iterable

from .embeddings import cosine, embed
from .ontology import seed_misconceptions
from .paths import data_dir


_WORDS = re.compile(r"[a-z0-9]+", re.IGNORECASE)


class MisconceptionStore:
    """Store misconception records and retrieve them with lexical + vector scores."""

    def __init__(self, db_path: str | Path | None = None):
        path = Path(db_path) if db_path is not None else data_dir() / "misconceptions.sqlite3"
        if str(path) != ":memory:":
            path.parent.mkdir(parents=True, exist_ok=True)
        self.db_path = str(path)
        self._lock = threading.RLock()
        self._connection = sqlite3.connect(self.db_path, check_same_thread=False)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.execute(
            """CREATE TABLE IF NOT EXISTS misconceptions (
                id TEXT PRIMARY KEY,
                topic TEXT NOT NULL,
                pattern TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                assumption TEXT NOT NULL,
                generator_hint TEXT NOT NULL,
                profile TEXT NOT NULL,
                embedding BLOB NOT NULL
            )"""
        )
        self._connection.commit()
        with self._lock:
            count = self._connection.execute("SELECT COUNT(*) FROM misconceptions").fetchone()[0]
        if count == 0:
            self.upsert_many(seed_misconceptions())

    def close(self) -> None:
        with self._lock:
            self._connection.close()

    def __enter__(self) -> "MisconceptionStore":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def upsert_many(self, records: Iterable[dict[str, Any]]) -> None:
        rows = []
        for record in records:
            required = ("id", "topic", "pattern", "title", "description", "generator_hint", "profile")
            missing = [key for key in required if key not in record]
            if missing:
                raise ValueError(f"misconception missing required fields: {', '.join(missing)}")
            vector = record.get("embedding")
            if isinstance(vector, (bytes, bytearray)):
                encoded = bytes(vector)
            else:
                if vector is None:
                    vector = embed(" ".join((record["pattern"], record["title"], record["description"])))
                encoded = json.dumps(list(vector), separators=(",", ":")).encode("utf-8")
            rows.append(
                (
                    str(record["id"]),
                    str(record["topic"]),
                    str(record["pattern"]),
                    str(record["title"]),
                    str(record["description"]),
                    str(record.get("assumption", "")),
                    str(record["generator_hint"]),
                    str(record["profile"]),
                    sqlite3.Binary(encoded),
                )
            )
        if not rows:
            return
        with self._lock:
            self._connection.executemany(
                """INSERT INTO misconceptions
                (id, topic, pattern, title, description, assumption, generator_hint, profile, embedding)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                  topic=excluded.topic, pattern=excluded.pattern, title=excluded.title,
                  description=excluded.description, assumption=excluded.assumption,
                  generator_hint=excluded.generator_hint, profile=excluded.profile,
                  embedding=excluded.embedding""",
                rows,
            )
            self._connection.commit()

    @staticmethod
    def _decode(row: sqlite3.Row) -> dict[str, Any]:
        record = dict(row)
        raw = record.get("embedding")
        try:
            record["embedding"] = json.loads(bytes(raw).decode("utf-8")) if raw else []
        except (UnicodeDecodeError, json.JSONDecodeError, TypeError):
            record["embedding"] = []
        return record

    def get(self, misconception_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._connection.execute(
                "SELECT * FROM misconceptions WHERE id = ?", (misconception_id,)
            ).fetchone()
        return self._decode(row) if row else None

    def all(self, topic: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            if topic is None:
                rows = self._connection.execute("SELECT * FROM misconceptions ORDER BY id").fetchall()
            else:
                rows = self._connection.execute(
                    "SELECT * FROM misconceptions WHERE topic = ? ORDER BY id", (topic,)
                ).fetchall()
        return [self._decode(row) for row in rows]

    def search(self, query: str, topic: str | None = None, top_k: int = 5) -> list[dict[str, Any]]:
        if top_k <= 0:
            return []
        query_words = set(_WORDS.findall(query.lower()))
        query_vector = embed(query)
        records = self.all(topic)
        ranked: list[dict[str, Any]] = []
        for record in records:
            text = " ".join(
                str(record.get(key, ""))
                for key in ("pattern", "title", "description", "assumption", "generator_hint")
            ).lower()
            record_words = set(_WORDS.findall(text))
            overlap = len(query_words & record_words) / max(1, len(query_words))
            vector_score = cosine(query_vector, record.get("embedding", []))
            record["score"] = vector_score + 0.5 * overlap
            ranked.append(record)
        ranked.sort(key=lambda item: (-item["score"], item["id"]))
        return ranked[:top_k]
