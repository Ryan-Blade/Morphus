from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from advtest.core.constraints import parse_problem
from advtest.core.generator import generate_tests
from advtest.core.ontology import SEED_MISCONCEPTIONS
from advtest.core.runner import (
    differential_validate,
    outputs_match,
    prepare_solution,
    run_solution,
)


def test_python_solution_runs_from_inline_code(tmp_path):
    result = run_solution(
        {"language": "python", "code": "import sys\nprint(sys.stdin.read().strip())\n"},
        "hello\n",
        base_dir=tmp_path,
        timeout_ms=2000,
    )
    assert result.status == "OK"
    assert result.stdout == "hello\n"
    assert result.duration_ms >= 0


def test_timeout_is_reported_as_tle_not_a_wrong_answer(tmp_path):
    result = run_solution(
        {"language": "python", "code": "while True: pass\n"},
        "",
        base_dir=tmp_path,
        timeout_ms=100,
    )
    assert result.status == "TLE"


def test_nonzero_exit_is_reported_as_runtime_error(tmp_path):
    result = run_solution(
        {"language": "python", "code": "import sys; print('partial'); sys.exit(7)"},
        "",
        base_dir=tmp_path,
        timeout_ms=2000,
    )
    assert result.status == "RE"
    assert result.returncode == 7


def test_output_comparison_ignores_whitespace_but_not_tokens():
    assert outputs_match("1  2\n3", "1\n2 3")
    assert not outputs_match("1 2", "1 3")


@pytest.mark.skipif(shutil.which("g++") is None, reason="g++ is not installed")
def test_cpp_compiles_once_and_runs_multiple_inputs(tmp_path):
    code = "#include <iostream>\nint main(){int x;std::cin>>x;std::cout<<x*2<<'\\n';}\n"
    with prepare_solution(
        {"language": "cpp", "code": code},
        base_dir=tmp_path,
        build_root=tmp_path / "build",
    ) as program:
        assert program.compile_count == 1
        assert program.run("3\n", timeout_ms=2000).stdout == "6\n"
        assert program.run("9\n", timeout_ms=2000).stdout == "18\n"
        assert program.compile_count == 1


def test_differential_validation_finds_python_greedy_counterexample():
    root = Path(__file__).resolve().parents[1]
    problem = parse_problem(root / "examples" / "greedy-coin-change" / "problem.json")
    misconception = next(item for item in SEED_MISCONCEPTIONS if item["id"] == "greedy_not_optimal")
    tests = generate_tests(problem, [misconception], seed=9, count=0, stress=False)
    results = differential_validate(problem, tests)
    assert results
    assert any(item.verdict == "MISMATCH" for item in results)
    mismatch = next(item for item in results if item.verdict == "MISMATCH")
    assert mismatch.intended.status == "OK"
    assert mismatch.candidate.status == "OK"
    assert mismatch.misconception_id == "greedy_not_optimal"


@pytest.mark.skipif(shutil.which("g++") is None, reason="g++ is not installed")
@pytest.mark.parametrize(
    "recipe,problem_file,misconception_id",
    [
        ("overflow-sum", "problem.json", "overflow_int_sum"),
        ("binary-search-boundary", "problem.json", "offbyone_binary"),
        ("greedy-coin-change", "problem-cpp.json", "greedy_not_optimal"),
    ],
)
def test_cpp_examples_have_a_real_counterexample(recipe, problem_file, misconception_id):
    root = Path(__file__).resolve().parents[1]
    problem = parse_problem(root / "examples" / recipe / problem_file)
    misconception = next(item for item in SEED_MISCONCEPTIONS if item["id"] == misconception_id)
    tests = generate_tests(problem, [misconception], seed=11, count=0, stress=False)
    results = differential_validate(problem, tests)
    mismatch = next((item for item in results if item.verdict == "MISMATCH"), None)
    assert mismatch is not None, f"no mismatch for {recipe}: {results!r}"
    assert mismatch.intended.stdout.split() != mismatch.candidate.stdout.split()
