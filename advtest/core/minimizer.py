"""Delta-debugging helpers for shrinking constraint-valid failing cases."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
from typing import Any, TypeVar

from .constraints import render_input, validate_values
from .runner import RunComparison, outputs_match, prepare_solution
from .types import Constraint, Problem, Test


T = TypeVar("T")


def ddmin(items: Sequence[T], predicate: Callable[[list[T]], bool]) -> list[T]:
    """Return a 1-minimal-ish subsequence whose predicate remains true."""
    current = list(items)
    if not current or not predicate(current):
        return current
    if predicate([]):
        return []
    partitions = 2
    while len(current) >= 2:
        chunk_size = math.ceil(len(current) / partitions)
        reduced = False
        for start in range(0, len(current), chunk_size):
            candidate = current[:start] + current[start + chunk_size :]
            if predicate(candidate):
                current = candidate
                partitions = max(2, partitions - 1)
                reduced = True
                break
        if reduced:
            continue
        if partitions >= len(current):
            break
        partitions = min(len(current), partitions * 2)
    return current


def _candidate_numbers(value: int | float, constraint: Constraint) -> list[int | float]:
    candidates: list[int | float] = [0, 1, -1, constraint.minimum, constraint.maximum]
    if isinstance(value, int):
        candidates.extend((value // 2, -(abs(value) // 2), 2, -2))
    else:
        candidates.extend((value / 2.0, -abs(value) / 2.0, 0.5, -0.5))
    result: list[int | float] = []
    seen: set[tuple[type, str]] = set()
    for candidate in candidates:
        candidate = min(constraint.maximum, max(constraint.minimum, candidate))
        if constraint.kind == "int":
            candidate = int(candidate)
        marker = (type(candidate), repr(candidate))
        if marker not in seen and candidate != value:
            seen.add(marker)
            result.append(candidate)
    result.sort(key=lambda item: (abs(float(item)), float(item)))
    return result


def minimize_test(
    problem: Problem,
    test: Test,
    predicate: Callable[[Test], bool],
) -> Test:
    """Shrink repeated values and numeric fields while retaining ``predicate``.

    The callback receives a fully rendered, constraint-valid candidate. It should
    return true only when the original failure condition is still present.
    """
    if not predicate(test):
        return test
    current_values: dict[str, Any] = dict(test.values)
    count_names = {
        constraint.count
        for constraint in problem.constraints.values()
        if isinstance(constraint.count, str)
    }

    def candidate(values: dict[str, Any]) -> Test | None:
        if validate_values(problem, values):
            return None
        try:
            rendered = render_input(problem, values)
        except ValueError:
            return None
        return replace(test, values=dict(values), input=rendered)

    def preserves(values: dict[str, Any]) -> bool:
        item = candidate(values)
        return bool(item is not None and predicate(item))

    # First remove aligned chunks from every repeated field sharing the same
    # scalar length. Parallel arrays must shrink together to remain valid.
    grouped_fields: dict[str, list[str]] = {}
    for name, constraint in problem.constraints.items():
        if constraint.repeated and isinstance(constraint.count, str):
            grouped_fields.setdefault(constraint.count, []).append(name)
    for length_name, fields in grouped_fields.items():
        arrays = [current_values.get(name) for name in fields]
        if not arrays or any(not isinstance(value, list) for value in arrays):
            continue
        lengths = {len(value) for value in arrays}
        if len(lengths) != 1 or next(iter(lengths)) < 2:
            continue
        original_indices = list(range(next(iter(lengths))))

        def aligned_predicate(indices: list[int], names: list[str] = fields, count_name: str = length_name) -> bool:
            trial = dict(current_values)
            trial[count_name] = len(indices)
            for field in names:
                original_values = current_values[field]
                trial[field] = [original_values[index] for index in indices]
            return preserves(trial)

        reduced_indices = ddmin(original_indices, aligned_predicate)
        if len(reduced_indices) < len(original_indices):
            for field in fields:
                current_values[field] = [current_values[field][index] for index in reduced_indices]
            current_values[length_name] = len(reduced_indices)

    # Then simplify scalar values and individual repeated items.
    for name, constraint in problem.constraints.items():
        if name in count_names:
            continue
        value = current_values.get(name)
        if constraint.repeated:
            if not isinstance(value, list):
                continue
            for index in range(len(value)):
                for simpler in _candidate_numbers(value[index], constraint):
                    trial_values = dict(current_values)
                    trial_list = list(value)
                    trial_list[index] = simpler
                    trial_values[name] = trial_list
                    if preserves(trial_values):
                        current_values = trial_values
                        value = current_values[name]
                        break
        else:
            for simpler in _candidate_numbers(value, constraint):
                trial_values = dict(current_values)
                trial_values[name] = simpler
                if preserves(trial_values):
                    current_values = trial_values
                    value = simpler
                    break

    result = candidate(current_values)
    return result if result is not None else test


def minimize_mismatches(
    problem: Problem,
    tests: Sequence[Test],
    comparisons: Sequence[RunComparison],
    max_input_bytes: int = 100_000,
    max_values: int = 5_000,
) -> dict[int, Test]:
    """Minimize one representative, reasonably-sized mismatch per candidate.

    C++ programs are compiled once for each candidate and reused through the
    shrink. Oversized stress cases remain in the report unminimized; callers can
    explicitly submit them to ``minimize_test`` when desired.
    """
    tests_by_id = {test.id: test for test in tests}
    candidates_by_name: dict[str, list[Any]] = {}
    for index, reference in enumerate(problem.candidates, start=1):
        name = Path(reference).name if isinstance(reference, str) else str(reference.get("name") or f"candidate-{index}")
        candidates_by_name.setdefault(name, []).append(reference)
    grouped: dict[str, tuple[Any, list[RunComparison]]] = {}
    for comparison in comparisons:
        if comparison.verdict != "MISMATCH":
            continue
        references = candidates_by_name.get(comparison.candidate_name, [])
        if references:
            grouped.setdefault(comparison.candidate_name, (references[0], []))[1].append(comparison)

    minimized: dict[int, Test] = {}
    if problem.intended is None:
        return minimized
    for candidate_ref, group in grouped.values():
        with ExitStack() as stack:
            intended_program = stack.enter_context(prepare_solution(problem.intended, problem.base_dir))
            candidate_program = stack.enter_context(prepare_solution(candidate_ref, problem.base_dir))
            for comparison in group:
                original = tests_by_id.get(comparison.test_id)
                if original is None or original.id in minimized:
                    continue
                if len(original.input.encode("utf-8")) > max_input_bytes:
                    continue
                if sum(len(value) for value in original.values.values() if isinstance(value, list)) > max_values:
                    continue

                def still_fails(candidate_test: Test) -> bool:
                    reference_result = intended_program.run(candidate_test.input, problem.time_limit_ms)
                    candidate_result = candidate_program.run(candidate_test.input, problem.time_limit_ms)
                    if reference_result.status != "OK":
                        return False
                    if candidate_result.status != "OK":
                        return True
                    return not outputs_match(reference_result.stdout, candidate_result.stdout)

                reduced = minimize_test(problem, original, still_fails)
                if reduced.values != original.values:
                    minimized[original.id] = reduced
                    # Limit automatic work to one representative mismatch per
                    # candidate; other cases remain available for explicit runs.
                    break
    return minimized
