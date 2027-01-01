# MASTER TODO (task register)
Columns: ID · Module · Description · Pri · Owner(role) · Depends · Status · Test evidence · Completed
Owner = specialist agent role. "—" = none. Dates ISO.

| ID | Module | Description | Pri | Owner | Depends | Status | Evidence | Completed |
|---|---|---|---|---|---|---|---|---|
| T-A01 | Infra | Repo/branch audit, route + API inventory, DB map, module ownership | P2 | tech-lead | — | COMPLETED | sitemap-route-inventory.md, route-api-mapping.md, database-audit.md | 2026-12-31 |
| T-A02 | Infra | CI checks + disposable-DB browser harness | P2 | devops-sre | — | IN_REVIEW | scripts/test/run_data_bearing_browser_e2e.sh; CI not re-verified | — |
| T-A03 | Infra | Green baseline: fix 5 backend + 1 frontend failing tests | P1 | qa-test-engineer | D-STALE | BLOCKED | baseline-2027-01-01.md | — |
| T-A04 | Infra | NEW-001 order-dependent `test_report_preload`; NEW-002 flaky vitest | P2 | qa-test-engineer | — | NOT_STARTED | baseline-2027-01-01.md | — |
| T-B01 | Auth | Login redesign | P2 | frontend-engineer | T-O01 | NOT_STARTED | — | — |
| T-B02 | Auth | JWT/session lifecycle, reset, refresh, expiry verification | P1 | security-auditor | — | NOT_STARTED | security-audit.md (2026-12-31, not re-run) | — |
| T-B03 | Auth | RBAC matrix (API + UI); USER_MANAGER takeover fix | P1 | security-auditor | — | COMPLETED | test_role_permission_matrix.py, role-ui.real.spec.ts; DEF-006/010/011 | 2026-12-31 |
| T-B04 | Auth | Owner decision: ordinary-user password reset | P2 | owner | — | BLOCKED | session-resume-state.md | — |
| T-B05 | Auth | Activity log pagination/virtualization (PERF-004 UI part) | P2 | frontend-engineer | — | NOT_STARTED | performance-audit.md | — |
| T-C01 | Dashboard | Redesign + KPI drill-down + validate totals vs source | P2 | frontend-engineer | T-O01 | NOT_STARTED | — | — |
| T-D01 | License | Licenses workspace (create/edit in drawer) | P2 | frontend-engineer | — | COMPLETED | commit 0cc79055 | 2026-12-31 |
| T-D02 | License | Active DFIA report fixes (DEF-001/002/004) | P1 | backend-engineer | — | IN_REVIEW | test_active_dfia_report_view.py; DEF-004 guard fails in full run (NEW-001) | — |
| T-D03 | License | Balance calc: negative balance on overdraw (DEF-007) | P1 | backend-engineer | — | IN_REVIEW | 2 stale tests in test_all_conditions.py fail | — |
| T-D04 | License | OCR/PDF extraction, Hindi, corrupted PDF, dup detection re-test | P2 | qa-test-engineer | — | NOT_STARTED | — | — |
| T-D05 | License | Active-licenses N+1 (PERF-002) | P1 | performance-engineer | — | COMPLETED | query-budget tests; timings not re-measured | — |
| T-E01 | BOE | BOE debit validation (DEF-006 negative debit) | P1 | backend-engineer | — | COMPLETED | test_row_details_non_negative.py; boe-flows.real.spec.ts | 2026-12-31 |
| T-E02 | BOE | BOE list N+1 (PERF-001) | P1 | performance-engineer | — | COMPLETED | test_boe_list_query_budget.py | 2026-12-31 |
| T-E03 | BOE | Recompute historical reconciliation counts (1,043/317/2/53/1,699/109) from current DB | P1 | data-engineer | disposable DB copy | NOT_STARTED | historical only | — |
| T-E04 | BOE | Over-balance BOE rule | P1 | owner | — | COMPLETED | DEF-007 decision recorded | 2026-12-31 |
| T-E05 | BOE | BOE workspace consolidation (WorkspaceShell) | P2 | frontend-engineer | T-O01 | NOT_STARTED | revised-implementation-plan step 4 | — |
| T-F01 | Allotment | Allocation/availability caps, %-pool at allocation | P1 | backend-engineer | — | COMPLETED | test_pivot_trusted_totals.py pools; decisions D-A..D-F | 2026-12-31 |
| T-F02 | Allotment | Fix 2 stale replan tests (OBS-003) | P2 | qa-test-engineer | peer session editing file | BLOCKED | baseline-2027-01-01.md | — |
| T-F03 | Allotment | Concurrency, duplicate-debit, reversal regression tests | P1 | qa-test-engineer | — | NOT_STARTED | — | — |
| T-F04 | Allotment | OBS-002: %-pool trusts client `is_restricted` flag | P3 | backend-engineer | owner | NOT_STARTED | defect-register.md | — |
| T-F05 | Allotment | Allotments workspace consolidation | P2 | frontend-engineer | T-O01 | NOT_STARTED | — | — |
| T-G01 | Trade | Trade create/edit money flows; DEF-009 server recompute | P1 | backend-engineer | — | COMPLETED | trade-flows.real.spec.ts (16) | 2026-12-31 |
| T-G02 | Trade | DEF-009 old stored lines recompute on next save | P2 | owner | — | BLOCKED | open question | — |
| T-G03 | Trade | Payments API fix (DEF-005) | P3 | backend-engineer | — | IN_REVIEW | no dedicated check in baseline | — |
| T-G04 | Trade | Trades workspace consolidation | P2 | frontend-engineer | T-O01 | NOT_STARTED | — | — |
| T-H01 | Mapping | Audit + confirm single engine; mapping change → auto-replan | P1 | solutions-architect | — | IN_REVIEW | planning-mapping-audit.md | — |
| T-H02 | Mapping | HSN/SION Not-verified policy conformance tests | P2 | qa-test-engineer | — | NOT_STARTED | memory decision | — |
| T-I01 | Planning | E132 rules 80/81/69 + E1/E5 regression re-run | P1 | qa-test-engineer | — | IN_REVIEW | in 3,578 passing backend tests; not separately mapped | — |
| T-J01 | Pivot | DEF-012/014/015/016/017 fixes | P1 | backend-engineer | — | IN_REVIEW | test_pivot_trusted_totals.py 37 pass; DEF-016 approval pending | — |
| T-J02 | Pivot | **DEF-018** usage mapped to 2nd plan target dropped | P1 | backend-engineer | D-018 | BLOCKED | 4 strict xfails | — |
| T-J03 | Pivot | DEF-013 billed_cif paired SALE | P2 | backend-engineer | owner | BLOCKED | — | — |
| T-J04 | Pivot | DEF-019 %-pool in pivot cell (label first) | P3 | backend-engineer | owner | BLOCKED | xfail test_l5 | — |
| T-J05 | Pivot | DEF-021 summary row rebuilt from ItemNameModel identity; DEF-014b label | P2 | frontend-engineer | T-A04 | IN_REVIEW | commit 385e26e5; re-review approve-with-nits (dcb52e93); DEF-014b label still open | — |
| T-J06 | Pivot | Dynamic pivot (field registry, saved reports, export) | P2 | tech-lead | T-J02 | NOT_STARTED | docs/dynamic-pivot design only | — |
| T-J07 | Pivot | PERF-003 53.7 MB item-report payload pagination | P2 | performance-engineer | owner | BLOCKED | ui-perf-payloads.json | — |
| T-J08 | Pivot | Sticky-header test failure | P3 | frontend-engineer | — | NOT_STARTED | not in current baseline failures; re-check | — |
| T-K01 | UDIN | DB-driven registry, fetcher safety (403 stop, spacing, live gate) re-validate | P1 | data-engineer | — | NOT_STARTED | no current evidence | — |
| T-K02 | UDIN | UDIN UI/bulk upload/retry/status workflows + Playwright | P2 | frontend-engineer | T-K01 | NOT_STARTED | — | — |
| T-L01 | DFIA | Transferability/expiry/entitlement/CIF FC USD-only verification | P1 | data-scientist | — | NOT_STARTED | — | — |
| T-L02 | DFIA | Export incentives (no shipping-bill scope per owner) | P3 | product-manager | — | NOT_STARTED | memory: no shipping bill | — |
| T-M01 | Recon | Unified reconciliation verification + manual resolution queue | P1 | backend-engineer | T-E03 | NOT_STARTED | — | — |
| T-N01 | Reports | Report inventory; totals vs DB; Excel/CSV/PDF exports | P2 | data-scientist | — | IN_REVIEW | financial-validation.md | — |
| T-O01 | Design | Root DESIGN.md + tokens + Taste/Web-Guidelines skills installed | P2 | product-designer | — | IN_REVIEW | commit 3fdc33a9; `.claude/skills/` untracked | — |
| T-O02 | Design | Apply design system across all pages | P2 | product-designer | T-O01 | NOT_STARTED | — | — |
| T-O03 | A11y | DEF-022..027 fixes | P1 | frontend-engineer | — | IN_REVIEW | 117 axe scans 2026-12-31; not re-run in baseline | — |
| T-O04 | A11y | Keyboard/screen-reader manual pass; non-superuser axe | P2 | ux-researcher | T-O03 | NOT_STARTED | — | — |
| T-P01 | Nav | Page consolidation across modules, Command Centre | P3 | ux-researcher | T-O01 | NOT_STARTED | navigation-migration-plan.md | — |
| T-Q01 | Backend | Endpoint audit, serializers, response consistency, indexes | P2 | backend-engineer | — | NOT_STARTED | route-api-mapping.md partial | — |
| T-Q02 | Backend | Celery/Redis reliability, retries, idempotency review | P2 | devops-sre | — | NOT_STARTED | — | — |
| T-R01 | Prod | Backup/restore, rollback, nginx/gunicorn, logging verification | P1 | devops-sre | — | NOT_STARTED | production-readiness.md | — |
| T-S01 | Playwright | Route-by-route specs: desktop/tablet/mobile, console + failed-API detection | P1 | qa-test-engineer | disposable DB | IN_REVIEW | crawl 42 routes; a11y-sweep 117 scans; real specs | — |
| T-S02 | Playwright | Re-run full e2e/a11y/perf on a seeded disposable DB | P1 | qa-test-engineer | — | NOT_STARTED | baseline excluded | — |
| T-S03 | QA | Independent QA review of all new tests and fixes | P1 | code-reviewer | all | NOT_STARTED | — | — |

Nothing here is VERIFIED: no independent QA has been run on the current baseline.
