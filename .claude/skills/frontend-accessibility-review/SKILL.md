---
name: frontend-accessibility-review
description: Review frontend accessibility, keyboard navigation, focus, labels, dialogs, tables, errors, and responsive behavior.
metadata:
  origin: project
  superpowers_integration: true
---
# frontend-accessibility-review

## Purpose

Review frontend accessibility, keyboard navigation, focus, labels, dialogs, tables, errors, and responsive behavior.

## When to invoke

Use this skill when the task matches the description, when reviewing the related area, or when another skill or agent asks for this specialist check. Keep the skill set minimal for the task and defer to `CLAUDE.md`, `.claude/rules/`, and direct user instructions.

## Mandatory inspection steps

1. Inspect changed components/routes and existing a11y patterns.
2. Check keyboard path, focus management, semantic labels, contrast, dialog behavior, and error messages.
3. Run relevant tests or Playwright/a11y checks when available.
4. Record unverified manual areas honestly.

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

Accessibility review with issues, severity, fixes/tests, and remaining manual checks.

## Related skills

- `react-frontend-engineering`

## Verification requirements

Report exact commands, exit status, test counts where available, warnings, skipped checks, unverified areas, and any remaining blockers. Docs-only audits require diff validation instead of application test gates.
