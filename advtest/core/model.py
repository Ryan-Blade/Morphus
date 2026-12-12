"""Optional loopback LLM adapter plus deterministic offline rule fallback."""

from __future__ import annotations

import json
import os
from typing import Any, Sequence
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from .constraints import detect_language, read_solution_code
from .paths import examples_dir
from .types import Analysis, Problem


class RuleBasedModel:
    """Deterministic local model substitute; never performs inference or network I/O."""

    name = "rules"

    def analyze(self, problem: Problem, analysis: Analysis) -> dict[str, Any]:
        return {
            "provider": self.name,
            "topic": analysis.topic,
            "assumption_count": len(analysis.assumptions),
            "note": "Rule-based analysis is deterministic; treat its hypotheses as review prompts.",
        }

    def generate_problem(
        self,
        topic: str,
        learned_solutions: Sequence[dict[str, Any]] = (),
        seed: int = 42,
    ) -> dict[str, Any]:
        lowered = topic.lower().replace("-", "_")
        if lowered in {"greedy", "dp", "dynamic_programming", "coin_change"}:
            language = learned_solutions[0].get("language") if learned_solutions else "python"
            recipe, filename = "greedy-coin-change", "problem-cpp.json" if language == "cpp" else "problem.json"
            explanation = (
                "The optimal solution uses dynamic programming: dp[x] is the minimum coin count for amount x, "
                "and each denomination is a transition."
            )
        elif lowered in {"binary_search", "search", "binary"}:
            recipe, filename, explanation = (
                "binary-search-boundary",
                "problem.json",
                "The reference uses lower_bound to find the first index meeting the inclusive comparison, preserving zero-based indexing.",
            )
        else:
            recipe, filename, explanation = (
                "overflow-sum",
                "problem.json",
                "The reference accumulates values in a wide integer type so valid sums do not overflow 32-bit arithmetic.",
            )

        problem_path = examples_dir() / recipe / filename
        data = json.loads(problem_path.read_text(encoding="utf-8"))
        solution_ref = data.get("intended")
        code = read_solution_code(solution_ref, problem_path.parent)
        language = detect_language(solution_ref)
        data["intended"] = {"language": language, "code": code}
        data["candidates"] = []
        data["title"] = f"{data['title']} — generated draft {seed}"
        # Keep seeded variations within the included reference solution's domain.
        if recipe == "overflow-sum":
            data["constraints"]["n"]["max"] = min(200000, 1000 + (abs(seed) % 20) * 100)
        elif recipe == "greedy-coin-change":
            data["constraints"]["amount"]["max"] = min(10000, 1000 + (abs(seed) % 10) * 500)

        based_on = [
            {
                "id": item.get("id"),
                "title": item.get("title"),
                "topic": item.get("topic"),
                "language": item.get("language"),
                "validation_count": item.get("validation_count", 0),
                "validation_status": item.get("validation_status"),
            }
            for item in learned_solutions
        ]
        if based_on:
            prior = based_on[0]
            explanation += (
                f" A stored reference ({prior.get('title')}, {prior.get('language')}) that passed "
                f"{prior.get('validation_count', 0)} generated test(s) was included as prior context; "
                "passing tests is not a correctness proof."
            )
        return {
            "draft": True,
            "provider": self.name,
            "seed": seed,
            "problem": data,
            "solution": {"language": language, "code": code},
            "explanation": explanation,
            "based_on": based_on,
            "notice": "Template-generated draft; validate and review it before use.",
        }

    def explain_solution(
        self,
        problem: Problem,
        analysis: Analysis | None = None,
        report: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        topic = analysis.topic if analysis else (problem.topic or "implementation")
        mismatch_count = (report or {}).get("summary", {}).get("failures", 0)
        return {
            "provider": self.name,
            "explanation": (
                f"The supplied reference solution is being checked for {topic}. "
                f"Generated tests produced {mismatch_count} candidate mismatch(es); "
                "that is evidence about the candidates, not a proof that the reference is optimal."
            ),
            "test_rationales": [
                {"misconception_id": test.get("misconception_id"), "why": test.get("why")}
                for test in (report or {}).get("tests", [])
            ],
        }


class OllamaAdapter:
    """Optional Ollama HTTP client restricted to a loopback host."""

    name = "ollama"

    def __init__(
        self,
        model: str = "qwen2.5-coder:3b",
        base_url: str = "http://127.0.0.1:11434",
        timeout: float = 6.0,
    ):
        parsed = urlsplit(base_url)
        if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
            raise ValueError("Ollama adapter only permits an HTTP loopback URL")
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = max(0.1, float(timeout))

    def complete(self, prompt: str) -> str:
        body = json.dumps({
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": 0},
        }).encode("utf-8")
        request = Request(
            f"{self.base_url}/api/generate",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read(2_000_000).decode("utf-8"))
        except (URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"local Ollama request failed: {exc}") from exc
        text = payload.get("response") if isinstance(payload, dict) else None
        if not isinstance(text, str):
            raise RuntimeError("local Ollama response did not contain text")
        return text.strip()

    def analyze(self, problem: Problem, analysis: Analysis) -> dict[str, Any]:
        prompt = (
            "Review this programming problem and list plausible wrong assumptions. "
            "Do not claim correctness or produce executable code.\n"
            f"Title: {problem.title}\nStatement: {problem.statement}\n"
            f"Known assumptions: {json.dumps(analysis.assumptions)}"
        )
        return {"provider": self.name, "suggestion": self.complete(prompt)}

    def generate_problem(
        self,
        topic: str,
        learned_solutions: Sequence[dict[str, Any]] = (),
        seed: int = 42,
    ) -> dict[str, Any]:
        learned_context = [
            {
                **{key: value for key, value in item.items() if key != "code"},
                "code_excerpt": str(item.get("code", ""))[:8000],
            }
            for item in learned_solutions[:3]
        ]
        prompt = (
            "Suggest one concise competitive-programming problem idea for this topic. "
            "Return problem-statement text only, not code. It is an unverified suggestion.\n"
            f"Topic: {topic}\nSeed: {seed}\n"
            f"Previously validated reference context: {json.dumps(learned_context)}"
        )
        result = RuleBasedModel().generate_problem(topic, learned_solutions, seed)
        try:
            result["model_suggestion"] = self.complete(prompt)
            result["provider"] = f"{self.name}+rules"
        except RuntimeError as exc:
            result["model_error"] = str(exc)
        return result

    def explain_solution(
        self,
        problem: Problem,
        analysis: Analysis | None = None,
        report: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        fallback = RuleBasedModel().explain_solution(problem, analysis, report)
        prompt = (
            "Explain what the following validation report does and does not establish. "
            "Do not claim the reference is formally proven correct.\n"
            f"Problem: {problem.title}\nReport summary: "
            f"{json.dumps((report or {}).get('summary', {}))}"
        )
        try:
            fallback["model_suggestion"] = self.complete(prompt)
            fallback["provider"] = f"{self.name}+rules"
        except RuntimeError as exc:
            fallback["model_error"] = str(exc)
        return fallback


def select_model() -> RuleBasedModel | OllamaAdapter:
    """Choose local inference only when the user explicitly configures a model."""
    model_name = os.environ.get("ADVTEST_OLLAMA_MODEL")
    if not model_name:
        return RuleBasedModel()
    return OllamaAdapter(
        model=model_name,
        base_url=os.environ.get("ADVTEST_OLLAMA_URL", "http://127.0.0.1:11434"),
    )
