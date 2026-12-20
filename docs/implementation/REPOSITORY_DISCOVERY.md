# Repository Discovery (implementation programme entry point)

2026-11-16 · base `e6dfc9b7` (`feature/version5`).

A full, evidence-backed Phase Zero discovery already exists in `docs/erp-transformation/` (00–14, produced 2026-11-15/16 from code, the local dev DB and gate runs).
Per the master prompt ("do not repeatedly audit completed work"), this file **summarises and points to it** instead of re-auditing. Re-verify any statement before relying on it for a business-rule change.

## Current architecture
- **Backend** (`backend/`, Django 6 / DRF / Python 3.14, Postgres, Redis, Celery). Apps: `accounts`, `core`, `license`, `allotment`, `bill_of_entry`, `trade`, `reconciliation`, `tasks`. A modular monolith with app cycles hidden by local imports, and signal-driven balance writes. Details: `02-current-architecture.md`, `01-system-inventory.md`.
- **Frontend** (`frontend/`, React 19, TS 5.9, Vite, Tailwind v4, shadcn). It has 9+ table implementations and partial TanStack Query adoption. RHF/Zod are **not installed** (OD-09: no new form lib without a decision), and `strict:false`. See `09-ui-ux-assessment.md`.
- **MDS** (`master-data-service/` + `mds-client/`): an independent service, retained (OD-05).
- **Database**: `03-database-architecture.md` (16 duplicate indexes, no CHECK constraints on CIF/qty, CASCADE on financial FKs (OD-16), stale unused MVs (OD-19), activity log with no retention (OD-18)).

## Completed modules / approved work already landed
| Item | Commit |
|---|---|
| Green CI-equivalent baseline (2,972 backend tests, vitest 546, MDS, mds-client) | `5c509493`, `b2bbbf99` |
| OD-10 ledger Current Balance = financial engine | `ea029f1d` |
| OD-01 signed Available CIF + `is_over_utilised`; OD-02 pivot uses canonical engine | `1437b381` |
| OD-21 item pivot planned/unplanned separation | `91407568` |
| OD-09 drf-spectacular schema gate + pip-audit | `6f586184` |
| OD-06 security remediation | **uncommitted in protected workspace**, not in base |

## Incomplete / open
- **Balance consolidation (P2):** 4 licence-level engines and 25 DUP rules (`05-duplicate-logic-register.md`). Consolidation waits for OD-12/OD-14.
- **Allotment/BOE/Invoice (P3):** blocked by OD-11..OD-15.
- **Performance (P1):** BOE list 1,208 q/page, active-licences report 7,034 q / 5.8 s, licence detail 289/771 q, item report 61 MB (`07-performance-baseline.md`, `14 §J`).
- **API v1 / JWT cookie (OD-07):** approved, not started.
- **Security P4:** AUTHZ-02 (USER_MANAGER can edit superusers), media default-deny and upload validation (`08-security-assessment.md`).
- **Frontend platform (P5)** and **Licence Workspace (P6):** not started.
- **Dead code (OD-08):** manifest ready, removal not executed.

## Test status (base `e6dfc9b7`, from `13-completion-checklist.md`)
All gates green at the last full run. Smoke re-check this session: `apps/bill_of_entry/tests` 10/10 passed from a worktree with an isolated `TEST_DB_NAME`.

## Major dependencies
`requirements.txt` (drf-spectacular 0.30.0 pinned; 75 pip-audit advisories excepted until 2027-01-15, upgrade decision pending), `frontend/package.json` (8 verified-unused deps, OD-08 §A2). See `dependency-register.md`.

## Critical implementation risks
1. Financial numbers: any change near `balance_calculator.py` / ledger builders needs `cif-balance-auditor` and a BUSINESS-RULE CHANGE note (`.claude/rules/business-rules.md`).
2. OD-06 drift: base lacks OD-06; worktrees must not edit `settings.py`, `core/apps.py`, `.gitignore`, `scripts/dev/quality-gate.sh`.
3. Shared test DB: parallel runs need a distinct `TEST_DB_NAME`.
4. No production-shaped trade data (dev DB has 0 trades, OD-17), so trade/invoice changes cannot be verified against real data.
5. Prior "FROZEN/APPROVED" docs from 2026-08 are leads, not evidence (ED-000).
