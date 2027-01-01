# Current-session inventory

> **Update 2027-01-01:** HEAD `054f4d4c`, 0 ahead/0 behind origin; the 3 unpushed commits and the 18 modified / 118 untracked files listed below were since committed (chiefly in `054f4d4c`). Remaining dirty: `.DS_Store`, one allotment test and one a11y JSON (unattributed peer edits), untracked `.claude/skills/` and `skills-lock.json`. Unmerged branches: 32. Stash and dfia-parser worktree unchanged. The text below is the 2026-12-31 snapshot.

# (historical) forensic pass, 2026-12-31

Checkout: `feature/fix-to-production` @ a49f3833. No merges, resets or source edits were made.

## Topology (measured)
- HEAD is 105 commits ahead of / 293 behind `feature/v5`; 0 ahead / 61 behind `develop`.
- `feature/fix-to-production` is 3 commits ahead of origin (unpushed): ee52b86b, 84a6d4ed, a49f3833 (class **E**).
- Working tree: 18 modified (6 e2e specs, .gitignore, .DS_Store, screenshot artefacts) and 118 untracked (`docs/dynamic-pivot/`, UI screenshots) (class **F**).
- Stash: `stash@{0}` "On master: v5-wip" touches `license/models/core.py` and `services/condition_pool.py` (class **C/F**, unreviewed).
- Worktrees: `.claude/worktrees/dfia-parser` (detached 58a2c57a, 6 dirty entries) (class **F**).

## Branch classes (commits not in HEAD / not in feature/v5)
| Group | Branches | Class | Notes |
|---|---|---|---|
| Hotfix branches | 15 `hotfix/*` | already in HEAD (0 not in HEAD) | **A/E**: contained in HEAD, not in `feature/v5` |
| ERP snapshots | `feature/erp-impl-*` (5), `erp-implementation`, `erp-integration-f4`, `version5`, `orch/T-*` (6) | **E/J?** | 15 not in HEAD, 11 not in v5; WIP snapshots, many identical tips, need dedup |
| Accounting | `acct/integration-*`, `docs/erp-accounting-audit`, `wip/acct-nav-roles`, `wip/boe-erp`, `wip/ecc-generic-erp` | **E** | 53-101 not in HEAD, 1-5 not in v5; possible conflict with single-org rules |
| Misc | `feature/nav-redesign`, `v5-throttle-retry`, `fix/trades-list-ordering`, `docs/t2f-lifecycle-audit`, `worktree-agent-*`, `wip/dfia-parser` | **E/C** | each needs per-commit review |
| Subsumed | `feature/planning`, `masters/generic-template-8`, `feature/v5`, `backup/develop-*` | **J/obsolete?** | 0 not in v5 (already in v5) |
| Remote-only | `origin/codex/erp-business-requirements-implementation`, `origin/erp/business-requirements-continuation`, `origin/docs/license-manager-superpower-plan`, `origin/legacy/archive-baseline-2026-11-14` | **unverified** | not inspected yet |

## Not inspected (unavailable or deferred)
PRs (needs `gh`), other tool sessions' chat history, CI artefacts, test baseline (not run).

## Open decisions for the owner
1. Integration target. Project memory says `feature/v5` is the only integration branch and develop/master are never touched, but HEAD is 293 commits behind it. Which is it: merge HEAD into v5, or something else?
2. Whether the ERP/accounting branches are in scope (memory says T5-T9 frozen).
3. Whether to keep the stash and the dfia-parser worktree as they are.

## Test baseline (2026-12-31, feature/fix-to-production @ a49f3833, dirty tree)
| Check | Result |
|---|---|
| Backend pytest (full, unique TEST_DB_NAME) | 3283 passed, 0 failed, 12m56s; coverage 75% |
| Frontend typecheck (tsc) | pass |
| Frontend lint (eslint) | 0 errors, 10 warnings |
| Frontend vitest | 630 passed |
| Frontend build (vite) | pass |
| Playwright e2e (default, mocked) | 173 passed, 8 skipped, 1 failed (3.3m). Failed: item-pivot.sticky (needs seeded E2E2509 licence on a real backend). Skipped: 4 real-backend specs (need LM_REAL_E2E harness) |

### Real-backend harness (scripts/test/run_data_bearing_browser_e2e.sh, ports 8765/41732, disposable DB, dropped after run)
179 passed, 3 failed (3.6m). Failures coincide with uncommitted work in the tree:
- `data-bearing.real.spec.ts:156` (compact viewports): "Invoice #E2E-ALLOTMENT-2509" not found; seed_browser_2509.py has uncommitted edits.
- `package-download.spec.ts` and `financial-ledger-invoices.spec.ts`: Celery jobs reached `server_ready`, but the browser never saved a PDF (`__lmFiles` empty) within 90s; `fakeDirectoryPicker.ts` is untracked/new and both specs are modified.
Not yet root-caused. Not attributed to committed code.
