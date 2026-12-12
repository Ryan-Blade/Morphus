"""State-machine orchestration for validation and learned-problem drafts."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from .analyzer import analyze
from .constraints import detect_language, parse_problem, read_solution_code
from .generator import generate_tests
from .memory import SolutionMemory
from .minimizer import minimize_mismatches
from .model import RuleBasedModel, select_model
from .report import build_report
from .runner import differential_validate, prepare_solution
from .store import MisconceptionStore
from .types import Analysis, Problem, Test


@dataclass
class PipelineResult:
    problem: Problem
    analysis: Analysis
    tests: list[Test]
    comparisons: list[Any]
    report: dict[str, Any]
    states: list[str]
    learned_solution_id: str | None = None


class StateMachine:
    """Run the deterministic pipeline and optionally remember tested references."""

    def __init__(
        self,
        store: MisconceptionStore | None = None,
        memory: SolutionMemory | None = None,
        model: Any | None = None,
    ):
        self.store = store or MisconceptionStore()
        self.memory = memory or SolutionMemory()
        self.model = model or select_model()
        self._owns_store = store is None
        self._owns_memory = memory is None

    def close(self) -> None:
        if self._owns_store:
            self.store.close()
        if self._owns_memory:
            self.memory.close()

    def run_validation(
        self,
        problem_input: Problem | str | Path | Mapping[str, Any],
        seed: int = 42,
        count: int = 10,
        stress: bool = True,
        minimize: bool = True,
        remember_solution: bool = True,
    ) -> PipelineResult:
        states = ["IDLE"]
        states.append("INGEST")
        problem = problem_input if isinstance(problem_input, Problem) else parse_problem(problem_input)

        states.append("ANALYZE")
        analysis = analyze(problem, self.store)

        states.append("MODEL")
        try:
            model_analysis = self.model.analyze(problem, analysis)
        except Exception as exc:  # local model failures must not break offline validation
            model_analysis = RuleBasedModel().analyze(problem, analysis)
            model_analysis["model_error"] = str(exc)

        states.append("GENERATE")
        tests = generate_tests(
            problem,
            analysis.misconceptions,
            seed=seed,
            count=count,
            targeted=True,
            stress=stress,
        )

        states.append("VALIDATE")
        comparisons = differential_validate(problem, tests)

        states.append("MINIMIZE")
        minimized = minimize_mismatches(problem, tests, comparisons) if minimize else {}

        states.append("REPORT")
        report = build_report(
            problem,
            tests,
            comparisons,
            seed=seed,
            analysis=analysis,
            minimized_test_ids=set(minimized),
            minimized_cases=minimized,
        )
        report["model"] = model_analysis
        report["pipeline_states"] = list(states)

        states.append("LEARN")
        learned_id = None
        if remember_solution and tests and problem.intended is not None:
            if comparisons:
                reference_passed = all(item.intended.status == "OK" for item in comparisons)
            else:
                with prepare_solution(problem.intended, problem.base_dir) as reference_program:
                    reference_passed = all(
                        reference_program.run(test.input, problem.time_limit_ms).status == "OK"
                        for test in tests
                    )
            if reference_passed:
                source = read_solution_code(problem.intended, problem.base_dir)
                language = detect_language(problem.intended)
                saved = self.memory.remember_solution(
                    title=problem.title,
                    topic=analysis.topic,
                    statement=problem.statement,
                    language=language,
                    code=source,
                    validation_count=len(tests),
                )
                learned_id = saved["id"]
                report["learned_reference"] = {
                    "id": learned_id,
                    "validation_status": "passed_generated_tests",
                    "validation_count": len(tests),
                    "warning": "Passing generated tests is evidence, not a proof of correctness or optimality.",
                    "stored_locally": True,
                }
            else:
                report["learned_reference"] = {
                    "validation_status": "not_stored",
                    "reason": "Reference solution did not run successfully on every generated case.",
                }
        states.append("COMPLETE")
        report["pipeline_states"].append("LEARN")
        report["pipeline_states"].append("COMPLETE")
        return PipelineResult(problem, analysis, tests, comparisons, report, states, learned_id)

    def generate_problem(self, topic: str, seed: int = 42) -> dict[str, Any]:
        states = ["IDLE", "LEARN", "GENERATE_PROBLEM", "EXPLAIN"]
        learned = self.memory.list_solutions(topic=topic, limit=10)
        if not learned:
            learned = self.memory.list_solutions(limit=10)
        try:
            result = self.model.generate_problem(topic, learned_solutions=learned, seed=seed)
        except Exception as exc:
            result = RuleBasedModel().generate_problem(topic, learned_solutions=learned, seed=seed)
            result["model_error"] = str(exc)
        if result.get("provider") == "rules" and learned and not result.get("based_on"):
            result["based_on"] = [
                {key: item.get(key) for key in ("id", "title", "topic", "language", "validation_count", "validation_status")}
                for item in learned
            ]
        result["states"] = states + ["COMPLETE"]
        return result

    def explain(
        self,
        problem_input: Problem | str | Path | Mapping[str, Any],
        report: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        problem = problem_input if isinstance(problem_input, Problem) else parse_problem(problem_input)
        analysis = analyze(problem, self.store)
        try:
            return self.model.explain_solution(problem, analysis, report)
        except Exception as exc:
            result = RuleBasedModel().explain_solution(problem, analysis, report)
            result["model_error"] = str(exc)
            return result
