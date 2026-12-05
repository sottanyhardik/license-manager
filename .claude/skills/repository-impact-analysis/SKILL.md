---
name: repository-impact-analysis
description: Trace blast radius for a proposed change using the project index before implementation or review.
metadata:
  origin: project
  superpowers_integration: true
---
# repository-impact-analysis

## Purpose

Trace blast radius for a proposed change using the project index before implementation or review.

## When to invoke

Use this skill when the task matches the description, when reviewing the related area, or when another skill or agent asks for this specialist check. Keep the skill set minimal for the task and defer to `CLAUDE.md`, `.claude/rules/`, and direct user instructions.

## Mandatory inspection steps

1. Start with `git status --short` and preserve existing dirty files.
2. Use `grep`/`rg` against `.claude/index/symbols.tsv`, `imports.tsv`, and `dependents.tsv` for affected symbols and callers.
3. Map backend, frontend, tests, docs, CI, and migration impact.
4. Recommend the minimum safe implementation and regression suite.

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

Impact report with changed/affected files, callers, contracts, risks, test plan, and safe sequencing.

## Related skills

- `search-first`
- `regression-testing`

## Verification requirements

Report exact commands, exit status, test counts where available, warnings, skipped checks, unverified areas, and any remaining blockers. Docs-only audits require diff validation instead of application test gates.
