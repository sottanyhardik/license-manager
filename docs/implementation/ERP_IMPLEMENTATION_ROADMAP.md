# ERP Implementation Roadmap

2026-11-16 · base `e6dfc9b7`. This builds on `docs/erp-transformation/10-transformation-roadmap.md` (phases P0–P8) and maps it onto the 15 requested modules.
Status is evidence-based. No completion percentages are given, because no metric exists that would support one.
Complexity: S < 1 day, M 1–3 days, L > 3 days of agent work.

| # | Module | Current status (evidence) | Missing / next tasks | Blocking decisions | Cx |
|---|---|---|---|---|---|
| 1 | Core licence management | Working CRUD, detail, overview (`apps/license`); licence detail 289/771 queries (07) | T-07 licence detail `nested_items` prefetch (`serializers/license.py:382,417,451`) | — | M |
| 2 | Financial ledger & canonical balances | OD-01/02/10 landed (`1437b381`, `ea029f1d`); 4 engines still exist (05) | T-04 `customs_available_cif` field + label; P2 consolidation into one snapshot loader | T-04 engine decided (`calculate_customs_balance`); floor OD-01b open; P2: OD-12, OD-14 | L |
| 3 | BOE management & reconciliation | Working; BOE list 1,208 q/page | **T-01 perf (IN PROGRESS)**; reconciliation summary 152 q | OD-20 for natural-key constraints | M |
| 4 | Invoice management & reconciliation | Working; no dev trade data | Invoice totals from stored values | OD-11, OD-15, OD-17 | M |
| 5 | Allotment management | Working; allocation orchestration lives in a 497-LOC view | Move to service (behaviour-preserving) | OD-12, OD-13 | L |
| 6 | Item pivot & planning | OD-21 landed (`91407568`); pivot 856 ms, 169× `latest_transfer` | **T-02 UNPLANNED label (IN PROGRESS)**; T-08 pivot prefetch (`models/core.py:846`); T-09 direct `plannable_capacity_cif` unit test (14 §E gap) | — | S–M |
| 7 | Trade accounting | Working; trade running balance excludes COMMISSION (OD-03) | T-10 OD-03 labelling follow-ups (`LicensesTable.tsx:592`, `serializers/ledger.py:236-241`); per-company-balance negative test | OD-15 (rounding/profit) | S |
| 8 | Commission management | Commission rows visible, excluded from running balance | Symmetric vs excluded in balance | OD-14 | — |
| 9 | Customer management | Customers = `CompanyModel` masters; no separate module | Travels with masters/MDS | OD-05 contract doc | — |
| 10 | Accounting & payment ledger | Not found as a distinct module in the repo | Requirements needed before design | Owner scope (not in register) | — |
| 11 | Reporting & exports | Screen = Excel = PDF parity tests exist for balance | T-06 active-licences report prefetch (7,034 q → bulk); GZip; item-report payload 61 MB | Pagination needs OD-07 v1 | M |
| 12 | Operational dashboards | Dashboard 19 q, cached | AUTHZ-06 role classes on dashboard | — | S |
| 13 | MDS integration | Independent service retained (OD-05) | T-11 contract/ownership/sync doc | — | S |
| 14 | Performance & optimisation | Baseline in 07, plan in 14 §J | T-01, T-06, T-07, T-08 (each: identical output + query-ceiling test) | — | M |
| 15 | Regression & release readiness | Gate green at base | Full gate at each milestone; production blocked by OD-06 ops | OD-06 ops (owner) | — |

Cross-cutting:
- **T-05 OD-07 `/api/v1/` aliases** (IN PROGRESS).
- T-12 JWT refresh cookie behind a flag (OD-07 part 2).
- T-13 AUTHZ-02 (USER_MANAGER → superuser path). This narrows an existing permission, so I'm confirming with the owner first.
- T-03 OD-08 §A dead-code batch: on hold for owner confirmation (bulk deletion; #25 can't be verified without deployment config, which this programme doesn't inspect).

Blocked (do not start): P3 invoice/allotment rule changes (OD-11..15), P7 constraints/retention/MVs (OD-16..20), Item Report client-side totals (D-2/D-3).
