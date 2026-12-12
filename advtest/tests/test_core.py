from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

from advtest.core.analyzer import analyze
from advtest.core.constraints import (
    detect_language,
    parse_problem,
    read_solution_code,
    render_input,
    validate_values,
)
from advtest.core.embeddings import cosine, embed
from advtest.core.generator import generate_tests
from advtest.core.ontology import SEED_MISCONCEPTIONS
from advtest.core.store import MisconceptionStore


def small_problem(**extra):
    data = {
        "title": "Array Sum",
        "statement": "Given n integers, print their sum.",
        "constraints": {
            "n": {"min": 1, "max": 20},
            "a": {"min": -1000000000, "max": 1000000000, "count": "n"},
        },
        "input_format": ["{n}", "{a:space}"],
    }
    data.update(extra)
    return parse_problem(data)


def test_embeddings_are_repeatable_across_processes():
    expected = embed("large integer sum overflow", dim=96)
    script = (
        "import json; from advtest.core.embeddings import embed; "
        "print(json.dumps(embed('large integer sum overflow', dim=96)))"
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = os.getcwd()
    first = subprocess.check_output([sys.executable, "-c", script], text=True, env=env)
    second = subprocess.check_output([sys.executable, "-c", script], text=True, env=env)
    assert json.loads(first) == expected == json.loads(second)


def test_cosine_similarity_has_expected_bounds_and_identity():
    vector = embed("overflow in integer sum")
    assert cosine(vector, vector) == pytest.approx(1.0)
    assert -1.0 <= cosine(vector, embed("unrelated graph traversal")) <= 1.0
    assert cosine([], []) == 0.0


def test_ontology_has_required_misconceptions_and_topic_coverage():
    ids = {item["id"] for item in SEED_MISCONCEPTIONS}
    assert len(SEED_MISCONCEPTIONS) >= 24
    assert {
        "overflow_int_sum",
        "overflow_mul",
        "offbyone_binary",
        "greedy_not_optimal",
        "duplicate_not_handled",
        "mod_negative",
        "float_precision",
        "dijkstra_negative",
    } <= ids
    assert {item["topic"] for item in SEED_MISCONCEPTIONS} >= {
        "math", "binary_search", "dp", "greedy", "graph", "sorting", "strings", "implementation"
    }


def test_store_seeds_searches_relevantly_and_filters_topic(tmp_path):
    store = MisconceptionStore(tmp_path / "misconceptions.sqlite3")
    hits = store.search("sum many large integers 32 bit overflow", top_k=5)
    assert hits
    assert hits[0]["id"] == "overflow_int_sum"
    assert all("score" in item for item in hits)
    assert store.get("overflow_int_sum")["profile"]
    assert all(item["topic"] == "graph" for item in store.search("shortest path", topic="graph", top_k=10))


def test_store_upsert_is_idempotent_and_can_add_record(tmp_path):
    store = MisconceptionStore(tmp_path / "store.sqlite3")
    record = {
        "id": "test_custom_misconception",
        "topic": "math",
        "pattern": "test custom keyword",
        "title": "Custom test misconception",
        "description": "A test-only record.",
        "assumption": "The input is valid.",
        "generator_hint": "Use a small edge case.",
        "profile": "min_size",
    }
    store.upsert_many([record])
    store.upsert_many([record])
    assert store.get(record["id"])["title"] == record["title"]
    assert store.get(record["id"])["embedding"]


def test_parse_problem_path_and_read_relative_solution(tmp_path):
    solution = tmp_path / "main.py"
    solution.write_text("print('ok')\n", encoding="utf-8")
    definition = {
        "title": "Tiny",
        "statement": "Print a value.",
        "constraints": {"n": {"min": 1, "max": 2}},
        "intended": "main.py",
    }
    path = tmp_path / "problem.json"
    path.write_text(json.dumps(definition), encoding="utf-8")
    problem = parse_problem(path)
    assert problem.title == "Tiny"
    assert problem.base_dir == tmp_path
    assert problem.input_format is None
    assert read_solution_code(problem.intended, problem.base_dir) == "print('ok')\n"
    assert detect_language(problem.intended) == "python"


def test_parse_problem_inline_solution_and_default_rendering():
    problem = parse_problem({
        "title": "Pair",
        "statement": "Read two integers.",
        "constraints": {
            "x": {"min": 1, "max": 2},
            "ys": {"min": 3, "max": 4, "count": 2},
        },
        "intended": {"language": "cpp", "code": "int main(){}"},
    })
    assert detect_language(problem.intended) == "cpp"
    assert render_input(problem, {"x": 1, "ys": [3, 4]}) == "1\n3 4"
    assert read_solution_code(problem.intended, problem.base_dir) == "int main(){}"


def test_template_rendering_handles_named_separators_and_literals():
    problem = parse_problem({
        "title": "Separators",
        "statement": "Format values.",
        "constraints": {
            "n": {"min": 1, "max": 3},
            "a": {"min": 0, "max": 9, "count": "n"},
        },
        "input_format": ["n={n}", "{a:,}", "{a:newline}"],
    })
    assert render_input(problem, {"n": 2, "a": [4, 7]}) == "n=2\n4,7\n4\n7"


def test_validate_values_checks_ranges_types_and_repeated_lengths():
    problem = small_problem()
    assert validate_values(problem, {"n": 2, "a": [-1, 1]}) == []
    assert validate_values(problem, {"n": 2, "a": [1000000001, 1]})
    assert validate_values(problem, {"n": 2, "a": [1]})
    assert validate_values(problem, {"n": 2.5, "a": [1, 2]})


def test_analyzer_classifies_topic_and_includes_constraint_assumptions(tmp_path):
    problem = parse_problem({
        "title": "Binary Search Position",
        "statement": "Find the first array element not less than x using binary search.",
        "constraints": {"n": {"min": 1, "max": 100000}},
    })
    result = analyze(problem, MisconceptionStore(tmp_path / "analysis.sqlite3"))
    assert result.topic == "binary_search"
    assert result.assumptions
    assert result.misconceptions
    assert any("n" in assumption for assumption in result.assumptions)


def test_generator_is_seeded_and_all_generated_cases_are_valid(tmp_path):
    problem = small_problem()
    misconceptions = MisconceptionStore(tmp_path / "gen.sqlite3").search(
        "integer sum overflow", top_k=8
    )
    first = generate_tests(problem, misconceptions, seed=71, count=8)
    second = generate_tests(problem, misconceptions, seed=71, count=8)
    assert [test.to_dict() for test in first] == [test.to_dict() for test in second]
    assert first
    assert all(not validate_values(problem, test.values) for test in first)
    assert all(test.input.strip() and test.why and test.misconception_id for test in first)


def test_generator_includes_misconception_profiles_and_problem_overrides():
    problem = parse_problem({
        "title": "Coin Change",
        "statement": "Find the minimum coin count.",
        "topic": "greedy",
        "constraints": {
            "n": {"min": 1, "max": 5},
            "coins": {"min": 1, "max": 20, "count": "n"},
            "amount": {"min": 1, "max": 100},
        },
        "misconception_overrides": {
            "greedy_not_optimal": {"coins": [1, 3, 4], "amount": 6}
        },
    })
    tests = generate_tests(problem, [{
        "id": "greedy_not_optimal",
        "title": "Greedy is not always optimal",
        "profile": "alternating_extremes",
        "generator_hint": "Use a counterexample.",
    }], seed=2, count=3, stress=False, include_random=False)
    override = next(test for test in tests if test.kind == "override")
    assert override.values == {"n": 3, "coins": [1, 3, 4], "amount": 6}
    assert override.misconception_id == "greedy_not_optimal"
    assert all(not validate_values(problem, test.values) for test in tests)


def test_generator_stress_case_respects_large_size_cap():
    problem = parse_problem({
        "title": "Stress",
        "statement": "Process many values.",
        "constraints": {
            "n": {"min": 1, "max": 10000000},
            "a": {"min": -9, "max": 9, "count": "n"},
        },
    })
    cases = generate_tests(problem, [], seed=5, count=2, targeted=False, stress=True, include_random=False)
    assert cases
    assert all(len(test.values["a"]) <= 200000 for test in cases)
    assert all(not validate_values(problem, test.values) for test in cases)


def test_empty_malformed_problem_is_rejected():
    with pytest.raises((TypeError, ValueError)):
        parse_problem({"title": "Missing constraints"})


def test_problem_rejects_mistyped_count_dependency_and_unknown_override_field():
    base = {
        "title": "Bad schema",
        "statement": "Read a sequence.",
        "constraints": {
            "n": {"min": 1, "max": 5, "kind": "float"},
            "a": {"min": 0, "max": 9, "count": "n"},
        },
    }
    with pytest.raises(ValueError, match="integer scalar"):
        parse_problem(base)

    base["constraints"]["n"]["kind"] = "int"
    base["misconception_overrides"] = {"test": {"misspelled": [1, 2]}}
    with pytest.raises(ValueError, match="unknown variable"):
        parse_problem(base)


def test_all_example_problem_files_load_and_generate_cases():
    from pathlib import Path

    examples = Path(__file__).resolve().parents[1] / "examples"
    paths = sorted(examples.rglob("problem*.json"))
    assert len(paths) >= 4
    for path in paths:
        problem = parse_problem(path)
        assert problem.title
        generated = generate_tests(problem, [], seed=17, count=3, stress=False)
        assert generated, path
        for misconception_id in problem.misconception_overrides:
            assert any(case.misconception_id == misconception_id for case in generated), path
