# ADV-TEST — Product Requirements

**Status:** Proposed requirements; implementation status is tracked in `memory.md`.

## Problem and users

Competitive-programming setters need more than random inputs: tests should expose realistic incorrect assumptions such as integer overflow, binary-search boundaries, greedy non-optimality, duplicate handling, and negative modulo. Primary users are problem setters, contest authors, and programmers checking candidate solutions offline.

## Goals

1. Analyze a problem and surface assumptions likely to fail.
2. Maintain a curated misconception ontology and retrieve relevant entries deterministically.
3. Generate seeded, constraint-compliant targeted and stress cases with an explanation for each.
4. Differentially run intended and candidate C++/Python solutions, minimize mismatches, and report effectiveness.
5. Provide an offline CLI, local API/report link, and editable browser workbench.
6. Keep local-model use optional; a deterministic rule fallback must support the demo.

## Non-goals

- A hosted judge, online account system, telemetry, or cloud inference.
- Proving correctness for all possible programs or replacing a human setter's review.
- Treating generated LLM prose as a correctness oracle; execution and constraints remain deterministic.

## Functional requirements

- Parse a problem statement, numeric constraints, input templates, intended solution, and candidate solutions from JSON.
- Include at least 24 seeded misconceptions across math, binary search, DP, greedy, graph, sorting, strings, and implementation.
- Generate reproducible targeted, override, random, and bounded stress inputs; label each with `misconception_id` and `why`.
- Run Python and C++ programs with timeouts, compare normalized output, and preserve exit/timeout/error status.
- Minimize failing inputs while preserving the same mismatch; report test and aggregate effectiveness.
- Provide CLI commands, a loopback-only API, saved local report links, and a paste-friendly editable web UI.
- Expose a state-machine flow for analyze → generate → validate → minimize → report → learn/generate/explain.

## Acceptance evidence

- Core tests prove cross-process deterministic embeddings, ontology retrieval, schema validation, seed repeatability, constraint compliance, and override coverage.
- End-to-end demos produce at least one concrete mismatch for overflow, binary-search boundary, and greedy-vs-DP recipes.
- C++ and Python examples compile/run where their toolchains are available.
- API integration test proves loopback HTTP request → JSON result → locally retrievable report.
- The application starts and its browser editor is locally served without requiring remote assets.

## Risks and mitigations

- Generic numeric profiles cannot model every algorithmic counterexample: provide problem-specific misconception overrides and mark model suggestions as hypotheses.
- Local subprocess timeouts do not create an OS security sandbox. Warn users not to run untrusted code; use disposable environments for hostile submissions.
- LLM output can be malformed or incorrect. Validate schema and generated constraints; retain deterministic fallback and never treat prose as proof.
- Large stress cases can consume resources. Cap generated values/output and make counts/timeouts configurable.
