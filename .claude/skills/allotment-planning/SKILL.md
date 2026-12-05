---
name: allotment-planning
description: Review allotment reservations, planned quantities/CIF, remaining plan balances, BOE utilisation updates, and SAT decision conflicts.
metadata:
  origin: project
  superpowers_integration: true
---
# allotment-planning

## Purpose

Review allotment reservations, planned quantities/CIF, remaining plan balances, BOE utilisation updates, and SAT decision conflicts.

## When to invoke

Use this skill when the task matches the description, when reviewing the related area, or when another skill or agent asks for this specialist check. Keep the skill set minimal for the task and defer to `CLAUDE.md`, `.claude/rules/`, and direct user instructions.

## Mandatory inspection steps

1. Inspect allotment models/services, plan services, BOE links, and item balance helpers.
2. Check SAT-DEF-150 and hidden-BOE plan behavior before proposing changes.
3. Verify saved plans follow approved live-balance update behavior.
4. Do not alter reservation release or plan consumption semantics without approval.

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

Allotment planning audit with decision references, evidence, test matrix, and blockers.

## Related skills

- `dfia-business-rules`
- `boe-reconciliation`

## Verification requirements

Report exact commands, exit status, test counts where available, warnings, skipped checks, unverified areas, and any remaining blockers. Docs-only audits require diff validation instead of application test gates.
