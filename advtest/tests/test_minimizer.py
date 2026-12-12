from pathlib import Path

from advtest.core.constraints import parse_problem
from advtest.core.minimizer import ddmin, minimize_test
from advtest.core.types import Test as _TestCase


def test_ddmin_reduces_to_a_small_failure_preserving_subset():
    result = ddmin([1, 2, 3, 4, 5, 6], lambda values: sum(values) >= 3)
    assert result
    assert sum(result) >= 3
    assert len(result) < 6
    assert all(sum(result[:index] + result[index + 1 :]) < 3 for index in range(len(result)))


def test_minimize_test_shrinks_repeated_values_and_keeps_mismatch():
    example = Path(__file__).resolve().parents[1] / "examples" / "overflow-sum" / "problem.json"
    problem = parse_problem(example)
    test = _TestCase(
        id=1,
        misconception_id="overflow_int_sum",
        input="5\n1000000000 1000000000 1000000000 1000000000 1000000000",
        values={"n": 5, "a": [1000000000] * 5},
        kind="targeted",
        why="large sum",
    )
    minimized = minimize_test(
        problem,
        test,
        lambda candidate: sum(candidate.values["a"]) > 2**31 - 1,
    )
    assert len(minimized.values["a"]) < 5
    assert sum(minimized.values["a"]) > 2**31 - 1
    assert minimized.values["n"] == len(minimized.values["a"])
    assert minimized.input.startswith(f"{minimized.values['n']}\n")


def test_minimizer_shrinks_parallel_arrays_in_lockstep():
    problem = parse_problem({
        "title": "Paired Arrays",
        "statement": "Read two arrays with the same length.",
        "constraints": {
            "n": {"min": 1, "max": 10},
            "a": {"min": 1, "max": 10, "count": "n"},
            "b": {"min": 10, "max": 100, "count": "n"},
        },
        "input_format": ["{n}", "{a:space}", "{b:space}"],
    })
    test = _TestCase(
        1, "paired_boundary", "6\n1 2 3 4 5 6\n10 20 30 40 50 60",
        {"n": 6, "a": [1, 2, 3, 4, 5, 6], "b": [10, 20, 30, 40, 50, 60]},
        "targeted", "paired-array counterexample",
    )
    minimized = minimize_test(
        problem,
        test,
        lambda candidate: sum(candidate.values["a"]) >= 10 and sum(candidate.values["b"]) >= 100,
    )
    assert len(minimized.values["a"]) < 6
    assert len(minimized.values["a"]) == len(minimized.values["b"]) == minimized.values["n"]
