# Repository Instructions

## Purpose and source of truth

Morphus builds ADV-TEST, an offline-first framework for designing adversarial tests for competitive-programming solutions. `prd.md`, `design.md`, `architecture.md`, and `implementation_plan.md` are the product contract; working code and tests define what is implemented today. `memory.md` records verified progress and the next action.

## Engineering boundaries

- Keep the core Python standard-library-only. The browser UI must remain usable without a CDN or internet connection.
- Use deterministic seeded generation and SHA-256-based feature hashing. Never use Python's salted `hash()` for persisted or cross-process behavior.
- Do not execute arbitrary user code without an explicit user action. Runner timeouts are not a security sandbox; document this limitation.
- Keep network listeners on loopback by default. Never send source code or problem data to an external service.
- Preserve simple CLI/API contracts; add or change tests when they change.

## Verification

- Run `python -m pytest -q` from the repository root after changes.
- Tests must be deterministic and each test should complete well under ten minutes; the full suite should normally finish in under one minute.
- Exercise the real demo and compile/run the included C++ examples when g++ is available. Report skipped checks honestly.

## Handoff

Update `memory.md` with what changed, actual verification commands/results, known limitations, and the next exact action. Do not claim a planned feature is implemented until its path has run.
