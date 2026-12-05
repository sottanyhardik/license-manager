---
name: django-query-optimization
description: Optimize Django query counts and SQL behavior with measured before/after evidence.
metadata:
  origin: project
  superpowers_integration: true
---
# django-query-optimization

## Purpose

Optimize Django query counts and SQL behavior with measured before/after evidence.

## When to invoke

Use this skill when the task matches the description, when reviewing the related area, or when another skill or agent asks for this specialist check. Keep the skill set minimal for the task and defer to `CLAUDE.md`, `.claude/rules/`, and direct user instructions.

## Mandatory inspection steps

1. Reproduce with query-count tests, profiler, or captured SQL.
2. Prefer select_related, prefetch_related, bulk service maps, and aggregate reuse over per-row calls.
3. Do not change financial/report values while reducing queries.
4. Use ceiling-style performance tests when lower counts are valid.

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

Performance report with before/after query counts, changed code, and regression tests.

## Related skills

- `performance-review`
- `postgres-performance-review`

## Verification requirements

Report exact commands, exit status, test counts where available, warnings, skipped checks, unverified areas, and any remaining blockers. Docs-only audits require diff validation instead of application test gates.
