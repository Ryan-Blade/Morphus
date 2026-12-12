# Project Memory

## Current state

- **2026-12-12 — repository baseline:** Morphus had one initial commit and a 24-byte placeholder README. Work is on branch `advtest`, based on `main`; no implementation files existed at baseline.
- **Baseline command:** `python -m pytest -q` exited 1 with `no tests ran in 0.05s`; the empty-suite result was not a product test failure.
- **Phase 1:** Implemented deterministic SHA-256 embeddings, a 30-entry misconception catalog, SQLite retrieval, problem/constraint parsing, deterministic analysis, seeded targeted/override/random/stress generation, and three example recipes.
- **Phase 2:** Implemented C++/Python compile-once differential runner, timeout/output statuses, whitespace-token comparison, structural delta debugging, reports, CLI, and `advtest demo`.
- **Phase 3:** Implemented the validation/generation state machine, local reference-solution memory, rule fallback, opt-in loopback Ollama adapter, loopback-only stdlib API/report URLs, and offline textarea-based browser UI.
- **Verification evidence:** `python -m pytest advtest/tests/test_core.py advtest/tests/test_minimizer.py advtest/tests/test_fsm_model.py advtest/tests/test_api.py -q` → **26 passed in 10.64s**. `python -m pytest advtest/tests/test_runner.py advtest/tests/test_minimizer.py advtest/tests/test_report_cli.py -q -k "not cli_demo"` → **13 passed, 1 deselected in 17.31s**. `python -m pytest advtest/tests/test_report_cli.py -q` → **3 passed in 66.13s** before the final auto-minimization optimization. `node --check advtest/web/app.js` completed without syntax errors. g++ 16.1 and Python 3.14.5 were available; recipe runner tests compiled/executed the C++ and Python examples.
- **Verification not performed:** The full final `python -m pytest -q` was not rerun after the final edits because the user explicitly requested stopping tests/compiles. A prior full-suite attempt before performance fixes exceeded a 120-second command timeout.
- **Git:** Changes are committed/pushed only after explicit user request; branch remains `advtest` until synchronization finishes.

## Durable decisions

- Use the `advtest/` Python package, SQLite, stdlib-only core, stable SHA-256 feature hashing, and fixed seeds.
- Keep APIs, report links, and optional model calls on loopback; web UI must not require CDN assets.
- Treat subprocess timeouts as resource controls, not security isolation. Only run code the user trusts.

## Known limitations and next action

- Runner subprocesses are not sandboxed and do not enforce an OS memory limit; only run trusted code or use an external isolated environment.
- Automatic minimization is deliberately bounded to one representative manageable mismatch per candidate. Large stress failures can be minimized explicitly.
- Problem drafting uses bundled templates; optional Ollama suggestions are unverified and never replace deterministic validation.
- Monaco is not bundled; the current local editor uses native textareas so the UI needs no network/CDN.
- **Next exact action:** Review the pushed `advtest` branch and decide whether to open a pull request; no deployment or merge was performed.
