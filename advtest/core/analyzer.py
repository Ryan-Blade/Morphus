"""Deterministic topic and assumption analysis with misconception retrieval."""

from __future__ import annotations

import re
from typing import Any

from .store import MisconceptionStore
from .types import Analysis, Problem


_TOPIC_TERMS: dict[str, tuple[str, ...]] = {
    "binary_search": ("binary search", "lower bound", "upper bound", "first element not less"),
    "greedy": ("greedy", "coin change", "locally optimal", "largest coin"),
    "dp": ("dynamic programming", "optimal substructure", "minimum number of coins", "dp state"),
    "graph": ("graph", "shortest path", "dijkstra", "edge weight", "vertices"),
    "sorting": ("sort", "sorted array", "ascending order", "descending order", "duplicates"),
    "strings": ("string", "substring", "character", "case sensitive"),
    "math": ("sum", "integer", "modulo", "remainder", "product", "arithmetic"),
}
_WORDS = re.compile(r"[a-z0-9]+", re.IGNORECASE)


def _classify(problem: Problem, text: str) -> tuple[str, list[str]]:
    lowered = text.lower()
    scores: list[tuple[int, str, list[str]]] = []
    for topic, terms in _TOPIC_TERMS.items():
        matched = [term for term in terms if term in lowered]
        if matched:
            scores.append((sum(len(term.split()) for term in matched), topic, matched))
    if scores:
        scores.sort(key=lambda item: (-item[0], item[1]))
        return scores[0][1], scores[0][2]
    if problem.topic:
        return problem.topic, _WORDS.findall(problem.topic.lower())
    return "implementation", []


def analyze(problem: Problem, store: MisconceptionStore | None = None) -> Analysis:
    """Infer a topic, state input assumptions, and retrieve likely mistakes."""
    text = f"{problem.title}. {problem.statement}"
    topic, keywords = _classify(problem, text)
    owned_store = store is None
    store = store or MisconceptionStore()
    try:
        misconceptions = store.search(text, top_k=6)
    finally:
        if owned_store:
            store.close()

    assumptions: list[str] = []
    for name, constraint in problem.constraints.items():
        unit = "integer" if constraint.kind == "int" else "number"
        assumptions.append(f"{name} is a {unit} in [{constraint.minimum}, {constraint.maximum}].")
        if constraint.repeated:
            count = constraint.count if isinstance(constraint.count, int) else f"the value of {constraint.count}"
            assumptions.append(f"{name} contains exactly {count} value(s).")
    for record in misconceptions:
        assumption = record.get("assumption")
        if assumption and assumption not in assumptions:
            assumptions.append(str(assumption))
    return Analysis(topic=topic, keywords=keywords, assumptions=assumptions, misconceptions=misconceptions)
