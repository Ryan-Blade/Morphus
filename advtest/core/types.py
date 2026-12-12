"""Shared, serializable data types used across the pipeline."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Constraint:
    name: str
    minimum: int | float
    maximum: int | float
    count: int | str | None = None
    kind: str = "int"
    decimals: int | None = None

    @property
    def repeated(self) -> bool:
        return self.count is not None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Problem:
    title: str
    statement: str
    constraints: dict[str, Constraint]
    topic: str | None = None
    input_format: list[str] | None = None
    time_limit_ms: int = 5000
    misconception_overrides: dict[str, dict[str, Any]] = field(default_factory=dict)
    intended: str | dict[str, Any] | None = None
    candidates: list[str | dict[str, Any]] = field(default_factory=list)
    base_dir: Path = field(default_factory=Path.cwd)

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "statement": self.statement,
            "topic": self.topic,
            "constraints": {name: item.to_dict() for name, item in self.constraints.items()},
            "input_format": self.input_format,
            "time_limit_ms": self.time_limit_ms,
            "misconception_overrides": self.misconception_overrides,
            "intended": self.intended,
            "candidates": self.candidates,
            "base_dir": str(self.base_dir),
        }


@dataclass
class Test:
    id: int
    misconception_id: str
    input: str
    values: dict[str, Any]
    kind: str
    why: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Analysis:
    topic: str
    keywords: list[str]
    assumptions: list[str]
    misconceptions: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
