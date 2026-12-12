from __future__ import annotations

import json

from advtest.core.cli import main
from advtest.core.report import build_report, load_report, save_report
from advtest.core.runner import RunComparison, RunResult
from advtest.core.types import Test as _TestCase
from advtest.core.constraints import parse_problem


def test_report_includes_explanations_and_effectiveness_summary(tmp_path):
    problem = parse_problem({
        "title": "Sum",
        "statement": "Sum integers.",
        "constraints": {"x": {"min": 1, "max": 2}},
    })
    test = _TestCase(1, "overflow_int_sum", "1", {"x": 1}, "targeted", "Targets accumulator overflow.")
    comparison = RunComparison(
        test_id=1,
        misconception_id="overflow_int_sum",
        input="1",
        why=test.why,
        candidate_name="wrong.cpp",
        verdict="MISMATCH",
        intended=RunResult("OK", "10\n"),
        candidate=RunResult("OK", "-1\n"),
    )
    report = build_report(problem, [test], [comparison], seed=17, minimized_test_ids={1})
    assert report["tests"][0]["why"] == test.why
    assert report["tests"][0]["verdict"] == "MISMATCH"
    assert report["summary"]["failures"] == 1
    assert report["summary"]["minimized"] == 1
    assert report["summary"]["effectiveness_score"] == 1.0
    path = save_report(report, tmp_path)
    assert load_report(path.stem, tmp_path) == report


def test_cli_demo_runs_three_offline_recipes_and_writes_reports(tmp_path, capsys):
    result = main([
        "demo",
        "--seed", "42",
        "--count", "1",
        "--report-dir", str(tmp_path),
        "--json",
    ])
    assert result == 0
    payload = json.loads(capsys.readouterr().out)
    assert len(payload["recipes"]) == 3
    assert all(recipe["summary"]["failures"] >= 1 for recipe in payload["recipes"])
    assert len(list(tmp_path.glob("*.json"))) == 3


def test_cli_analyze_emits_machine_readable_json(tmp_path, capsys):
    problem_path = tmp_path / "problem.json"
    problem_path.write_text(json.dumps({
        "title": "Binary Search",
        "statement": "Find a lower bound in a sorted array using binary search.",
        "constraints": {"n": {"min": 1, "max": 10}},
    }), encoding="utf-8")
    result = main(["analyze", str(problem_path), "--json"])
    assert result == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["topic"] == "binary_search"
