# Integration register

## Reconciliation 2027-01-01
HEAD is `054f4d4c`, in sync with origin (the 2026-12-31 section below cites HEAD `7850f488`; it is historical). Author of all recent commits is the single git user, so git cannot distinguish sessions: **authorship by session is UNVERIFIED for every commit**; only the content below is verified from `git show`.

| Commit | Verified content | Notes |
|---|---|---|
| `054f4d4c` "docs(dynamic-pivot): add phase-1 item pivot audit and independent review" | 209 files: 168 added, 41 modified. 119 UI screenshots, `docs/dynamic-pivot/` (17), `docs/master-transformation/` (16), 9 e2e specs + perf spec, ~11 backend files (BOE serializer/model/view, reconciliation query service, active-licenses report, role-matrix and pivot trusted-totals tests, seed command), frontend components/pages (selects a11y, WorkspaceShell, masters, planning, allotment action), `scripts/qa/`, `CLAUDE.md`, `.gitignore`. | Title covers only the docs. It swept in work from earlier uncommitted sessions (the 2026-12-31 "uncommitted" list). Not rewritten: history is preserved. |
| `553dd061`, `90ddcb57`, `179bfffd`, `7eea5db4`, `bc9d99c9` | DEF-007 balance, DEF-007 task creator, DEF-004 preload, DEF-008 port, DEF-006 takeover | Messages match their subjects. |

Unmerged local branches: 32 (`git branch --no-merged HEAD`); none touched. Stash `stash@{0}` and worktree `.claude/worktrees/dfia-parser` (detached `58a2c57a`) untouched.
Untracked, unattributed, left alone: `.claude/skills/`, `skills-lock.json`.

---
# Historical (2026-12-31)

Integration branch: `feature/fix-to-production` (HEAD 7850f488). Chosen by repo policy (CLAUDE.md "Branch policy"), not inferred.

| Source | Action | Reason |
|---|---|---|
| 15 `hotfix/*` | none | 0 commits missing from HEAD (already contained) |
| `feature/v5`, `develop`, `master` | none | policy forbids merge/touch; HEAD is 0 ahead / 61 behind develop, 105 ahead / 293 behind v5 |
| ERP / acct / orch / wip / misc branches | none | merge/cherry-pick into this branch is forbidden by policy; T5-T9 frozen per owner |
| stash@{0} `v5-wip`, worktree `dfia-parser` | preserved untouched | unreviewed; no drop/apply |
| Working-tree changes (e2e specs, `docs/dynamic-pivot/`, screenshots) | preserved untouched | owner/other-session work; commit only on owner request |

No merges, resets or source edits were made in this pass.
