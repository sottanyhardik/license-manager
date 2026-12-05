---
name: boe-reconciliation
description: Audit Bill of Entry records, quantities, invoice attribution, hidden BOE effects, allotment conversion, duplicate utilisation, and reconciliation consistency.
metadata:
  origin: project
  superpowers_integration: true
---
# boe-reconciliation

## Purpose

Audit Bill of Entry records, quantities, invoice attribution, hidden BOE effects, allotment conversion, duplicate utilisation, and reconciliation consistency.

## When to invoke

Use this skill when the task matches the description, when reviewing the related area, or when another skill or agent asks for this specialist check. Keep the skill set minimal for the task and defer to `CLAUDE.md`, `.claude/rules/`, and direct user instructions.

## Mandatory inspection steps

1. Read BOE, allotment, reconciliation, and trade services plus owner decisions before conclusions.
2. Check invoice quantity first/fallback rules, BOE CIF debit, hidden BOE consumption, and BOE-to-allotment conversion.
3. Verify rows are not double-counted across BOE, invoice, trade, and allotment ledgers.
4. Escalate conflicts to owner decision register.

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

BOE reconciliation report with root cause, affected records/paths, risks, and tests.

## Related skills

- `dfia-business-rules`
- `cif-balance-auditor`

## Verification requirements

Report exact commands, exit status, test counts where available, warnings, skipped checks, unverified areas, and any remaining blockers. Docs-only audits require diff validation instead of application test gates.
