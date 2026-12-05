---
name: license-manager-architecture
description: Analyze License Manager Django/React architecture, service boundaries, API contracts, model dependencies, cross-app imports, and schema relationships before structural work.
metadata:
  origin: project
  superpowers_integration: true
---
# license-manager-architecture

## Purpose

Analyze License Manager Django/React architecture, service boundaries, API contracts, model dependencies, cross-app imports, and schema relationships before structural work.

## When to invoke

Use this skill when the task matches the description, when reviewing the related area, or when another skill or agent asks for this specialist check. Keep the skill set minimal for the task and defer to `CLAUDE.md`, `.claude/rules/`, and direct user instructions.

## Mandatory inspection steps

1. Use `.claude/index/` first: symbols, imports, dependents, and relevant `CODE_MAP.md` sections.
2. Read `CLAUDE.md`, `.claude/rules/backend.md`, `.claude/rules/frontend.md`, and `docs/02-architecture.md` when architecture scope is broad.
3. Inspect affected Django apps, DRF serializers/views, frontend routes/API clients, and CI impact.
4. Escalate API, schema, permission, and protected business-rule changes before implementation.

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

Architecture verdict with affected files, dependencies, blast radius, risks, tests required, and approval needs.

## Related skills

- `architecture-review`
- `repository-impact-analysis`

## Verification requirements

Report exact commands, exit status, test counts where available, warnings, skipped checks, unverified areas, and any remaining blockers. Docs-only audits require diff validation instead of application test gates.
