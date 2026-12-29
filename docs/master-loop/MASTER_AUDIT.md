# MASTER AUDIT — Phase 0 discovery (2026-12-29, branch feature/v5)

Read-only discovery. No application code or business logic was changed. Evidence comes from three read-only
audits (portal/infra, mapping/planning, frontend/QA) plus repo inspection. **No tests were run**; gate state below is
copied from existing trackers, not re-verified.

Existing overlapping audit material (do not duplicate; link): `docs/audit/SYSTEM_AUDIT_MASTER.md`,
`docs/audits/*`, `docs/discovery/*`, `docs/MASTER_BUSINESS_RULES.md`, `docs/MASTER_CALCULATION_REGISTER.md`,
`docs/decisions/2026-12-21-unified-planning-mapping-engine.md`, `docs/ERP_MAPPING_AUTONOMOUS_EXECUTION_STATUS.md`.

## 1. Capability matrix (master prompt vs repository)

| # | Capability | Status | Evidence |
|---|---|---|---|
| 1 | Headless browser automation (Playwright) | MISSING | No Playwright/Selenium in backend requirements; only repo-root `tests/e2e`. Portal flows are `requests.Session` calls. |
| 2 | Portal fetch (ICEGATE BE track, DGFT ownership, DGFT QR) | PARTIAL | `apps/bill_of_entry/scripts/boe.py:119,150,183`; `apps/license/services/dgft_ownership.py:130`; `apps/license/parsers/dfia_pdf.py:677`. CAPTCHA text is a call parameter, no stored pending hand-off state. |
| 3 | Encrypted credential store | MISSING | DGFT ids/session/CSRF come from env or `.env_dgft` (`update_license_ownership.py:48-67`). No Fernet/cryptography. Only `make_password` for sync tokens. |
| 4 | Session reuse | MISSING | Cookies are dicts passed between tasks; no persisted/refreshed session object. |
| 5 | Source document registry (hash, URL, fetched_at, dedupe) | MISSING/PARTIAL | BOE: `is_fetch` + `boe_pdf_copy` only. Licence docs: FileField. Reusable hash pattern: `accounting/models/banking.py:34` (`file_sha256`), `core/sync/media.py:94`. |
| 6 | Extraction / OCR | PARTIAL | DFIA parser has pypdf, pyzbar QR, pytesseract, fallback chain (`dfia_pdf.py:606-714`). BOE parser pypdf only. `apps/dfia_parser/services/` empty. |
| 7 | Licence category classifier (DFIA/MEIS/SEIS/OTHER/UNKNOWN) | MISSING | `source_kind` tags origin only. |
| 8 | Background jobs (Celery/Redis) | EXISTS | `lmanagement/celery.py`, `settings.py:357-410`; queues `celery`, `matching`; autoretry on OperationalError only; **no dead-letter**. |
| 9 | Audit trail | EXISTS, not unified | `ProductIntelAuditEvent`, `MappingChange`, `LicensePackageAuditEvent`, `TradePairAudit`, `InvoiceDocumentAuditEvent`, `ItemNameMergeAudit`. No `AutomationJob/Event`. |
| 10 | Mapping engine | EXISTS (fragmented) | Four stores: `ImportItemNameOverride` > `NormImportApproval` > `ImportItemMappingApproval` > `ImportDescriptionMapping`; read facade `classification_facade.py`. |
| 11 | Confidence bands + review queue | EXISTS | `product_matching.py:46` HIGH 95 / STRONG 90 / REVIEW 80 / <80 unclassified; bulk only >=95 and conflict-free. Equivalent in effect to the prompt's 95 / 80-94 / <80 (owner spec 2026-11-19: 80-94 is split into STRONG 90-94 and REVIEW 80-89, both review). D5 = keep. |
| 12 | AI-assisted suggestion | PARTIAL, advisory | Local MiniLM semantic step (`product_matching_semantic.py`, capped at 89) + LogReg learner (`learn.py`). **No LLM.** Decision 2026-12-23 *rejects* an AI/agent platform. |
| 13 | Learning from corrections | EXISTS (deterministic) | `ProductMatchDecision`, aliases, version tables, `MappingChange`; correction becomes a 100% alias (`decide()` `product_matching.py:543`). No confidence decay. |
| 14 | Unified planning engine | EXISTS | `canonical_planning_service.py:205`, `database_driven_sion_planner.py`, `sion_rule_engine/resolver`. Legacy planners still present: `e5_plan`, `e126_plan`, `norm_plan`, `milk_planner`. |
| 15 | Split / percentage / CIF cap / over-allocation | EXISTS | `_split_by_percentage` (`database_driven_sion_planner.py:216`), `plan_enforcement.py`, signed balances with `is_over_utilised`. |
| 16 | Plan versioning + explanations | PARTIAL | `LicenseItemPlan.allocation_provenance` JSON; `SionPlanningRule` edited in place (no versioning, `models/planning.py:539`). |
| 17 | Item Pivot UI | EXISTS | `pages/reports/ItemPivotReport.tsx`, `ItemReport.tsx`, `pages/mapping/*`, `NormMappingPanel`. |
| 18 | Verification Queue screen | MISSING | Closest: `MappingQueue` in `CentralProductMappingWorkspace.tsx`. No confidence display, no "needs verification"/"planning failed" filters, no Automation Dashboard. |
| 19 | Reconciliation | EXISTS | `apps/reconciliation`, cross-surface reconciliation service, ReconciliationAuditLog. |

## 2. E132 regression state
- Rule 80 (Group 1 Cheese/Cream/Butter/Sunflower/Canola/Rapeseed = one pool 60% @ $5.50/kg; Group 2 PKO 40% @ $1.80) is **owner-approved** (`docs/decisions/2026-12-21-e132-rule80-group1-pool.md`; migrations `core.0023`, `license.0086`).
- Rule 69 (PKO) wins broad 1513 rows that are not 0406. Rule 81 text **not found in docs; status unverified**.
- Legacy $7.00 vs active $5.50 cheese rate: `license.0086` never alters an existing rule, so databases can differ. Pinned by `test_e132_cheese_rate_switch.py`. Conflict not documented as closed -> owner decision.
- Open display issue: pivot shows usage under SUNFLOWER OIL while plan reconciliation shows CHEESE.

## 3. Known gate baseline (from trackers, NOT re-run)
- Backend: 1 xfail, pre-existing ruff F401 failure; one recorded gate run with 18 failures (line 756 of the ERP tracker).
- Playwright: 52 failed / 19 skipped recorded (51 from legacy `responsive.spec.ts`).
- Backend ~400 test files; frontend ~168 vitest files + 39 Playwright specs. CI: `.github/workflows/ci.yml`.

## 4. Duplicates / overlap worth flagging (not judged)
Planners: canonical, database-driven, e5/e126/norm/milk, scoped, shadow-comparison. Mapping stores: 4 + `ProductMatchDecision`/aliases.
`RULE_AUTO_LINK` is still read in `signals.py:358,473` (documented OFF). A decision records "do NOT add a fifth store".

## 5. Environment note
Working tree had one untracked file `backend/pc_to_dwp.py` that this discovery did not create; left untouched.
