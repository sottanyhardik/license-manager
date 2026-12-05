---
name: license-reporting-auditor
description: Audit License Manager reports and exports, including Item Report, Item Pivot, Inventory Balance, License Overview, Excel parity, formatting, and response contracts.
metadata:
  origin: project
  superpowers_integration: true
---
# license-reporting-auditor

## Purpose

Audit License Manager reports and exports, including Item Report, Item Pivot, Inventory Balance, License Overview, Excel parity, formatting, and response contracts.

## When to invoke

Use this skill when the task matches the description, when reviewing the related area, or when another skill or agent asks for this specialist check. Keep the skill set minimal for the task and defer to `CLAUDE.md`, `.claude/rules/`, and direct user instructions.

## Mandatory inspection steps

1. Inspect API response shape, frontend consumption, Excel generation, formatting, CIF totals, balance totals, and filters.
2. Compare on-screen and export values using existing report assertion helpers where available.
3. Respect owner-approved report column/order decisions and record conflicts instead of changing them.
4. Run focused report/API contract tests before claiming parity.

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

Report audit with contract evidence, mismatches, formatting issues, tests, and owner decisions.

## Related skills

- `canonical-item-mapping`
- `regression-testing`

## Verification requirements

Report exact commands, exit status, test counts where available, warnings, skipped checks, unverified areas, and any remaining blockers. Docs-only audits require diff validation instead of application test gates.
