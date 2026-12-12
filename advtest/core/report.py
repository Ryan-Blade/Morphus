"""JSON/text effectiveness reports and local report-file persistence."""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .paths import build_dir
from .runner import RunComparison
from .types import Analysis, Problem, Test


_REPORT_ID = re.compile(r"^[A-Za-z0-9_-]{1,100}$")


def build_report(
    problem: Problem,
    tests: Iterable[Test],
    comparisons: Iterable[RunComparison],
    seed: int = 42,
    analysis: Analysis | dict[str, Any] | None = None,
    minimized_test_ids: set[int] | None = None,
    minimized_cases: dict[int, Test] | None = None,
) -> dict[str, Any]:
    """Build a report with a per-test rationale and aggregate detection metrics."""
    tests = list(tests)
    comparisons = list(comparisons)
    minimized_test_ids = minimized_test_ids or set()
    minimized_cases = minimized_cases or {}
    by_test: dict[int, list[RunComparison]] = {}
    for comparison in comparisons:
        by_test.setdefault(comparison.test_id, []).append(comparison)

    rendered_tests: list[dict[str, Any]] = []
    for test in tests:
        rows = by_test.get(test.id, [])
        verdicts = [row.verdict for row in rows]
        if "MISMATCH" in verdicts:
            verdict = "MISMATCH"
        elif "ERROR" in verdicts:
            verdict = "ERROR"
        elif rows:
            verdict = "MATCH"
        else:
            verdict = "NOT_RUN"
        test_payload = test.to_dict()
        # The rendered input is the portable artifact. Keeping a second giant
        # structured copy in reports can multiply stress-case report size.
        test_payload.pop("values", None)
        comparison_payloads = []
        for row in rows:
            comparison = row.to_dict()
            comparison.pop("input", None)  # stored once on the parent test
            comparison_payloads.append(comparison)
        case = minimized_cases.get(test.id)
        rendered_tests.append({
            **test_payload,
            "verdict": verdict,
            "minimized": test.id in minimized_test_ids or case is not None,
            "minimized_input": case.input if case is not None else None,
            "minimized_values": case.values if case is not None else None,
            "comparisons": comparison_payloads,
        })

    compared = sum(len(rows) for rows in by_test.values())
    failures = sum(row.verdict == "MISMATCH" for row in comparisons)
    errors = sum(row.verdict == "ERROR" for row in comparisons)
    matches = sum(row.verdict == "MATCH" for row in comparisons)
    targeted_ids = {test.misconception_id for test in tests if test.misconception_id}
    detected_ids = {
        row.misconception_id for row in comparisons if row.verdict == "MISMATCH" and row.misconception_id
    }
    summary = {
        "total": len(tests),
        "compared": compared,
        "failures": failures,
        "matches": matches,
        "errors": errors,
        "minimized": sum(
            test_id in minimized_test_ids or test_id in minimized_cases
            for test_id in {test.id for test in tests}
        ),
        "misconceptions_targeted": len(targeted_ids),
        "misconceptions_detected": len(detected_ids),
        "effectiveness_score": round(failures / compared, 3) if compared else 0.0,
        "coverage_score": round(len(detected_ids) / len(targeted_ids), 3) if targeted_ids else 0.0,
    }
    analysis_payload = analysis.to_dict() if isinstance(analysis, Analysis) else analysis
    return {
        "title": problem.title,
        "seed": seed,
        "analysis": analysis_payload,
        "misconceptions_covered": sorted(detected_ids),
        "tests": rendered_tests,
        "summary": summary,
    }


def save_report(report: dict[str, Any], report_dir: str | Path | None = None) -> Path:
    """Persist a report as a local JSON file and return its path."""
    report_dir = Path(report_dir) if report_dir is not None else build_dir() / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    report_id = str(report.setdefault("report_id", uuid.uuid4().hex))
    if not _REPORT_ID.fullmatch(report_id):
        raise ValueError("report_id contains unsupported characters")
    report.setdefault("created_at", datetime.now(timezone.utc).isoformat())
    path = report_dir / f"{report_id}.json"
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def load_report(report_id: str, report_dir: str | Path | None = None) -> dict[str, Any]:
    """Load a report by ID without permitting path traversal."""
    if not _REPORT_ID.fullmatch(report_id):
        raise ValueError("invalid report id")
    report_dir = Path(report_dir) if report_dir is not None else build_dir() / "reports"
    return json.loads((report_dir / f"{report_id}.json").read_text(encoding="utf-8"))


def render_report_text(report: dict[str, Any]) -> str:
    summary = report.get("summary", {})
    lines = [
        f"ADV-TEST report: {report.get('title', 'Untitled')}",
        f"Seed: {report.get('seed', 'unknown')}",
        (
            "Tests: {total} | mismatches: {failures} | matches: {matches} | "
            "errors: {errors} | minimized: {minimized} | effectiveness: {effectiveness_score}"
        ).format(**{
            "total": summary.get("total", 0),
            "failures": summary.get("failures", 0),
            "matches": summary.get("matches", 0),
            "errors": summary.get("errors", 0),
            "minimized": summary.get("minimized", 0),
            "effectiveness_score": summary.get("effectiveness_score", 0.0),
        }),
        "",
    ]
    for test in report.get("tests", []):
        lines.append(
            f"[{test.get('verdict', 'NOT_RUN')}] test {test.get('id')} "
            f"({test.get('misconception_id', 'unknown')}): {test.get('why', '')}"
        )
        for comparison in test.get("comparisons", []):
            intended = comparison.get("intended", {})
            candidate = comparison.get("candidate", {})
            lines.append(
                f"  {comparison.get('candidate_name')}: intended={intended.get('status')} "
                f"candidate={candidate.get('status')}"
            )
    return "\n".join(lines).rstrip() + "\n"
