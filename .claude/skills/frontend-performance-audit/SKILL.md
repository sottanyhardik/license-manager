---
name: frontend-performance-audit
description: Measure and improve frontend performance, bundle size, renders, route loading, and large data-table behavior.
metadata:
  origin: project
  superpowers_integration: true
---
# frontend-performance-audit

## Purpose

Measure and improve frontend performance, bundle size, renders, route loading, and large data-table behavior.

## When to invoke

Use this skill when the task matches the description, when reviewing the related area, or when another skill or agent asks for this specialist check. Keep the skill set minimal for the task and defer to `CLAUDE.md`, `.claude/rules/`, and direct user instructions.

## Mandatory inspection steps

1. Measure build chunks, render behavior, network calls, and route/data loading before changes.
2. Use lazy loading, TanStack Query/Table patterns, pagination, and memoization only where measured.
3. Avoid loading large datasets unnecessarily into the browser.
4. Rerun build/tests after changes.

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

Frontend performance report with before/after evidence and tests.

## Related skills

- `react-frontend-engineering`

## Verification requirements

Report exact commands, exit status, test counts where available, warnings, skipped checks, unverified areas, and any remaining blockers. Docs-only audits require diff validation instead of application test gates.
