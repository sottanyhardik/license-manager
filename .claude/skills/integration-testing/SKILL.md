---
name: integration-testing
description: Plan and run cross-layer tests for workflows spanning frontend, API, services, database, tasks, and exports.
metadata:
  origin: project
  superpowers_integration: true
---
# integration-testing

## Purpose

Plan and run cross-layer tests for workflows spanning frontend, API, services, database, tasks, and exports.

## When to invoke

Use this skill when the task matches the description, when reviewing the related area, or when another skill or agent asks for this specialist check. Keep the skill set minimal for the task and defer to `CLAUDE.md`, `.claude/rules/`, and direct user instructions.

## Mandatory inspection steps

1. Trace full data flow and choose the smallest end-to-end coverage that proves the contract.
2. Use isolated test data and never production systems.
3. Include API contract, database integrity, report/export parity, and UI workflow tests where affected.
4. Separate pre-existing failures from introduced failures.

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

Integration test report with workflow, commands, counts, failures, and coverage gaps.

## Related skills

- `regression-testing`
- `quality-gate-verification`

## Verification requirements

Report exact commands, exit status, test counts where available, warnings, skipped checks, unverified areas, and any remaining blockers. Docs-only audits require diff validation instead of application test gates.
