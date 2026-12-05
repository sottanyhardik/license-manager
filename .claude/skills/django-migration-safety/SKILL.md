---
name: django-migration-safety
description: Review Django schema/data migrations for historical License Manager data safety.
metadata:
  origin: project
  superpowers_integration: true
---
# django-migration-safety

## Purpose

Review Django schema/data migrations for historical License Manager data safety.

## When to invoke

Use this skill when the task matches the description, when reviewing the related area, or when another skill or agent asks for this specialist check. Keep the skill set minimal for the task and defer to `CLAUDE.md`, `.claude/rules/`, and direct user instructions.

## Mandatory inspection steps

1. Use `migration-safety` and inspect model/API/report callers.
2. Prefer additive, reversible, batched migrations.
3. Require owner approval for protected financial data migrations or destructive operations.
4. Run migration checks and relevant app tests.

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

Migration safety verdict with rollback, data impact, tests, and approval requirements.

## Related skills

- `migration-safety`
- `postgres-performance-review`

## Verification requirements

Report exact commands, exit status, test counts where available, warnings, skipped checks, unverified areas, and any remaining blockers. Docs-only audits require diff validation instead of application test gates.
