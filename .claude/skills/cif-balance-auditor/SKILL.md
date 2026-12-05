---
name: cif-balance-auditor
description: Audit CIF, licence balance, purchase credit, sale debit, import-item attribution, over-utilisation, and stored/calculated reconciliation.
metadata:
  origin: project
  superpowers_integration: true
---
# cif-balance-auditor

## Purpose

Audit CIF, licence balance, purchase credit, sale debit, import-item attribution, over-utilisation, and stored/calculated reconciliation.

## When to invoke

Use this skill when the task matches the description, when reviewing the related area, or when another skill or agent asks for this specialist check. Keep the skill set minimal for the task and defer to `CLAUDE.md`, `.claude/rules/`, and direct user instructions.

## Mandatory inspection steps

1. Use existing canonical formulas only. Never invent or modify financial formulas.
2. Inspect balance services, ledger builders, BOE/allotment/trade inputs, and stored balance writers.
3. Use Decimal-safe reasoning and identify double-counting or flooring changes.
4. Protected changes require owner approval, focused tests, regression tests, and a BUSINESS-RULE CHANGE report.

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

CIF audit with formula lineage, evidence, discrepancies, test commands, and approval status.

## Related skills

- `dfia-business-rules`
- `regression-testing`

## Verification requirements

Report exact commands, exit status, test counts where available, warnings, skipped checks, unverified areas, and any remaining blockers. Docs-only audits require diff validation instead of application test gates.
