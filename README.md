# ADV-TEST (Morphus)

Misconception-driven adversarial test design and offline solution validation for competitive-programming problems.

ADV-TEST turns problem constraints and known incorrect assumptions into seeded test cases, then compares intended and candidate solutions. Each case records the misconception it targets and why. The three-phase MVP is implemented on branch `advtest`.

## Current capabilities

- Stable SHA-256 feature hashing and SQLite-backed misconception retrieval.
- Curated misconception ontology across math, binary search, DP, greedy, graph, sorting, strings, and implementation.
- Problem/constraint parsing, deterministic analysis, seeded targeted/override/random/stress generation.
- Compile-once C++ and Python differential runner, timeout/output statuses, whitespace-normalized comparison, and delta-debug minimization.
- CLI, deterministic rule-model fallback, optional loopback-only Ollama suggestions, local API/report links, and a paste-friendly browser editor.
- Example recipes for integer overflow, binary-search indexing, and greedy-vs-DP coin change in C++ and Python.

See `implementation_plan.md` and `memory.md` for verified checks and known limits.

## Run the tests

```powershell
python -m pytest -q
python -m advtest demo --seed 42 --count 3
```

The engine uses only the Python standard library. `pytest` is used for development tests. C++ example execution requires `g++` or `clang++`; Python examples use the current interpreter.

## Local workbench and API

```powershell
python -m advtest serve --port 8000
```

Open `http://127.0.0.1:8000/`. The web UI provides editable problem JSON and solution text areas, analysis, test generation, validation, problem drafts, and local report links. API endpoints are `/api/health`, `/api/analyze`, `/api/generate`, `/api/validate`, `/api/problems/generate`, `/api/explain`, and `/api/report/{id}`. The server refuses non-loopback bind addresses and uses no CDN assets.

Optional local Ollama suggestions are disabled unless explicitly enabled:

```powershell
$env:ADVTEST_OLLAMA_MODEL = "qwen2.5-coder:3b"
python -m advtest serve
```

The adapter only accepts a loopback Ollama URL (`ADVTEST_OLLAMA_URL`, default `http://127.0.0.1:11434`). Rule-based analysis/generation remains available when the model is absent or fails.

## Problem format

See `advtest/examples/*/problem*.json` for working examples. A repeated variable uses `"count": "n"`; input templates use placeholders such as `"{n}"` and `"{a:space}"`. Optional `misconception_overrides` provide known counterexamples for algorithm-specific traps.

## Offline and safety notes

The core and examples need no network access. The local API binds only to loopback. Running a solution executes user code: timeouts and output caps are resource controls, not a security sandbox, so use only trusted code or an OS-level isolated environment. The local solution memory stores reference source only when the user leaves “Remember passing reference locally” enabled; passing generated tests is not proof of correctness or optimality.
