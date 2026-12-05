---
name: frontend-regression-testing
description: Select and run frontend regression tests for changed routes, components, hooks, and API flows.
metadata:
  origin: project
  superpowers_integration: true
---
# frontend-regression-testing

## Purpose

Select and run frontend regression tests for changed routes, components, hooks, and API flows.

## When to invoke

Use this skill when the task matches the description, when reviewing the related area, or when another skill or agent asks for this specialist check. Keep the skill set minimal for the task and defer to `CLAUDE.md`, `.claude/rules/`, and direct user instructions.

## Mandatory inspection steps

1. Identify changed files and route/API callers.
2. Run focused Vitest/component tests first, then lint/typecheck/build or frontend gate when relevant.
3. Use Playwright for critical user workflows and accessibility changes when available.
4. Report warnings, skipped checks, and unverified browser behavior.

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

Frontend regression result with commands, counts, exit status, warnings, and remaining checks.

## Related skills

- `regression-testing`
- `frontend-accessibility-review`

## Verification requirements

Report exact commands, exit status, test counts where available, warnings, skipped checks, unverified areas, and any remaining blockers. Docs-only audits require diff validation instead of application test gates.
