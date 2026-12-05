---
name: dfia-business-rules
description: Audit DFIA licence, SION, import/export, BOE, allotment, transfer, expiry, and utilisation rules without changing formulas.
metadata:
  origin: project
  superpowers_integration: true
---
# dfia-business-rules

## Purpose

Audit DFIA licence, SION, import/export, BOE, allotment, transfer, expiry, and utilisation rules without changing formulas.

## When to invoke

Use this skill when the task matches the description, when reviewing the related area, or when another skill or agent asks for this specialist check. Keep the skill set minimal for the task and defer to `CLAUDE.md`, `.claude/rules/`, and direct user instructions.

## Mandatory inspection steps

1. Read `.claude/rules/business-rules.md`, `docs/engineering/OWNER_DECISIONS_REQUIRED.md`, and relevant decisions before judging behavior.
2. Trace data flow from model to service to API/report/export, including CIF entitlement, utilisation, and balance impacts.
3. Identify whether behavior is approved, conflicting, undocumented, or a regression.
4. Do not choose a policy when owner decisions conflict.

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

Domain audit with owner decisions, affected workflows, evidence, approval needs, and regression cases.

## Related skills

- `cif-balance-auditor`
- `boe-reconciliation`
- `allotment-planning`

## Verification requirements

Report exact commands, exit status, test counts where available, warnings, skipped checks, unverified areas, and any remaining blockers. Docs-only audits require diff validation instead of application test gates.
