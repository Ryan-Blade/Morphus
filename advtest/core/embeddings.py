"""Stable, dependency-free feature hashing for local misconception retrieval."""

from __future__ import annotations

import hashlib
import math
import re


_TOKEN_RE = re.compile(r"[a-z0-9]+", re.IGNORECASE)


def embed(text: str, dim: int = 128) -> list[float]:
    """Return an L2-normalized vector using stable signed SHA-256 feature hashing.

    Words and adjacent word pairs are included so phrases such as "integer
    overflow" have a little more retrieval signal than unrelated word bags.
    The implementation deliberately avoids Python's process-salted ``hash``.
    """
    if dim <= 0:
        raise ValueError("dim must be positive")
    tokens = _TOKEN_RE.findall(str(text).lower())
    features = tokens + [f"{a}_{b}" for a, b in zip(tokens, tokens[1:])]
    vector = [0.0] * dim
    for token in features:
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        index = int.from_bytes(digest[:8], "big") % dim
        sign = 1.0 if digest[8] & 1 else -1.0
        vector[index] += sign
    norm = math.sqrt(sum(value * value for value in vector))
    if norm:
        vector = [value / norm for value in vector]
    return vector


def cosine(a: list[float] | tuple[float, ...], b: list[float] | tuple[float, ...]) -> float:
    """Compute cosine similarity; empty or zero vectors have similarity zero."""
    if len(a) != len(b):
        raise ValueError("vectors must have the same dimension")
    if not a:
        return 0.0
    dot = sum(float(x) * float(y) for x, y in zip(a, b))
    norm_a = math.sqrt(sum(float(x) ** 2 for x in a))
    norm_b = math.sqrt(sum(float(y) ** 2 for y in b))
    if not norm_a or not norm_b:
        return 0.0
    return max(-1.0, min(1.0, dot / (norm_a * norm_b)))
