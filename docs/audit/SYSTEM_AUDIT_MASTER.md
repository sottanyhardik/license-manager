# License Manager System Audit Master

Generated: 2026-12-02

## Scope

This audit covers the full License Manager repository:

- Django/DRF backend under `backend/`
- React/TypeScript frontend under `frontend/`
- Django master data service under `master-data-service/`
- Python MDS client under `mds-client/`
- repository instructions, skills, rules, CI, existing audit/SAT/decision documentation

The audit is evidence-based and preserves pre-existing work. No production data, remote database, push, merge, deploy, reset, clean, stash, or destructive operation is authorized by this audit.

## Repository Baseline

| Item | Evidence |
|---|---|
| Branch | `feature/v5` |
| Tracking | `feature/v5...origin/feature/v5 [ahead 6]` |
| Initial dirty files | Recorded from `git status --short --branch` on 2026-12-02 before audit edits |
| Instructions read | `CLAUDE.md`, `AGENTS.md`, `.claude/rules/business-rules.md`, `.claude/rules/safety.md`, `docs/claude/ORCHESTRATION.md`, `docs/ERP_AUTONOMOUS_EXECUTION_STATUS.md` |
| Index evidence | `.claude/index/CODE_MAP.md` generated 2026-12-02 10:19 UTC, 2220 files, 14263 symbols |
| Environment doctor | `sh scripts/dev/doctor.sh` exit 1, 14 OK, 3 missing |
| Frontend quality gate | `sh scripts/dev/quality-gate.sh frontend` exit 0; lint/typecheck/unit/build passed |
| Backend quality gate | `sh scripts/dev/quality-gate.sh backend` exit 1; checks/migrations/lint passed; tests failed |
| MDS quality gate | `sh scripts/dev/quality-gate.sh mds` exit 0; migration check and 26 tests passed |
| MDS-client quality gate | `sh scripts/dev/quality-gate.sh mds-client` exit 0; 34 tests passed |

## Pre-existing Modified and Untracked Work

The checkout already contained substantial modified and untracked work before this audit began. Treat these as pre-existing user work unless a later audit log explicitly records this run editing them.

Modified at baseline:

- `.DS_Store`
- `.claude/skills/regression-testing/SKILL.md`
- `AGENTS.md`
- `backend/apps/bill_of_entry/api/serializers.py`
- `backend/apps/license/services/balance_calculator.py`
- `backend/apps/license/services/balance_snapshot.py`
- `backend/apps/license/tests/test_license_overview_summary_view.py`
- `docs/engineering/MASTER_UPGRADE_PLAN.md`
- `docs/engineering/PHASE_0_BASELINE.md`
- `docs/engineering/SUPERPOWERS_INTEGRATION.md`
- `frontend/e2e/license-overview.accessibility.spec.ts`

Untracked at baseline included `.agents/`, `.claude/reference/superpowers/`, many `.claude/skills/*` directories, many `docs/engineering/SUPERPOWERS_*` documents, `docs/engineering/OWNER_DECISIONS_REQUIRED.md`, `docs/engineering/TECHNICAL_DEBT_REGISTER.md`, and `scripts/dev/validate-superpowers-integration.py`.

## System Map

| Area | Current evidence |
|---|---|
| Backend apps | `backend/apps` has 1147 non-cache files and 374 test files by repository scan |
| Frontend source | `frontend/src` has 644 files and 164 test files by repository scan |
| Frontend e2e | `frontend/e2e` has 39 spec/support files |
| Master data service | `master-data-service` has 4787 non-cache files and 26 test files by repository scan |
| MDS client | `mds-client` has 36 files and 12 test files by repository scan |
| Most depended-on backend files | `backend/apps/license/models/__init__.py`, `backend/apps/core/models.py`, `backend/apps/bill_of_entry/models.py`, `backend/apps/allotment/models/__init__.py`, `backend/apps/trade/models.py`, `backend/apps/license/services/balance_calculator.py` |
| Most depended-on frontend files | `frontend/src/api/axios.js`, `frontend/src/components/ui/button.tsx`, `frontend/src/lib/utils.ts`, `frontend/src/context/AuthContext.tsx` |


## Verification Baseline Captured

| Gate | Result | Evidence |
|---|---|---|
| Frontend | Pass | lint PASS with 20 warnings and 0 errors; typecheck PASS; unit tests PASS with 159 files and 1129 tests; build PASS |
| Backend | Fail | `pytest tests/` had 1 architecture failure and 245 pass; app-level tests had 15 failed, 4421 passed, 1 xfailed in 1110.65s |
| MDS | Pass | migration check PASS; 26 pytest tests passed in 0.48s |
| MDS-client | Pass | 34 Django runtests passed |

Backend failure clusters are concentrated in protected areas: private cross-app imports, CIF attribution, central item mapping, inventory balance reporting, item-pivot split target reconciliation, DEC-50 audit idempotency, signal recalculation, SION planning waterfall, and stored available quantity precision.

## Protected Business Rules

Authoritative sources:

- `.claude/rules/business-rules.md`
- `docs/qa/SAT_USER_DECISION_REGISTER.md`
- `docs/engineering/DOMAIN_REGRESSION_MATRIX.md`
- `docs/ERP_AUTONOMOUS_EXECUTION_STATUS.md`

Confirmed decisions:

- Licence-level CIF balance preserves signed negative balances and exposes `is_over_utilised`.
- M2M-linked allotment to BOE means full consumption for that allotment.
- Trade line pricing is server-computed unless an explicit override is supplied with a reason.
- DEC-50 is approved as same-licence item CIF over-utilisation adjustment against another eligible item's unused CIF, with audit trail.
- SAT-DEF-140 is approved as USD-based null-DFIA thresholds: `<= 100` ignore/null, `> 100 <= 200` low warning, `> 200 <= 500` medium warning, `> 500` high-priority only when marked null/exhausted with more than 500 available.
- RC3/RC13 approve the hybrid architecture: calculated values may be stored for API performance, but canonical transactions remain the source of truth and must reconcile.

Open or conflicting decision evidence is tracked in `SYSTEM_OWNER_DECISIONS.md`.

## Current Audit Findings Snapshot

The detailed register is in `SYSTEM_FINDINGS_REGISTER.md`. Initial high-impact items are:

- Existing backend baseline tracker records a large failing backend baseline with 105 failures and 10 errors.
- Environment doctor shows Python 3.14 virtualenv and Django in that venv missing, so local full backend verification cannot be claimed from this shell until the gate proves otherwise.
- Approved SAT decisions are documented as not implemented in the SAT register, including DEC-50 and SAT-DEF-140.
- `docs/engineering/OWNER_DECISIONS_REQUIRED.md` still lists null-DFIA as a decision required, while `docs/qa/SAT_USER_DECISION_REGISTER.md` records C-4 as answered. The audit treats the SAT register as the more specific closure evidence and records the engineering doc as stale/conflicting until reconciled.
- The stateful audit dashboard is stale relative to the current date and repository scale, reporting a July 2026 generated date and older file counts.

## Verification Status

| Command | Exit | Evidence |
|---|---:|---|
| `git branch --show-current && git status --short --branch` | 0 | Branch and dirty baseline captured |
| `git log --oneline -15` | 0 | Recent feature and CI fixes captured |
| `sh scripts/dev/doctor.sh` | 1 | 14 OK, 3 missing |
| Repository file/test count scan | 0 | Counts captured for backend, frontend, MDS, client |

Full backend, frontend, MDS, MDS client, Playwright, and migration gates have not yet been run in this audit pass.

## Next Audit Work

1. Reconcile stale/conflicting decision documents against `docs/qa/SAT_USER_DECISION_REGISTER.md`.
2. Rebuild or update stateful audit evidence where safe.
3. Run quality gates as environment allows, starting with the least destructive checks.
4. Classify current failures into pre-existing, introduced, environment-related, flaky, or genuine defects.
5. Implement only safe, approved, reversible remediations after characterization tests and plan approval.
## Current Backend Verification State — 2026-12-02

- Baseline backend gate originally failed with 15 app-level failures, 4421 passed, and 1 xfailed.
- After safe remediation and regression repair, the latest full backend gate failed with the same architecture guard and 13 app-level failures, 4423 passed, and 1 xfailed.
- A focused rerun of the 13 app-level failure tests passed the mapping and item-pivot regression cases, leaving 8 failures in the SYS-OD-001 stored-available-quantity policy cluster.
- Changed-file static checks passed with ruff and flake8 undefined-name selection.
