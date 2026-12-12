from __future__ import annotations

from advtest.core.fsm import StateMachine
from advtest.core.memory import SolutionMemory
from advtest.core.model import OllamaAdapter, RuleBasedModel
from advtest.core.store import MisconceptionStore


def problem_with_known_failure():
    return {
        "title": "Small Array Sum",
        "statement": "Given n integers, print their sum.",
        "topic": "math",
        "constraints": {
            "n": {"min": 1, "max": 5},
            "a": {"min": -10, "max": 10, "count": "n"},
        },
        "input_format": ["{n}", "{a:space}"],
        "misconception_overrides": {
            "overflow_int_sum": {"n": 2, "a": [2, 3]}
        },
        "intended": {
            "language": "python",
            "code": "import sys\ndata=list(map(int,sys.stdin.read().split()))\nprint(sum(data[1:]))\n",
        },
        "candidates": [{
            "language": "python",
            "name": "first-only",
            "code": "import sys\ndata=list(map(int,sys.stdin.read().split()))\nprint(data[1])\n",
        }],
    }


def test_state_machine_runs_pipeline_and_records_verified_reference(tmp_path):
    store = MisconceptionStore(tmp_path / "ontology.sqlite3")
    memory = SolutionMemory(tmp_path / "learned.sqlite3")
    machine = StateMachine(store=store, memory=memory, model=RuleBasedModel())
    result = machine.run_validation(
        problem_with_known_failure(),
        seed=3,
        count=0,
        stress=False,
        minimize=False,
        remember_solution=True,
    )
    assert result.report["summary"]["failures"] >= 1
    assert result.learned_solution_id
    assert result.states == [
        "IDLE", "INGEST", "ANALYZE", "MODEL", "GENERATE", "VALIDATE",
        "MINIMIZE", "REPORT", "LEARN", "COMPLETE",
    ]
    learned = memory.list_solutions(topic="math")
    assert learned[0]["id"] == result.learned_solution_id
    assert learned[0]["validation_status"] == "passed_generated_tests"
    assert "sum(data[1:])" in learned[0]["code"]
    store.close()
    memory.close()


def test_rule_fallback_generates_a_local_problem_and_uses_learned_context(tmp_path):
    memory = SolutionMemory(tmp_path / "learned.sqlite3")
    store = MisconceptionStore(tmp_path / "ontology.sqlite3")
    machine = StateMachine(
        store=store,
        memory=memory,
        model=RuleBasedModel(),
    )
    validated = machine.run_validation(
        problem_with_known_failure(), count=0, stress=False, minimize=False, remember_solution=True
    )
    draft = machine.generate_problem("greedy")
    assert draft["draft"] is True
    assert draft["provider"] == "rules"
    assert draft["problem"]["intended"]["language"] == "python"
    assert draft["problem"]["candidates"] == []
    assert "code" in draft["problem"]["intended"]
    assert draft["based_on"][0]["id"] == validated.learned_solution_id
    assert "dynamic programming" in draft["explanation"].lower()
    assert draft["states"] == ["IDLE", "LEARN", "GENERATE_PROBLEM", "EXPLAIN", "COMPLETE"]
    memory.close()
    store.close()


def test_ollama_adapter_rejects_non_loopback_urls():
    try:
        OllamaAdapter(base_url="https://example.com")
    except ValueError as exc:
        assert "loopback" in str(exc).lower()
    else:
        raise AssertionError("remote model URL should be rejected")


def test_default_model_is_deterministic_without_opt_in(monkeypatch):
    from advtest.core.model import select_model

    monkeypatch.delenv("ADVTEST_OLLAMA_MODEL", raising=False)
    assert isinstance(select_model(), RuleBasedModel)
