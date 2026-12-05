---
name: quality-gate-verification
description: Run and report License Manager quality gates with exact commands, counts, exit status, and pre-existing failure separation.
metadata:
  origin: project
  superpowers_integration: true
---
# quality-gate-verification

## Purpose

Run and report License Manager quality gates with exact commands, counts, exit status, and pre-existing failure separation.

## When to invoke

Use this skill when the task matches the description, when reviewing the related area, or when another skill or agent asks for this specialist check. Keep the skill set minimal for the task and defer to `CLAUDE.md`, `.claude/rules/`, and direct user instructions.

## Mandatory inspection steps

1. Use `scripts/dev/quality-gate.sh [frontend|backend|mds|mds-client|all]`.
2. Run focused tests before area gates and full gate only once per integrated change set.
3. Read output and report actual pass/fail/skipped/warnings.
4. Do not claim a gate passed without fresh evidence.

## Execution workflow

1. Confirm branch, HEAD, and dirty files before edits when implementation is in scope.
2. Use index-first discovery and read only relevant source ranges.
3. Classify risks as low, medium, high, or owner-approval required.
4. For defects, reproduce first and use test-first repair unless the work is docs-only.
5. Keep changes minimal and preserve existing contracts unless explicitly approved.

## Safety rules

- Preserve uncommitted user work.
- Do not push, merge, deploy, read secrets, add dependencies, or touch production data.
- Do not change protected financial, DFIA, permission, schema, or API behavior without approval and regression evidence.
- Record owner-decision conflicts instead of choosing a policy independently.

## Expected output

Quality-gate report with exact command, exit, totals, failures, warnings, and blockers.

## Related skills

- `verification-loop`
- `regression-testing`

## Verification requirements

Report exact commands, exit status, test counts where available, warnings, skipped checks, unverified areas, and any remaining blockers. Docs-only audits require diff validation instead of application test gates.
