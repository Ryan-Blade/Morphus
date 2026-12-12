# ADV-TEST — User Flow and Interface Design

**Status:** Proposed UX; implementation is recorded in `memory.md`.

## Main journey: validate code

1. Start the local app and open its loopback URL.
2. Paste a statement/problem JSON and intended/candidate code into editable text areas. Select C++ or Python where needed.
3. Analyze to see inferred topic, assumptions, and misconception candidates.
4. Generate deterministic tests (seed/count controls); inspect each test's input and `why` explanation.
5. Validate only after explicit user action; show compile/run status and output comparison.
6. Minimize a mismatch, then save/open a local report URL or download JSON.

## Problem-generation journey

Choose a topic or prior validated solution, request a generated problem, review its statement/constraints/solution, then run the ordinary validation journey. Generated material is a draft and must not be published without human review.

## Workbench layout

- Header: product, offline/LLM status, and service status.
- Main editor region: problem/constraints and code editors with paste-friendly controls.
- Results side panel: analysis, generated tests, run verdicts, mismatch minimization, and report link.
- Use a plain local editor implementation first; do not make a remote CDN necessary. Syntax highlighting can be layered in later without blocking paste/edit workflows.

## Interaction states

- **Idle:** editor available; no result presented as current.
- **Working:** show stage, seed, and progress; controls prevent duplicate submissions.
- **Success:** display analysis/tests/report with explicit counts and statuses.
- **Empty:** explain which statement, constraint, or solution is missing.
- **Error:** preserve user input; show parser/compiler/timeout detail without claiming a mismatch.
- **Offline model:** show deterministic fallback status and keep core actions available.

## Accessibility

Keyboard-operable controls, visible focus, labels for every editor, status text in addition to color, adequate contrast, and copy/download alternatives to drag-and-drop.
