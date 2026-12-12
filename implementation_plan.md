# ADV-TEST — Three-Phase Implementation Plan

## Phase 1 — Core engine — implemented

- Package/contracts, stable SHA-256 embeddings, seeded misconception ontology, SQLite retrieval.
- Problem/constraint parsing, deterministic analysis, targeted/override/stress generation.
- Three reproducible examples and fast tests for schema, retrieval, determinism, and compliance.
- **Evidence:** Core suite passed; see the dated command record in `memory.md`.

## Phase 2 — End-to-end CLI — implemented

- Compile-once/run-many runner for C++ and Python with explicit timeout/error statuses.
- Output diffing, failure minimization, per-test and aggregate reports.
- `advtest demo`, analyze, generate, validate, minimize, and report commands.
- **Evidence:** Runner and recipe tests compiled and ran C++/Python examples; CLI demo passed before the final runtime optimization. The final full suite was not rerun after the user requested stopping tests.

## Phase 3 — Offline workbench — implemented

- State machine and optional local LLM adapter with deterministic rule/mock fallback.
- Loopback-only stdlib API, persisted report IDs/links, local browser editor/results panel.
- **Evidence:** Focused API/state-machine tests passed; the API tests exercised loopback requests, report retrieval, and local UI assets. `node --check advtest/web/app.js` passed.

## Constraints

Keep dependencies optional or absent, tests under ten minutes each (normally seconds), preserve the public default branch, and make all changes on `advtest`. Push only when explicitly requested.

## Remaining limitations

- Runner timeouts/output caps are not an OS-level sandbox or memory limit.
- Auto-minimization shrinks one representative mismatch per candidate and skips oversized inputs; explicit `advtest minimize` handles manually supplied structured values.
- The rule fallback drafts from bundled templates; optional Ollama text is a suggestion, not verified problem/solution code.
- Monaco is not bundled: the offline MVP uses native paste-friendly textareas and requires no CDN.
