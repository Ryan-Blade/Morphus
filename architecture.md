# ADV-TEST — Architecture

**Status:** Architecture target; current implementation is distinguished in `memory.md`.

## Components and data flow

```text
Browser editor ──loopback HTTP──> stdlib API ──> state-machine pipeline
                                         │             ├─ analyzer + SQLite misconception store
                                         │             ├─ seeded constraint-aware generator
                                         │             ├─ differential runner (C++ / Python)
                                         │             ├─ delta-debug minimizer
                                         │             └─ report store/renderer
                                         └─ optional local model adapter; deterministic fallback
```

The engine modules live in `advtest/core/`; `advtest/examples/` contains reproducible recipes; `advtest/tests/` is the fast verification suite. Runtime database, build products, and reports are local and git-ignored.

## Contracts

- `Problem` contains constraints and source references; `Constraint` describes inclusive bounds, scalar/repeated shape, type, and precision.
- `Test` carries stable ID, structured values, rendered input, kind, misconception ID, and explanation.
- SQLite stores misconception text plus deterministic embedding bytes. Search combines cosine similarity and lexical overlap, with stable tie-breaking.
- Generator output always passes `validate_values`; `render_input` is the single source of serialization behavior used by generation and minimization.
- Runner compiles each C++ solution once per validation job, executes test inputs with a timeout, and compares whitespace-normalized tokens. It is not a security boundary.
- API binds to `127.0.0.1`, limits request sizes, and returns a report ID/URL; no remote inference is used by default.

## Failure handling

Invalid schemas fail before generation. Invalid generated values are discarded and recorded as generation errors. Compile errors, non-zero exits, timeouts, and output mismatches are distinct outcomes. Model errors fall back to rules; they do not stop deterministic validation. Reports distinguish tested facts from model suggestions.

## State-machine target

`IDLE → INGEST → ANALYZE → MODEL → GENERATE → VALIDATE → MINIMIZE → REPORT → LEARN → GENERATE_PROBLEM → EXPLAIN`.

The first eight states form validation. Learning and problem generation are opt-in follow-up flows; stored solutions are not assumed correct until checked against tests.

## Security and operations

Offline by default; local listeners only. Do not send code externally. Runner subprocesses are user-code execution and timeouts are not a sandbox; run only trusted code or use an OS/container sandbox. Cap request size, output size, generated input size, and runtime. Optional local LLM adapters must use loopback endpoints and have deterministic fallback.
