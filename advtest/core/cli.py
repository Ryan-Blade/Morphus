"""Command-line interface for the offline ADV-TEST pipeline."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

from .analyzer import analyze
from .constraints import parse_problem
from .generator import generate_tests
from .minimizer import minimize_mismatches, minimize_test
from .report import build_report, load_report, render_report_text, save_report
from .runner import differential_validate, outputs_match, prepare_solution
from .store import MisconceptionStore
from .types import Test


_DEMO_RECIPES = (
    ("overflow-sum", "problem.json"),
    ("binary-search-boundary", "problem.json"),
    ("greedy-coin-change", "problem.json"),
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="advtest",
        description="Offline, misconception-driven adversarial test design.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    demo = commands.add_parser("demo", help="run the three deterministic end-to-end recipes")
    demo.add_argument("--seed", type=int, default=42)
    demo.add_argument("--count", type=int, default=3, help="random cases in addition to targeted/stress cases")
    demo.add_argument("--report-dir", type=Path, default=None)
    demo.add_argument("--no-minimize", action="store_true", help="skip failure shrinking")
    demo.add_argument("--json", action="store_true", help="print machine-readable JSON")

    analyze_cmd = commands.add_parser("analyze", help="classify a problem and list assumptions/misconceptions")
    analyze_cmd.add_argument("problem", type=Path)
    analyze_cmd.add_argument("--json", action="store_true")

    generate_cmd = commands.add_parser("generate", help="generate seeded constraint-compliant tests")
    generate_cmd.add_argument("problem", type=Path)
    generate_cmd.add_argument("--seed", type=int, default=42)
    generate_cmd.add_argument("--count", type=int, default=10)
    generate_cmd.add_argument("--mc", action="append", default=[], help="restrict targeting to this misconception id")
    generate_cmd.add_argument("--no-stress", action="store_true")
    generate_cmd.add_argument("--output", type=Path)

    validate_cmd = commands.add_parser("validate", help="run reference-vs-candidate differential validation")
    validate_cmd.add_argument("problem", type=Path)
    validate_cmd.add_argument("--seed", type=int, default=42)
    validate_cmd.add_argument("--count", type=int, default=10)
    validate_cmd.add_argument("--report-dir", type=Path, default=None)
    validate_cmd.add_argument("--no-minimize", action="store_true")
    validate_cmd.add_argument("--json", action="store_true")

    minimize_cmd = commands.add_parser("minimize", help="shrink a failing structured input")
    minimize_cmd.add_argument("problem", type=Path)
    minimize_cmd.add_argument("--values", required=True, help="JSON object of variables, or @path to JSON")
    minimize_cmd.add_argument("--misconception-id", default="manual")
    minimize_cmd.add_argument("--candidate", type=str, default=None)
    minimize_cmd.add_argument("--intended", type=str, default=None)
    minimize_cmd.add_argument("--time-limit-ms", type=int, default=None)

    report_cmd = commands.add_parser("report", help="display a saved report by its ID")
    report_cmd.add_argument("report_id")
    report_cmd.add_argument("--report-dir", type=Path, default=None)
    report_cmd.add_argument("--json", action="store_true")

    serve_cmd = commands.add_parser("serve", help="start the offline web UI and local API")
    serve_cmd.add_argument("--port", type=int, default=8000)
    serve_cmd.add_argument("--report-dir", type=Path, default=None)
    return parser


def _json_text(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False, default=str)


def _select_misconceptions(problem, identifiers: list[str]) -> list[dict[str, Any]]:
    if not identifiers:
        return analyze(problem).misconceptions
    with MisconceptionStore() as store:
        selected = [store.get(identifier) for identifier in identifiers]
    missing = [identifier for identifier, record in zip(identifiers, selected) if record is None]
    if missing:
        raise ValueError("unknown misconception id(s): " + ", ".join(missing))
    return [record for record in selected if record is not None]


def _minimize_mismatches(problem, tests, comparisons) -> dict[int, Test]:
    return minimize_mismatches(problem, tests, comparisons)


def _validate_problem(
    problem_path: Path,
    seed: int,
    count: int,
    report_dir: Path | None,
    minimize_failures: bool,
) -> tuple[dict[str, Any], Path]:
    problem = parse_problem(problem_path)
    analysis = analyze(problem)
    tests = generate_tests(problem, analysis.misconceptions, seed=seed, count=count)
    comparisons = differential_validate(problem, tests)
    minimized = _minimize_mismatches(problem, tests, comparisons) if minimize_failures else {}
    report = build_report(
        problem,
        tests,
        comparisons,
        seed=seed,
        analysis=analysis,
        minimized_test_ids=set(minimized),
        minimized_cases=minimized,
    )
    path = save_report(report, report_dir)
    report["report_path"] = str(path)
    return report, path


def _run_demo(args: argparse.Namespace) -> int:
    from .paths import examples_dir

    recipe_reports: list[dict[str, Any]] = []
    all_ok = True
    for recipe, problem_file in _DEMO_RECIPES:
        path = examples_dir() / recipe / problem_file
        report, report_path = _validate_problem(
            path,
            args.seed,
            args.count,
            args.report_dir,
            minimize_failures=not args.no_minimize,
        )
        report["recipe"] = recipe
        recipe_reports.append(report)
        if report["summary"]["failures"] < 1:
            all_ok = False
        if not args.json:
            print(f"\n=== {recipe} ===")
            print(render_report_text(report), end="")
            print(f"Report: {report_path}")
    if args.json:
        print(_json_text({"recipes": recipe_reports}))
    return 0 if all_ok else 1


def _read_values(raw: str) -> dict[str, Any]:
    if raw.startswith("@"):
        raw = Path(raw[1:]).read_text(encoding="utf-8")
    else:
        candidate = Path(raw)
        if candidate.is_file():
            raw = candidate.read_text(encoding="utf-8")
    values = json.loads(raw)
    if not isinstance(values, dict):
        raise ValueError("--values must decode to a JSON object")
    return values


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "demo":
            return _run_demo(args)
        if args.command == "serve":
            from advtest.api.main import serve

            return serve(args.port, args.report_dir)
        if args.command == "analyze":
            problem = parse_problem(args.problem)
            result = analyze(problem)
            print(_json_text(result.to_dict()) if args.json else "\n".join(
                [f"Topic: {result.topic}", "Assumptions:", *[f"- {item}" for item in result.assumptions],
                 "Likely misconceptions:", *[f"- {item['id']}: {item['title']}" for item in result.misconceptions]]
            ))
            return 0
        if args.command == "generate":
            problem = parse_problem(args.problem)
            selected = _select_misconceptions(problem, args.mc)
            result = generate_tests(
                problem,
                selected,
                seed=args.seed,
                count=args.count,
                stress=not args.no_stress,
            )
            output = _json_text([item.to_dict() for item in result])
            if args.output:
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(output + "\n", encoding="utf-8")
                print(args.output)
            else:
                print(output)
            return 0
        if args.command == "validate":
            report, path = _validate_problem(
                args.problem,
                args.seed,
                args.count,
                args.report_dir,
                minimize_failures=not args.no_minimize,
            )
            print(_json_text(report) if args.json else render_report_text(report) + f"Report: {path}\n")
            return 1 if report["summary"]["errors"] else 0
        if args.command == "minimize":
            problem = parse_problem(args.problem)
            values = _read_values(args.values)
            candidate_ref = args.candidate or (problem.candidates[0] if problem.candidates else None)
            intended_ref = args.intended or problem.intended
            if not candidate_ref or not intended_ref:
                raise ValueError("problem must provide an intended solution and candidate, or pass them explicitly")
            original = Test(1, args.misconception_id, "", values, "targeted", "Manual failing input")
            with ExitStack() as stack:
                reference_program = stack.enter_context(prepare_solution(intended_ref, problem.base_dir))
                candidate_program = stack.enter_context(prepare_solution(candidate_ref, problem.base_dir))

                def still_fails(test: Test) -> bool:
                    limit = args.time_limit_ms or problem.time_limit_ms
                    expected = reference_program.run(test.input, limit)
                    actual = candidate_program.run(test.input, limit)
                    return expected.status == "OK" and (
                        actual.status != "OK" or not outputs_match(expected.stdout, actual.stdout)
                    )

                # Construct a valid rendering for the submitted values before shrinking.
                from .constraints import render_input
                original.input = render_input(problem, values)
                if not still_fails(original):
                    raise ValueError("the supplied input does not reproduce a reference/candidate mismatch")
                reduced = minimize_test(problem, original, still_fails)
            print(_json_text(reduced.to_dict()))
            return 0
        if args.command == "report":
            report = load_report(args.report_id, args.report_dir)
            print(_json_text(report) if args.json else render_report_text(report))
            return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"advtest: {exc}", file=sys.stderr)
        return 2
    parser.error("unknown command")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
