---
name: postgres-performance-review
description: Review PostgreSQL schema, indexes, query plans, constraints, and large-table performance.
metadata:
  origin: project
  superpowers_integration: true
---
# postgres-performance-review

## Purpose

Review PostgreSQL schema, indexes, query plans, constraints, and large-table performance.

## When to invoke

Use this skill when the task matches the description, when reviewing the related area, or when another skill or agent asks for this specialist check. Keep the skill set minimal for the task and defer to `CLAUDE.md`, `.claude/rules/`, and direct user instructions.

## Mandatory inspection steps

1. Use local/test DB only and never production data.
2. Measure with query plans or query counts before changes.
3. Assess indexes, constraints, locking, migration safety, and rollback.
4. Avoid caching financial balances without invalidation proof.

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

Postgres review with measurements, schema impact, migration plan, and tests.

## Related skills

- `django-query-optimization`
- `django-migration-safety`

## Verification requirements

Report exact commands, exit status, test counts where available, warnings, skipped checks, unverified areas, and any remaining blockers. Docs-only audits require diff validation instead of application test gates.
