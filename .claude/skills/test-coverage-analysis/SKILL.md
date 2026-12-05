---
name: test-coverage-analysis
description: Assess test coverage and risk for changed backend/frontend/domain areas without chasing arbitrary coverage percentages.
metadata:
  origin: project
  superpowers_integration: true
---
# test-coverage-analysis

## Purpose

Assess test coverage and risk for changed backend/frontend/domain areas without chasing arbitrary coverage percentages.

## When to invoke

Use this skill when the task matches the description, when reviewing the related area, or when another skill or agent asks for this specialist check. Keep the skill set minimal for the task and defer to `CLAUDE.md`, `.claude/rules/`, and direct user instructions.

## Mandatory inspection steps

1. Map changed behavior to existing tests, fixtures, and gaps.
2. Prioritize regression tests for business rules, API contracts, permissions, migrations, and reports.
3. Use coverage data as signal, not as the only target.
4. Recommend minimal tests that prove behavior and prevent regressions.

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

Coverage analysis with covered paths, gaps, recommended tests, and risk.

## Related skills

- `regression-testing`
- `test-fixture-analysis`

## Verification requirements

Report exact commands, exit status, test counts where available, warnings, skipped checks, unverified areas, and any remaining blockers. Docs-only audits require diff validation instead of application test gates.
