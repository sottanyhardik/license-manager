---
name: regression-testing
description: Choose and run the right regression tests after a change (targeted → area → full), separating pre-existing failures. Use before reporting a change as done.
metadata:
  origin: project
  superpowers_integration: true
---
1. Changed files: `git diff --name-only` (+ untracked). Callers: `grep '^<path>' .claude/index/dependents.tsv`.
2. Run targeted tests for changed code and its direct callers first.
3. Then the area gate: `sh scripts/dev/quality-gate.sh backend|frontend|mds|mds-client` (mirrors CI).
4. A failure that looks unrelated → confirm on the base commit in a temporary worktree before calling it pre-existing; report it separately, never hide it.
5. Don't re-run checks that already passed unless code changed since.
6. Gates that could not run (no Postgres/toolchain) → report NOT RUN + reason (exit 3 ≠ pass).

**Output:** `Tests: <targeted> Pass/Fail · <gate> Pass/Fail/NOT RUN` + pre-existing failures listed separately.


## Purpose

Select and run the right regression tests after a change, moving from focused tests to area gates while separating pre-existing failures from introduced failures.

## When to invoke

Use before reporting a change as complete, after bug fixes, after refactors, after API/UI/report changes, and when a failing gate needs triage.

## Mandatory inspection steps

1. Inspect changed files with `git diff --name-only` and include untracked files.
2. Use `.claude/index/dependents.tsv` and relevant tests to identify direct callers.
3. Check `PHASE_0_BASELINE.md` and `OWNER_DECISIONS_REQUIRED.md` for pre-existing failures and owner-decision blockers.
4. Identify whether protected business logic, API contracts, permissions, schema, or reports are affected.

## Execution workflow

1. Run the smallest focused test that exercises the change.
2. Run direct caller or contract tests for the affected surface.
3. Run the relevant quality gate once per integrated change set.
4. Confirm unrelated failures against recorded baseline or an isolated base check before calling them pre-existing.
5. Update engineering documentation with exact command, exit status, counts, failures, warnings, and skipped checks.

## Safety rules

- Never weaken, delete, or rewrite tests merely to manufacture green results.
- Never claim unrun tests passed.
- Do not change protected business behavior to satisfy a stale test without owner approval.
- Preserve user changes and avoid broad reruns when unchanged passing evidence is still valid.

## Expected output

Regression report with focused tests, area gates, exit status, totals, failures, skipped checks, warnings, pre-existing failures, and remaining blockers.

## Related skills

- `quality-gate-verification`
- `test-fixture-analysis`
- `verification-loop`

## Verification requirements

Report exact commands and observed output. If a gate cannot run, report `NOT RUN` with the concrete reason.
