---
name: canonical-item-mapping
description: Review canonical item-name mapping, import-item relationships, BOE/allotment propagation, HSN+description matching, and Item Pivot aggregation.
metadata:
  origin: project
  superpowers_integration: true
---
# canonical-item-mapping

## Purpose

Review canonical item-name mapping, import-item relationships, BOE/allotment propagation, HSN+description matching, and Item Pivot aggregation.

## When to invoke

Use this skill when the task matches the description, when reviewing the related area, or when another skill or agent asks for this specialist check. Keep the skill set minimal for the task and defer to `CLAUDE.md`, `.claude/rules/`, and direct user instructions.

## Mandatory inspection steps

1. Inspect mapping decisions, import items, operational rows, and report/pivot builders.
2. Reject HSN-only automatic mapping.
3. Verify BOE and allotment item names inherit from linked licence import items.
4. Check Item Pivot aggregation by canonical item name and norm, including CIF-related totals that depend on the mapping.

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

Mapping audit with propagation evidence, unsafe mappings, affected reports, and tests.

## Related skills

- `dfia-business-rules`
- `license-reporting-auditor`

## Verification requirements

Report exact commands, exit status, test counts where available, warnings, skipped checks, unverified areas, and any remaining blockers. Docs-only audits require diff validation instead of application test gates.
