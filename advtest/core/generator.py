"""Seeded, constraint-aware test generation guided by misconception profiles."""

from __future__ import annotations

import json
import random
from collections.abc import Mapping, Sequence
from typing import Any

from .constraints import render_input, resolve_count, validate_values
from .ontology import SEED_MISCONCEPTIONS
from .store import MisconceptionStore
from .types import Constraint, Problem, Test


MAX_GENERATED_VALUES = 200_000
_PROFILE_COUNT = {
    "all_max": 3,
    "overflow_int_sum": 3,
    "alternating_extremes": 4,
    "min_size": 1,
    "all_equal": 3,
    "sorted_ascending": 6,
    "sorted_descending": 6,
    "float_precision": 4,
    "stress_targeted": 1000,
    "stress_max": MAX_GENERATED_VALUES,
}


def _clamp(value: int | float, constraint: Constraint) -> int | float:
    return min(constraint.maximum, max(constraint.minimum, value))


def _count_scalar_names(problem: Problem) -> set[str]:
    return {
        constraint.count
        for constraint in problem.constraints.values()
        if isinstance(constraint.count, str)
    }


def _random_value(constraint: Constraint, rng: random.Random) -> int | float:
    if constraint.kind == "int":
        return rng.randint(int(constraint.minimum), int(constraint.maximum))
    value = rng.uniform(float(constraint.minimum), float(constraint.maximum))
    return round(value, constraint.decimals if constraint.decimals is not None else 4)


def _profile_value(constraint: Constraint, index: int, length: int, profile: str, rng: random.Random) -> int | float:
    low, high = constraint.minimum, constraint.maximum
    if profile in {"all_max", "overflow_int_sum"}:
        return high
    if profile == "all_min" or profile == "negative":
        return low
    if profile == "zeros":
        return _clamp(0, constraint)
    if profile in {"all_equal", "duplicate", "duplicate_not_handled"}:
        return _clamp(low if low == high else 1, constraint)
    if profile == "alternating_extremes":
        return low if index % 2 == 0 else high
    if profile == "sorted_ascending":
        if length <= 1:
            return low
        value = low + (high - low) * index / (length - 1)
        return int(round(value)) if constraint.kind == "int" else round(value, constraint.decimals or 4)
    if profile == "sorted_descending":
        return _profile_value(constraint, length - index - 1, length, "sorted_ascending", rng)
    if profile == "float_precision":
        if constraint.kind == "float":
            decimals = constraint.decimals if constraint.decimals is not None else 6
            base = _clamp(0.1, constraint)
            candidate = float(base) + (index * (10.0 ** (-max(1, decimals))))
            return round(float(_clamp(candidate, constraint)), decimals)
        return low if index % 2 == 0 else high
    if profile == "case_variants":
        return low if index % 2 == 0 else high
    return _random_value(constraint, rng)


def _make_values(
    problem: Problem,
    profile: str,
    rng: random.Random,
    override: Mapping[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Build one profile-shaped case. Return None if its required size is unsafe."""
    override = dict(override or {})
    count_names = _count_scalar_names(problem)
    values: dict[str, Any] = {}

    for name, constraint in problem.constraints.items():
        if constraint.repeated:
            continue
        if name in override:
            values[name] = override[name]
        elif name in count_names:
            desired = _PROFILE_COUNT.get(profile, 5)
            if profile in {"stress_max", "stress_targeted"}:
                cap = MAX_GENERATED_VALUES if profile == "stress_max" else 1000
                desired = min(int(constraint.maximum), cap)
            values[name] = int(_clamp(desired, constraint))
        elif profile in {"all_max", "overflow_int_sum", "stress_max", "stress_targeted"}:
            values[name] = constraint.maximum
        elif profile in {"all_min", "negative", "min_size"}:
            values[name] = constraint.minimum
        elif profile == "zeros":
            values[name] = _clamp(0, constraint)
        elif profile in {"alternating_extremes", "float_precision", "all_equal", "sorted_ascending", "sorted_descending"}:
            values[name] = _clamp(6, constraint) if profile == "alternating_extremes" else constraint.minimum
        else:
            values[name] = _random_value(constraint, rng)

    # If an override supplies a repeated array but omits its scalar length, infer it.
    for name, constraint in problem.constraints.items():
        if constraint.repeated and isinstance(constraint.count, str):
            supplied = override.get(name)
            if isinstance(supplied, Sequence) and not isinstance(supplied, (str, bytes)):
                if constraint.count not in override:
                    length_constraint = problem.constraints[constraint.count]
                    values[constraint.count] = int(_clamp(len(supplied), length_constraint))

    for name, constraint in problem.constraints.items():
        if not constraint.repeated:
            continue
        try:
            count = resolve_count(problem, values)[name]
        except ValueError:
            return None
        if count > MAX_GENERATED_VALUES:
            return None
        supplied = override.get(name)
        if supplied is not None:
            values[name] = list(supplied) if isinstance(supplied, Sequence) and not isinstance(supplied, (str, bytes)) else supplied
        else:
            values[name] = [
                _profile_value(constraint, index, count, profile, rng)
                for index in range(count)
            ]

    # Preserve only schema variables so an override cannot smuggle arbitrary fields.
    return {name: values[name] for name in problem.constraints if name in values}


def _record_for(identifier: str, records: list[dict[str, Any]]) -> dict[str, Any]:
    for record in records:
        if record.get("id") == identifier:
            return record
    for record in SEED_MISCONCEPTIONS:
        if record["id"] == identifier:
            return record
    return {
        "id": identifier,
        "title": identifier.replace("_", " "),
        "description": "A problem-specific misconception hypothesis.",
        "generator_hint": "Use the supplied values as a targeted counterexample.",
        "profile": "alternating_extremes",
    }


def generate_tests(
    problem: Problem,
    misconceptions: list[dict[str, Any]] | None = None,
    seed: int = 42,
    count: int = 10,
    targeted: bool = True,
    stress: bool = True,
    include_random: bool = True,
) -> list[Test]:
    """Generate reproducible override, targeted-profile, random, and stress cases.

    ``count`` is the number of small random cases, in addition to the targeted
    profiles and at most one bounded maximum-size case.
    """
    if count < 0:
        raise ValueError("count cannot be negative")
    rng = random.Random(seed)
    if misconceptions is None:
        store = MisconceptionStore()
        try:
            misconceptions = store.search(f"{problem.title} {problem.statement}", top_k=8)
        finally:
            store.close()
    else:
        misconceptions = list(misconceptions)

    tests: list[Test] = []
    seen: set[tuple[str, str]] = set()

    def append_case(record: dict[str, Any], profile: str, kind: str, override: Mapping[str, Any] | None = None) -> None:
        values = _make_values(problem, profile, rng, override)
        if values is None or validate_values(problem, values):
            return
        encoded_values = json.dumps(values, sort_keys=True, separators=(",", ":"))
        key = (str(record.get("id", "")), encoded_values)
        if key in seen:
            return
        try:
            rendered = render_input(problem, values)
        except (KeyError, ValueError):
            return
        if not rendered.strip():
            return
        seen.add(key)
        why = str(record.get("generator_hint") or record.get("description") or "Seeded constraint-valid case.")
        title = str(record.get("title") or record.get("id") or "misconception")
        tests.append(
            Test(
                id=len(tests) + 1,
                misconception_id=str(record.get("id") or "general_stress"),
                input=rendered,
                values=values,
                kind=kind,
                why=f"Targets {title}: {why}",
            )
        )

    if targeted:
        for identifier, override in problem.misconception_overrides.items():
            record = _record_for(identifier, misconceptions)
            append_case(record, str(record.get("profile", "alternating_extremes")), "override", override)
        for record in misconceptions:
            profile = str(record.get("profile", "random"))
            if profile == "stress_max":
                profile = "stress_targeted"
            append_case(record, profile, "targeted")

    fallback = misconceptions[0] if misconceptions else {
        "id": "general_stress",
        "title": "constraint stress case",
        "generator_hint": "Seeded values probe the declared numeric limits.",
        "profile": "stress_max",
    }
    if include_random:
        for _ in range(count):
            append_case(fallback, "random", "stress")
    if stress:
        append_case(fallback, "stress_max", "stress")
    return tests
