# ERP autonomous execution status — Trade → Accounting → Banking → Reporting

Branch `docs/erp-accounting-audit` (worktree `.claude/worktrees/erp-accounting-audit`), based on `feature/v5` @ `01223ea7`.
Owner rule: work lands on `feature/v5`; this worktree is cherry-picked into it (`--only` paths). **Nothing pushed or
deployed. No production data touched.** Design: `docs/erp-accounting/04-*` + ADR-004.

Status legend: **Implemented** (code), **Tested** (automated tests green), **Dry-run validated**, **Migrated**,
**Approved**, **Deployed**. Nothing below is Approved/Deployed/Migrated on production.

## Decisions taken (routine, reversible; recorded instead of asked)

| ID | Decision (implemented) | Why safe |
|---|---|---|
| AD-01 | `EntityBooks` uses the existing `core.CompanyModel` id as its **primary key**, so the entity ids are the Trade entity ids. Entities are discovered from Trade and books are **activated** explicitly. No company is seeded or invented. It holds book configuration only. | No second company master; IDs preserved; MDS-mirrored master untouched |
| AD-02 | Each entity has its own `books_start_date`. Trades before it are not posted (opening balances cover them). Historical posting goes through the Migration Center dry run → explicit `confirm=true` execution. | Nothing posts automatically; dry runs write no vouchers |
| AD-03 | Paired trades: `from_company` = seller and `to_company` = buyer on both legs (verified in `trade_service._copy_to_counterpart`). A SALE posts in the seller's books and a PURCHASE in the buyer's. A leg whose own side has no active books is not postable. If both sides have books, the pair is intercompany: each leg posts once in its own books to INTERCOMPANY_* accounts, and consolidation eliminates them. | No leg can post twice; no double settlement (each leg's copied payments belong to that leg's entity) |
| AD-04 | Existing `LicenseTradePayment` rows are **linked** (`Payment.trade_payment`, unique) and accounted once against a chosen bank account. New payments and receipts are accounting `Payment` documents. | Link, never recreate |
| AD-05 | **GST: none on trade-linked invoices**. This matches the existing Bill of Supply (HSN 4907) and the absence of tax fields on trades. Standalone bills (expenses, commission, notes) take the GST rate per line, split CGST/SGST or IGST from GSTIN state codes. **TDS: no rates seeded.** `TdsSection` is dated configuration with thresholds (FULL/EXCESS), PAN category and lower-deduction certificates. | Statutory treatment stays configurable. **Open for CA confirmation (policy):** GST on licence sales; which TDS sections apply |
| AD-06 | "Post to books" is an explicit confirm → post action. A trade edited after posting shows as drift (`EXCEPTION`). Re-sync **reverses and re-posts** and never rewrites. Trades or trade payments with posted entries cannot be deleted (`on_delete` guard). Draft links are removed with the trade. | Existing trade APIs unchanged except: deleting a trade with posted accounting now fails (**API behaviour change, flagged**) |
| AD-07 | Roles `ACCOUNTS_VIEWER` / `ACCOUNTS_MANAGER` / `ACCOUNTS_APPROVER` (Django groups, migration 0003). Optional maker-checker per entity. Entity is a book dimension, not an access boundary (OD-04 kept). | Reuses `BaseRolePermission` pattern |
| AD-08 | A default Indian trading chart is seeded per entity on activation (ledgers only). The accountant can rename it or add accounts. | Idempotent; no parties seeded |
| P-1 | Inventory: **periodic method**. Purchases go to P&L under COGS, and closing stock is a journal (Dr Closing Stock / Cr Change in Stock). Nothing unsold is auto-expensed beyond the purchase account. A perpetual licence-cost method needs a CA decision. | Standard Tally-style; no invented costing |
| P-2 | Loan interest uses actual/365 on each day's closing balance, posted monthly, idempotent per period. A repayment accrues to the day before. Accrual stops at maturity or closure. | Configurable rate; compound option |

## Phase status

| Phase | Status | Evidence |
|---|---|---|
| A Audit | Done (`docs/erp-accounting/00–05`) | commit `f950d8c3` |
| B/C Trade + invoice engine | Implemented + Tested | `services/invoices.py`; `tests/test_trade_accounting.py` |
| D Central accounting engine | Implemented + Tested | `services/posting.py`, migration 0002 triggers; `tests/test_posting_engine.py` |
| E Automatic trade accounting (exactly once) | Implemented + Tested (explicit post action, idempotent) | same |
| F Party ledgers & settlement | Implemented + Tested (bill-wise, advances, multi-bill, notes, TDS) | `services/payments.py` |
| G Entity-wise P&L | Implemented + Tested (P&L agrees with ledger) | `selectors/reports.py` |
| H Banking | Implemented + Tested (CSV/XLSX, dedupe, UTR→amount match, split/partial, suspense, reclass, BRS = 0 diff) | `services/banking.py`; `tests/test_banking.py` |
| I Reconciliation workbench | Implemented + Tested (API + UI: upload, auto/manual/split match, unmatch, suspense, BRS) | `api/views_banking.py`, `frontend/src/pages/accounting/Banking.tsx` |
| J Expenses/commission/loans | Implemented + Tested | `services/loans.py`, `services/invoices.py` |
| K Historical migration | Implemented + Tested on the test DB (dry run, execute, reconcile, idempotent). **Not run on any real DB.** | `services/migration.py`, Migration Center UI |
| L/M Reports + consolidation | Implemented + Tested | `selectors/reports.py`, Reports UI |
| N Licence protection | No licence code changed. Full `apps/` suite incl. licence/CIF regression green | see Tests |
| O Accountant workspace (UI) | Implemented + Tested (vitest smoke + money unit tests; tsc + build pass) | `frontend/src/pages/accounting/*` |
| API | Implemented + Tested (permissions, Decimal strings, HTTP workflow) | `apps/accounting/api/*`, `urls.py` |
| P Independent review | 5 high + 8 medium findings **fixed with regression tests** (`tests/test_review_regressions.py`) | see below |

## Independent review (2026-11-17) — outcomes

| Finding | Fix |
|---|---|
| H1 a reversed debit/credit note left its settlement active | `reverse_invoice` deactivates the note's settlements |
| H2 the generic voucher reverse bypassed the document lifecycle | `reverse_manual_voucher`: only MANUAL/BANK_OPENING vouchers; document vouchers are reversed from their document |
| H3 suspense reclassification could over-allocate or settle the wrong direction | Σ allocations ≤ suspense amount; direction + party-ledger checks |
| H4 a contra between own banks could be matched on only one side | matched amount computed per bank account |
| H5 resync kept the stale party/entity/kind | resync moves the bill to the corrected party/entity/kind (only when unsettled) |
| M1 a migration DB error aborted the run | per-record `DatabaseError` → FAILED with reason |
| M2 `trade_ids` did not scope payments | payments filtered by their trade |
| M3 identical same-day loan repayments merged | per-loan event sequence |
| M4 as-of ageing/BRS used later settlements/matches | as-of filters |
| M5 a reversed payment left its statement line MATCHED | line status refreshed |
| M6 cash flow pro-rata was inexact | exact direct method (each counter-line contributes −its net) |
| M7 TDS threshold fixed at draft time | TDS recomputed at posting under the invoice lock |
| M8 resync compared settled vs gross | compares vs the recomputed net (rolls back otherwise) |
| Low | zero-weight allocation → 400; period row lock vs posting race; reversal in a locked period → today; dashboard overdue = everything past due |
| Open (low) | resolved suspense can't be re-opened; no guard against booking customer TDS both on the bill and on the receipt; per-user entity scoping (any accounting role sees all entities, consistent with OD-04) |

## Tests (2026-11-17, local Postgres 18, isolated test DBs)

- Baseline before changes: `apps/trade apps/accounts` 87 passed, 1 xfailed.
- Full backend after the engine/API/UI commits: `pytest apps` **3065 passed, 1 xfailed** (incl. all licence/CIF suites);
  `pytest tests` **246 passed**.
- After the review fixes: `apps/accounting` **69 passed**, `tests/architecture` **9 passed**; flake8, ruff, `makemigrations --check`
  clean.
- Frontend: `vitest run` all suites pass (726 + 2 new accounting tests); `tsc --noEmit` clean; `eslint` 0 errors (3 fast-refresh
  warnings); `vite build` OK. Playwright not run (no live backend/browser session in this job).

## Known limits / approval blockers

- PDF statement import is not supported (refused with guidance). CSV and XLSX are supported.
- **Policy (CA):** GST treatment of licence trades (currently none, matching the Bill of Supply); which TDS sections and rates apply;
  perpetual vs periodic inventory costing.
- **Approval:** executing the historical migration on production (rehearse on the sanitised snapshot OD-17 first); merging into
  `feature/v5` / pushing; changed trade DELETE behaviour for trades with posted accounting (now refused with 400).
- Navigation: one "Accounting" group was added to `TopNav.tsx`. The nav-redesign session must carry it into `navConfig.ts`.

## Next exact action

Owner: confirm the policy items above, then approve (a) cherry-picking this branch into `feature/v5` and (b) a migration dry run
on the sanitised snapshot. Engineering next: Playwright e2e for the purchase → bank reconciliation flow against a dev server;
resolve the open low-severity items.

## Integration into feature/v5 (2026-11-17)

Done. All five commits plus the follow-ups are on `feature/v5`. Report, tests and remaining decisions: `docs/erp-accounting/07-integration-report.md`.

---

# Workstream: BOE ERP modernization

Rules for every workstream in this file: `.claude/rules/autonomous-execution.md`. Each workstream keeps one
`CHECKPOINT:<name>` block below; `.claude/hooks/session_start.sh` prints every such block at session start.
The 2026-08-10 `docs/AUTONOMOUS_EXECUTION_STATUS.md` is a stale snapshot kept for history.

<!-- CHECKPOINT:accounting:BEGIN -->
**Accounting — last verified checkpoint (2026-11-17, second consolidation pass)**
- On `feature/v5`: engine, API, workspace and review fixes (`706af329` … `43131b80`), UI/navigation `644f800f`,
  trades ordering `f0344260`, t2f audit `f47b6337`, docs `a8073a21`. Second pass: T1–T4 pricing `89a2e030`
  (migration `trade/0012`), A-1 + M2M `7fad3583`, audit docs `6777aee4`, config `615c750e`, Tally status doc.
- Tally ERP: `docs/tally-erp/INTEGRATION_STATUS.md`. The in-app engine is the Tally replacement; there is NO Tally
  connector (DEFERRED). System of record and cut-over (D6/AD-02) are BLOCKED on the owner/CA.
- Inventory: `docs/erp-accounting/08-completion-inventory.md`. Report: `07-integration-report.md` §9.
- **No tests were run for either consolidation pass.** The last verified run is the UI round: vitest 817, Playwright 10/10.
- Next: run backend + frontend gates once on `feature/v5` (includes `trade/0012` on a local test DB). Then the deferred
  items: report exports, opening-balance import, accrual beat job, DataTable/sort, trade-screen accounting badge.
- IN PROGRESS, uncommitted in the shared checkout: A-2 (not approved) and the overview-transactions endpoint (unapproved,
  unwired). Backup: `~/lm_backups/wip-main-checkout-2026-11-17-consolidation/`.
- Blocked on CA: GST on licence trades, TDS sections/rates, inventory costing. Production historical posting needs approval.
- Left alone: ERP OD-program code (`feature/erp-implementation`), `feature/v5-throttle-retry`, other worktrees'
  uncommitted WIP. Local DB `test_lm_upgrade_9b79` is kept (owner).
<!-- CHECKPOINT:accounting:END -->

<!-- CHECKPOINT:accounting-frontend:BEGIN -->
**Accounting frontend round — TESTED (2026-11-17; licence data-bearing e2e fixed; 1 P3 open)** · details `docs/erp-accounting/09-accounting-frontend-implementation.md`
- Workspace IA (`pages/accounting/sections.ts`): Dashboard · Masters · Transactions · Ledgers · Banking · Expenses &
  Income · Reports · Entity-wise · Setup; sidebar mirrors it (`navConfig.ts` + test). Date range inside the FY.
- New screens: Chart of Accounts, Account Groups, Parties (+detail), Customer/Supplier ledgers, typed voucher books,
  draft edit, Bank Transactions / Unmatched / Reconciliation, Party Outstanding, Voucher Register, register/:kind,
  Entity-wise summary; dashboard advances + recent vouchers + activity.
- Backend (additive): `PATCH vouchers/<id>/` (manual drafts), `GET parties/summary/`, dashboard `advances_*`,
  statement search on reference. Tests written, not run (`test_frontend_support_api.py`).
- Checks run: `tsc --noEmit` exit 0; ESLint on changed files 0 errors / 6 warnings; `py_compile` OK. Nothing else.
- Next: coordinated testing phase (backend accounting tests + architecture, vitest, lint, build, e2e incl. 19 new routes).
- **Nav visibility fix (2026-11-17, later) — VERIFIED (focused):** root cause of "Accounting missing from the top nav" =
  the menu/route are gated by `ACCOUNTS_VIEWER/MANAGER/APPROVER`, but `ROLE_CODES` (`available-roles`, which feeds
  the user form + Settings) omitted them, so only superusers could ever see Accounting. Fix: roles added to
  `ROLE_CODES`; Accounting entries added to the Ctrl-K palette. Tests: `apps/accounts/tests` 21 passed (exit 0,
  `TEST_DB_NAME=test_lmanagement_acctnav`); vitest CommandPalette + navConfig 20/20 (exit 0); `tsc` exit 0; ESLint
  exit 0. Owner action: assign an `ACCOUNTS_*` role to each accounting user (Users & Roles). Full gates not run.
- **Testing phase (2026-11-17, evening) — accounting TESTED.** Fix `3e7cfed5`: `parties/summary/` 500 (`period_from`
  not imported) + BOE list query-budget repin (cb2abf5c adds a flat +3; caps 20/50 → 23/53).
  - Frontend gate (lint, typecheck, vitest **853/853**, build): exit 0.
  - Backend gate (on 7b106d8f, `TEST_DB_NAME=test_lmanagement_b5gate`): check, migrations check, `tests/`, ruff PASS;
    app-level 3500 passed / 3 failed, flake8 1 F821 → all 3 caused by the two issues fixed in `3e7cfed5`. After the fix:
    flake8 exit 0; `apps/accounting` + query-budget file 107 passed; c914288b (peer) tests 3 + CommandPalette 5 passed.
    Full app-level suite not re-run (only those files changed).
  - Real-backend accounting e2e (`seed_accounting_e2e`, isolated DB, backend :8011): **10/10 passed**, 0 HTTP 500s
    (47 routes, trade→books→receipt→statement→reconciliation, reports drill-down, viewer/non-accounting permissions,
    breadcrumbs, desktop/tablet/mobile overflow). Before the fix: 1 failed (4× 500 on parties/summary).
  - Default Playwright suite: 103 passed / 52 failed / 19 skipped. 51 = legacy `responsive.spec.ts` (hardcodes
    `localhost:5175`, unchanged since 2026-09-25; not in CI) — env, not a regression. 1 = item-pivot (needs harness).
  - Licence data-bearing e2e (failing at HEAD and c33f6a1a) → **TESTED after `69fe9b9b`**: root cause = stale seed,
    not product code (CIF rule intact, diagnosed + bisected): since `0da86766` the purchase line had `cif_fc=0` (balance
    0.00) and no licence had a `purchase_status`; queue fixture assumed a 10/page queue (25/page since `128417fd`);
    pivot spec re-toggled the norm off. Also harness cache isolation (`CACHE_KEY_PREFIX`, opt-in, default ""). Result:
    `data-bearing.real` **5/5 passed**, 0 HTTP 500s; seed command + architecture tests 12 passed; `manage.py check` OK.
  - **FAILED (P3, open):** `item-pivot.sticky` — sticky tier misaligned 3.375px vs 2px tolerance (spec line 44). Real
    layout check, tolerance not loosened. Not investigated.
  - Not fixed (env): legacy `responsive.spec.ts` (hardcoded :5175, not in CI) — needs rewrite or removal (owner call).
- Next: P3 pivot sticky alignment; then deferred items (report exports, opening-balance import, accrual beat job,
  DataTable/sort, trade-screen accounting badge).
<!-- CHECKPOINT:accounting-frontend:END -->

<!-- CHECKPOINT:planning-workspace:BEGIN -->
**/planning SION workspace — licence-style accordion + inline tabs — TESTED (2026-11-18)**
- Norm list = compact accordion rows (one open, `?sion=` push → refresh/back/forward); config-driven tabs Overview ·
  Rules · Split Configuration · Product Mapping · Validation · Version History (+ Simulation when a preview exists).
- **API (additive, read-only, LicensePermission):** `GET sion-planning-rules/norm-summary/`,
  `GET sion-planning-rules/norm-configuration/?sion=` (service `license/services/sion_planning_workspace.py`); rule
  serializer gains read-only `stable_key`. No engine/calculation change; E126 split read from registry + entitlement profile.
- Tests: new backend 6 passed + planning rule suites 61 passed; frontend gate exit 0 (vitest 971/971, lint, typecheck,
  build); Playwright `planning-workspace.visual.spec.ts` 7/7 (mocked API, real local data via `LM_PLANNING_FIXTURE`).
  Backend gate: tests/ 246 + apps 3672 passed, 1 xfailed; **ruff F401 FAIL pre-existing** in
  `accounting/selectors/licence_bank_ledger.py` (unused `Q`, commit 44911fd3) — not touched.
- Local data note: E126/A3627 are inactive with no DB rules locally; shown from the code registry (read-only).
<!-- CHECKPOINT:planning-workspace:END -->

<!-- CHECKPOINT:allotments-workspace:BEGIN -->
**/allotments — licence-style rows + inline workspace + allotted-licence management — TESTED (2026-11-18)**
- Compact register toolbar (filters closed by default), single-expand rows, three-stage summary (allotment →
  allocated to licences → BOE). Tabs: Overview · Allotted Licences · Allocation · Allocate Licence (existing
  allocation page embedded) · BOE · Documents · Edit (inline MasterForm) · History.
- Allocation/release reuse `allotment-actions/allocate-items` + `delete-item` (no new model). Per-licence outstanding
  + status from `licenses/<id>/overview-allotments/` (same records as the licence workspace).
- **API (additive, read-only):** allotment `balanced_value` (= allocate-items remaining-CIF ceiling);
  `bill-of-entries/?allotment=<id>` (BOE permission); `masters/activity-logs/?endpoint_prefix=` (user managers).
  Display fix: FC values (`required_value`/`allotted_value`) now shown as USD (were labelled ₹).
- Tests: backend gate tests/ 246 + apps 3678 passed, 1 xfailed (ruff F401 pre-existing, unrelated); frontend gate exit 0
  (vitest 972/972); Playwright `allotments-workspace.visual.spec.ts` 5/5 (real local data via `LM_ALLOTMENT_FIXTURE`).
  cif-balance-auditor: APPROVE, no business-rule change. No live allocation writes were made on the dev DB.
<!-- CHECKPOINT:allotments-workspace:END -->

<!-- CHECKPOINT:item-pivot-intelligence:BEGIN -->
**Item Pivot — utilization intelligence + canonical licence figures — TESTED (2026-11-18)**
- Owner decisions: docs/decisions/2026-11-18-planning-cif-budget-e126-split-item-pivot.md (canonical engine;
  ItemNameModel × SION identity). Audit + implementation notes: docs/reports/item-pivot-audit-2026-11-18.md.
- **BUSINESS-RULE / API (additive):** classic pivot licence rows now canonical (signed balance, `is_over_utilised`,
  billed, allocation netting; summary final balance signed). New read-only `item-pivot/intelligence/` and
  `item-pivot/recommendations/` (ReportPermission, Excel). UI: Intelligence (default) | Classic pivot; four views.
- Tests: backend gate tests/ 246 + apps 3714 passed, 1 xfailed (ruff F401 pre-existing, unrelated); frontend gate
  exit 0 (vitest 978/978); Playwright `item-pivot-intelligence.visual.spec.ts` (real E5/E126 dumps + built-in) pass.
  cif-balance-auditor findings addressed (item basis labelled; other-adjustments from engine maps; overdrawn signed).
- Next: AI-assisted product matching (owner: deterministic matcher + pluggable AI; approval links import items to
  the master item — affects Auto Plan classification; approver LICENSE_MANAGER).
- **2026-11-20 — Total Summary ↔ detail, attribution, NOT ATTRIBUTED — VERIFIED (uncommitted, feature/v5).** Details +
  open owner decisions D1–D6: docs/decisions/2026-11-20-item-pivot-attribution-open-decisions.md. No business-rule change
  (licence CIF canonical). Fixes this session: TARGET MISSING summary rows carry `source_records` + provenance; Opus F1
  (split plan with NULL Item Name took rows mapped to another target); F3 rounding tolerance in `summary_check`.
  Evidence: backend gate exit 0 (tests/ 246; apps 4014 passed, 1 xfailed; ruff clean) `/private/tmp/gate_backend_pivot7.log`;
  frontend gate exit 0 (`gate_frontend_pivot2.log`); Playwright sticky 1/1 (`pw_pivot_harness4.log`); focused 45 passed.
  Real data (read-only) E1 active: 3 + 63 + 14 = 80 licences, 21 products, Total = Σ groups on 9 metrics, Excel = screen 0 diffs;
  all norms reconcile per licence. Opus cif-balance-auditor: APPROVED; /review-diff 5 reviewers: no blocking.
  Next: owner decisions D1–D6 + review follow-ups (decision doc); commit when the owner asks.
<!-- CHECKPOINT:item-pivot-intelligence:END -->

<!-- CHECKPOINT:import-item-name-override:BEGIN -->
**Licence Detail → Import Items: editable Item Name (row override) — VERIFIED (2026-11-20, uncommitted, feature/v5)**
- Owner decisions + design: docs/decisions/2026-11-20-import-item-name-row-override.md (row override; one Item Name per row;
  LICENSE_MANAGER writes). SCHEMA: migration `license/0066_import_item_name_override` (new table + MappingChange kind choice;
  additive; NOT yet applied to the local dev DB — `migrate` needs owner approval). No business-rule change.
- Overrides respected by: description mapping save / bulk / reapply / auto_apply / apply_for_licence, licence form,
  `PATCH license-items/:id/` (400), matcher decide + undo. Unguarded by design: consolidation, admin commands, RULE_AUTO_LINK (off).
- Evidence: backend gate exit 0 (apps 4027 passed, 1 xfailed) `/private/tmp/gate_backend_ovr2.log`; frontend gate exit 0
  (vitest 1028/1028, lint, typecheck, build) `/private/tmp/gate_frontend_ovr4.log`; override suite 13 passed.
  Reviews: cif-balance-auditor (Opus) APPROVED; code-reviewer APPROVE; security-auditor no Critical/High; findings fixed.
- Next: owner approves `migrate` on the local dev DB → browser check; commit when the owner asks.
<!-- CHECKPOINT:import-item-name-override:END -->

<!-- CHECKPOINT:item-report-planning-status:BEGIN -->
**Item Report — all items by default + Planning Status filter — FOCUSED-VERIFIED (2026-11-20, uncommitted, feature/v5)**
- Owner decision: Planned = valid plan (active, not deleted / cancelled) whose line is on the item OR lists it in
  `allocation_provenance.source_item_ids` (own licence only; Item Pivot `_plan_source_ids`). Real data: 3,233 = 723 + 2,510.
- API (additive): `reports/item-report/?planning_status=all|planned|unplanned` (400 otherwise); rows `is_planned`; response
  `planning_status`, `planning_counts`. Excel honours the filter. Planned Report unchanged (param never sent; query gate kept).
- UI: report loads without an item-name / search query; Planning Status select (counts) above the report; status empty states.
- Tests: backend item report 19 passed (exit 0); vitest src/pages/reports 104 passed (exit 0); eslint + ruff + tsc exit 0.
- Next: full backend + frontend gates in the same integration run as the Description + HSN approval work (in progress).
<!-- CHECKPOINT:item-report-planning-status:END -->

<!-- CHECKPOINT:import-item-mapping-approval:BEGIN -->
**Global Description + HSN import-item mapping approval — REVIEWED, gates pending (2026-11-20, uncommitted, feature/v5)**
- Owner decisions: docs/decisions/2026-11-20-import-item-name-row-override.md (Amendment): strict key + trimmed HSN ("no HSN"
  own key); precedence row override → approval (USER_APPROVED / USER_APPROVED_CLEAR) → description mapping → automatic writers.
- SCHEMA: `license/0066` (override) is ALREADY APPLIED on local `lmanagement` (2026-11-20 04:40 UTC, not by this session;
  table empty); `license/0067` (approval + version tables) NOT applied — needs owner approval.
- Reviews: cif-balance-auditor (Opus) APPROVED after fixes B1/B2 (consolidation vs overrides / later decisions) + N1–N4;
  code review contract mismatches fixed (preview item names, history `time`, mapping invalidation); security no Critical/High
  (record cap MAX_RECORDS=5000). Tests: approval 37 + override 13 passed; apps/license 2559 passed (2 item-report Excel
  failures belong to the in-progress Item Report alignment).
- FOLLOW-UP (pre-existing, accepted by Opus): lock-order cycle `apply_for_licence`/`auto_apply` (records → mapping) vs
  `save_for_key` (mapping → records) — a deadlock rolls one transaction back; on-commit hooks only log; drift repair heals.
  Also N6 qty sums in matching groups, N7 licence form ignores edits silently, N8 PROTECT blocks Item Name deletion.
- Next: full gates with the Item Report alignment; owner approves `migrate` 0067; browser verification.
<!-- CHECKPOINT:import-item-mapping-approval:END -->


<!-- CHECKPOINT:accounting-banking-proposals:BEGIN -->
**Accounting banking — statement import + invoice proposals — TESTED (2026-11-17)** (session license-manager-b5)
- Owner decisions (2026-11-17, this session): proposals are **propose → approver confirms** (nothing auto-posts);
  allocation **oldest bills first**, excess = on-account advance; **learn narration → party aliases**.
- `05c62ad2` importer: header scan 25→60 rows, `Withdrawl Amt` alias, one-sided debit/credit mapping rejected.
- `d4320df6` + `5ba25fff` backend: `services/bank_proposals.py` (confirm → `payments.record_payment` + BankMatch
  `PROPOSAL`); guards: UTR book candidate, used UTR, unaccounted Trade payment, own account. API: `bank-accounts/<id>/
  proposals/` (+`confirm/`, approver), `statement-lines/<id>/proposal/?party_id=`, `narration-aliases/` (delete approver,
  audited). **SCHEMA (additive):** `accounting/0005_narration_alias` — applied to local `lmanagement` only.
- `3d96d090` UI: `/accounting/banking/proposals` (Invoice Proposals) + nav; read-only for viewers.
- Tests: backend `apps/accounting` + architecture **116 passed**; flake8 0; makemigrations --check clean; frontend gate
  exit 0 (**vitest 859/859**, lint, typecheck, build); real accounting e2e **10/10**, 0 HTTP 500s.
- Local data (dev DB only): LABDHI bank `BANK 400000070225` (id 2) created; `2025.xlsx` imported (318 lines, reconciles
  to closing ₹10,73,152.07). A second import `2026.xlsx` (341 lines) was added to the same account by someone else.
  Read-only proposal run on 659 lines: high 232 · medium 30 · low 13 · none 384; 11 queries. **Nothing confirmed.**
- `98b74efc` + `47866635` Record payment / receipt: tick invoices (settle in full), **Against invoices / On account** toggle,
  **Pick bank transaction** (party-ranked unmatched lines; `POST payments/` + optional `statement_line_id` posts and
  matches once, partial allowed). Tests: backend 120 passed; vitest 863 + Payments 4; typecheck/lint/build pass; real
  accounting e2e 10/10, 0 HTTP 500s.
- Later (same day, owner requests): saves on pick, no select/confirm (`10474eaa`); 10 s Undo via reversal (`5a4a81ab`,
  `ef2c1330`); **BU bulk-upload split** — one line → one payment per supplier, all matched to the line, all-or-none,
  undo reverses all (`946f486a`, `9fbb10ea`; no schema change). Tests: backend 126 passed; vitest 867; frontend gate
  exit 0; accounting e2e 10/10. Final integrated backend gate: run by session "accounting nav integration".
- Open: bank name/IFSC for account id 2 (owner); no e2e that confirms a proposal on seeded data yet.
- Next: owner reviews proposals in the UI and confirms; add an e2e confirm flow to `seed_accounting_e2e`.
<!-- CHECKPOINT:accounting-banking-proposals:END -->

<!-- CHECKPOINT:boe:BEGIN -->
**BOE — last verified checkpoint (2026-11-17, integration sweep)**
- Branch `feature/v5` (local only; 17 commits ahead of origin, 0 behind; push needs owner approval).
- All completed BOE work is integrated: `3ece31f0` (iteration 1), `f202cedb` (Phase A, D1–D15), `d47041f5` (autonomous
  workflow), `9f012089` (Phase B), `48e7207b` (Licence + BOE UI), `66feb25f` (tracker), `cb2abf5c` (authoritative
  `invoice_status`). Integration sweep (owner request): branches/worktrees checked by patch equivalence; no further
  completed BOE work found. **No tests were run for the sweep.**
- Preserved, NOT integrated (in progress / other owners / stale base): `lm-impl-boe-perf` and
  `license-manager-implementation` uncommitted BOE perf edits (2026-11-16, old `bill_of_entry/serializers.py` paths, now
  shims); `T-022` untracked `pages/boe-workspace/` prototype (superseded); `boe-erp` worktree deferred perf + low-item
  WIP (stopped, untested) — backup patch `~/lm_backups/boe-erp-wip-deferred-perf-2026-11-17.patch`.
- Non-BOE branches with unapplied commits (other workstreams, left alone): `feature/version5`, `orch/T-*`,
  `feature/erp-*` (OD track incl. protected balance code), `master` (session log), `fix/trades-list-ordering`,
  `feature/v5-throttle-retry`, `docs/t2f-lifecycle-audit`, `worktree-agent-*`, `docs/erp-accounting-audit`
  (accounting UI already integrated under a different hash).
- Deferred: (1) BOE list perf — ~818 queries / 3.3 s per 100 rows from per-row available-CIF (protected balance code;
  separate authorization); (2) Invoice Status filter single-select vs multi-value API; (3) nginx `nosniff` ops reload.
- Uncommitted by design: root `CLAUDE.md` §7 pointer (file also holds another session's edits).
<!-- CHECKPOINT:boe:END -->

| Date | BOE milestone | Commit | Evidence |
|---|---|---|---|
| 2026-11-17 | Iteration 1 | `3ece31f0` | BE 3152 passed/1 pre-existing xfail; FE 807/807; Playwright 29/29 mocked |
| 2026-11-17 | Authoritative invoice_status | `cb2abf5c` | backend suite 552 passed; FE 836/836; Playwright 16/16 mocked; live read-only API check 1044 BOEs |
| 2026-11-17 | Integration sweep (no tests run) | this commit | patch-equivalence check of all branches/worktrees |
| 2026-11-17 | Licence + BOE UI modernization | `48e7207b` | FE 833/833 + typecheck + lint + build; Playwright 38/38 mocked |
| 2026-11-17 | Phase B | `9f012089` | BE gate exit 0, 3395 passed/1 pre-existing xfail; FE 836/836; Playwright 21/21 mocked |
| 2026-11-17 | Iteration 2 Phase A (D1–D15) | `f202cedb` | BE gate exit 0, 3339 passed/1 pre-existing xfail; FE 814/814; Playwright 29/29 mocked; 1044 local BOEs echo-validated, 0 false 400s |

Detail: `docs/erp-architecture/boe-modernization-progress.md`, `docs/boe-modernization/owner-decisions.md`,
`docs/erp-architecture/claude-usage-log.md`.

<!-- CHECKPOINT:generic-erp:BEGIN -->
**Generic ERP + Masters workspace — TESTED (2026-11-17, session "license manager erp modernization")** · hub `docs/erp-architecture/GENERIC_ERP_ARCHITECTURE.md`, results `docs/erp-architecture/TEST_AND_QA_REPORT.md`
- Generic layer = existing `MasterViewSet.create_viewset` + metadata-driven `MasterList`/`MasterForm` (DR-GEN-1); no second framework.
- Backend gate on `b099789c`: app-level 3546 passed / 1 xfailed; `tests/` 245 passed + 1 env failure (no `frontend/dist`; 17/17 after build).
- `31061856` P3 item-pivot sticky: spec assertion wrong (tiers differ in height, abut exactly); real backend 1 passed. **Closes the P3.**
- `331b9520` Masters workspace: `/masters` hub (category nav, live counts, search), 5 API-only masters now in the UI, code-keyed
  record URLs, permission-aware card actions, list refresh after save. **API CONTRACT (additive):** slash-coded notification
  numbers (9/10 local codes) were 404 on detail/edit/delete — now resolve. Tests: backend 38 passed; vitest 127 passed;
  frontend gate lint/typecheck/build PASS; real-backend Playwright 4/4. Independent review: approve-with-nits, nits fixed.
- No business-rule change (no CIF/balance/BOE/accounting code touched). Not pushed.
- Blocked on owner (B1): Customer/Supplier/Country/Currency/Category/UoM/Bank masters have no models — not invented.
- Masters on the licence UI standard (2026-11-17, later): registered masters use the licence register toolbar
  (`COMPACT_REGISTER`), licence-style rows (`GenericMasterCards` → `ActionMenu`/`StatusBadge`), and a generic record page
  `/masters/:entity/:id` (`ModuleWorkspace`; Details + audit timestamps; History = real `ActivityLog` writes, USER_MANAGER).
  **API CONTRACT (additive):** `activity-logs/?changes_only=1&endpoint=…`. Tests: backend 21 passed; frontend gate exit 0
  (vitest 895/895 → 99/99 masters after review fixes); real-backend masters 4/4; licence data-bearing 6/6 (+1 live-only skip).
  Review (Sonnet): approve-with-nits; fixed 404 flash after delete + DRF error messages. Endpoint index deferred (B8, 31 ms).
- No business-rule change. Not pushed. `feature/v5` still at `b099789c` — land with `git merge --ff-only` (owner).
- Generic bulk actions (2026-11-18): `POST masters/<entity>/bulk/` (`core/services/master_bulk.py`), per-record
  transaction + audit, MDS-outage stop; UI select page/rows → activate/deactivate/delete with per-record results.
  Off for domain viewsets and CIF/planning masters (B9). **API CONTRACT (additive).** Tests: backend 60 + architecture 39;
  backend app-level 3572 passed, 1 xfailed (exit 0); tests/ 246 passed after the services move; frontend gate exit 0 (903/903); real-backend masters 5/5.
- Master rows rebuilt on the licence register anatomy (2026-11-18): `masterColumns.ts` per master, one header row
  (select-all + labels), expandable rows, IEC-led Companies. Frontend gate exit 0 (910/910); real-backend masters 5/5;
  licence regression 6/6. The user's dev server (main checkout) still runs `b099789c`: land with ff-merge to see it.
- One generic template for all 8 masters (2026-11-18, session "generic master template consolidation"): SION Classes
  moved off the legacy `AccordionTable` onto `GenericMasterCards`; child norms come from config only
  (`masterColumns.ts` `nested`: export/import items, notes, conditions → compact tables in the expanded row). Also landed
  the earlier WIP: Masters menu two-column stacking, record title = list identifier, exchange-rate row widths.
  One parameterized spec `e2e/masters-seven-pages.real.spec.ts` covers all 8 (now incl. SION nested expansion).
  Tests: vitest masters 115/115, nav/licence/routes 64/64; tsc exit 0; ESLint exit 0; build exit 0; real-backend
  eight-master spec 10/10 (exit 0); masters-workspace 6/6 (exit 0). Run the two specs in **separate** harness runs —
  together they trip the API throttle (429 on `auth/me` → sign-out). No backend change; no business-rule change. Not pushed.
- Transfer Letter DOCX viewer + generic record tabs/accordion (2026-11-18) `b06133f7`. **NEW DEPENDENCY** `docx-preview@0.4.1`.
- One page per master — records open and edit inline (2026-11-18): no standalone master detail or edit screens.
  `/masters/:entity/:id?` → `MasterList` (one route, no remount) with that record expanded in its row
  (`MasterRecordPanel` via License's `DetailTabs`): Overview · Details (accordion) · Edit (generic `MasterForm`,
  `embedded`; save/cancel in place; writers only) · Documents (files + DOCX preview) · Related records · History.
  `/masters/:entity/:id/edit` → same list, record on Edit (URL normalised). `?tab=` is reserved (never a list filter).
  Off-page records show pinned above the list. Row delete now surfaces DRF list/field refusals (`apiErrorMessage`).
  Tests: frontend gate exit 0 (lint, typecheck, 924/924 vitest, build); real-backend masters-detail 4/4,
  eight-master 10/10, masters-workspace 6/6 (each exit 0, separate runs). No backend change. Not pushed.
  Open: `/masters/:entity/create` is still a page; editing a code-keyed master's code leaves the open URL on the old code.
- **ERP workspace modernization (2026-11-18)** — five workspaces on the Licence register pattern:
  - P1 Licence Edit `b2175d44`: Edit tab inside the expanded licence (embedded `MasterForm`, LICENSE_MANAGER only;
    menu Edit opens it). Real-backend `licence-edit` 1/1 (validation error in place, cancel, save persisted, list kept, audited).
  - P2 shared toolbar `5b6a9172`: `WorkspaceToolbar`/`WorkspaceTitle`; `AdvancedFilter` + `MasterList` render through it (DOM same).
  - P3–P6 (this commit): Ledger Upload (toolbar, format guide from real limits, inline rejection, progress, per-category
    results — only categories the API returns), Licence Ledger (one toolbar, filters collapsed, secondary actions in a menu,
    chips, shared states; no request/calculation change), Planning (toolbar, filters collapsed, duplicate actions → one menu),
    Incentive Licences (compact toolbar + generic rows + inline record Overview/Details/Edit/History; `/incentive-licenses/:id`
    and `/:id/edit` open inline; old card table removed). Test seed creates LICENSE_VIEWER / INCENTIVE_LICENSE_VIEWER groups.
  - Evidence: frontend gate exit 0 (934/934); `workspaces.real` 6/6 incl. viewer denied (no Edit, API 403, /403 route);
    visual: all titles at the Licence toolbar row (y≈93 @1440, was 129), no overflow @1440/390. No financial code touched.
  - Regression: licence-edit 1/1, masters-detail 4/4, eight-master 10/10, masters-workspace 6/6, licence data-bearing 5/5,
    visual 1/1 (all exit 0); backend financial/ledger/incentive 203/203 (balance calculator, CIF single source, canonical
    ledger, BOE/allotment CIF attribution, ledger exports/statement); seed + architecture 12/12. Global mobile 44px
    touch-target rule no longer distorts Radix switches/checkboxes (index.css).
  - One-page Licence Ledger (2026-11-18): Category → Company accordion → SION accordion → licence row → inline
    `LedgerLicenceWorkspace` (Overview / Ledger = former detail page via embedded `LicenseLedgerDetail`; BOE & Allotments,
    Invoices, History = licence register tabs; Documents = ledger PDF/Excel/customs PDF + licence copy; Edit = embedded form).
    `/license-ledger/:licenseId?/:itemId?` is the one route (old detail URLs open the licence inline; off-filter → pinned).
    Real record 2619/881 (0311054050, company LABDHI GLOBAL LLP) verified read-only via `ledger_detail` (200, 3 txns,
    current balance 137,653.62 USD). Tests: gate exit 0 (935/935); e2e one-page 1/1, workspaces 6/6, visual 1/1. No backend change.
  - Payment ledgers `7e53e3cc` + bank details `44911fd3` (2026-11-18): read-only APIs `licenses/<id>/overview-payment-ledgers/`
    (LicensePermission) and `accounting/licence-bank-ledger/<id>/` (AccountingPermission; structural links only — settlements /
    trade-payment link; `trades` = per-invoice posted bank settlement, bank side from the statement line). Backend 170 passed.
  - NO TABS (2026-11-18): the expanded licence is one continuous workspace — header, cards, company-wise table with inline bank
    details, Purchase invoices, Sale invoices, Bank payment ledger (accounting roles), BOE & Allotments (expandable),
    Documents & licence copy actions (+ inline Edit for writers), Ownership History (expandable). Gate exit 0 (951/951);
    e2e one-page 1/1 (asserts zero tabs), payment ledgers 3/3; screenshot confirms the tab bar is gone.
  - SUPERSEDED same day by the owner (explicit choice: persistent header + 8 tabs, single owner per datum): permanent licence
    header + 4 licence-level cards; tabs Ledger (company-wise transactions + reference links only) / Purchase Invoices / Sale
    Invoices (invoice-level totals) / Bank Payment Ledger (licence-linked bank totals; each bank txn once) / BOE & Allotments /
    Documents / Ownership History / Edit. Cross-references switch tab and focus the record (invoice no. / UTR). The separate
    bank-movement block and inline bank rows were removed (duplicates). Gate exit 0 (950/950); e2e one-page 1/1, payment 3/3.
- Next: apply the licence register pattern to the next module (owner-agnostic, non-financial lists first);
  owner decisions B1, B8, B9.
- LICENCE LEDGER FOUR TABS (2026-11-18, owner request): the expanded licence workspace now shows exactly Ledger · Purchase Invoices ·
  Sale Invoices · Bank Payment Ledger. BOE & Allotments, Documents, Ownership History and Edit were removed from the workspace
  presentation only (components/endpoints untouched). Ledger PDF / Excel / Customs PDF remain on the page toolbar and licence row.
  Verified: vitest 27/27 (licence-ledger files); full frontend gate exit 0 (950/950 unit, lint, typecheck, build); real-backend
  `licence-ledger-onepage` 1/1 (exit 0, fresh test DB). Screenshot confirms four tabs. Committed locally, not pushed.
<!-- CHECKPOINT:generic-erp:END -->

<!-- CHECKPOINT:e126-entitlement:BEGIN -->
**E126 Vegetable Oil entitlement planning — VERIFIED (2026-11-18, session backend-9b)**
- Generic read-only planner: `services/entitlement_planning.py` (pure Decimal) + `entitlement_planning_service.py` (DB adapter;
  rules/percentage rows, `get_debit_rows`, `get_allotment_rows`, `calculate_credit`, `get_balance_cif`) + data profile
  `sion_planner_config/entitlement_profiles.py` (E126: Sunflower+Olive → OLIVE OIL, PKO separate, refs `E126:ACTION:002:SPLIT`).
  `GET /api/entitlement-plan/?license_number=&sion=[&export=xlsx]` (LicensePermission). UI: `/planning?license=…&sion=E126&view=simulation`.
- Auto Plan: `planning_usage_reconciliation` split-child theoretical = planned + provenance `actual_target_quantity`
  (SPLIT_BY_PERCENT only; everything else unchanged). Reviewed by cif-balance-auditor (APPROVE).
- Owner-approved LOCAL DB data change: 25 BOE + 2 allotment explicit targets for 3411008089 (`apply_entitlement_targets`,
  audited in ActivityLog), BOE 5051922 ↔ allotment 10106 linked (ReconciliationLog LINK); licence re-planned (request 19607).
  Backup: `~/lm_backups/lic2510-before-entitlement-targets-2026-11-18.json`. Production needs the same command run separately.
- Result 3411008089: PKO remaining 14,039.13 kg / 25,270.43; OLIVE OIL 1,69,077.49 kg; both PARTIALLY UTILIZED.
- Evidence: backend gate exit 1 only for pre-existing ruff F401 in `accounting/selectors/licence_bank_ledger.py` (44911fd3);
  app-level 3654 passed/1 xfailed, tests/ 246 passed; planning regression on final code 1283 passed; new tests 66 passed;
  frontend gate: lint/unit (956)/build PASS, typecheck fixed → exit 0; planning vitest 38 passed. Live browser spec
  `e2e/e126-entitlement.live.spec.ts` written; NOT RUN (no saved auth state).
- Open: Auto Plan Olive CIF 8,77,628.98 vs residual 8,80,668.89 (planner reserves PKO at rate; 3,046.18 not re-flowed) — owner decision.
<!-- CHECKPOINT:e126-entitlement:END -->

<!-- CHECKPOINT:reports-menu-audit:BEGIN -->
**Reports menu audit — VERIFIED (2026-11-20, uncommitted, not pushed)**
- No entries removed: all 12 Reports / Licence status / SION entries are distinct (route + backend endpoint inspected).
- Fixed: Expiring/Active export called `license/reports/…` (Django 404) → `reports/…`; License Downloads menu/palette
  entry now gated by its route's `LEDGER_READ_ROLES` (REPORT_VIEWER saw it and got 403); SION page shows the group of
  its own norm. URL filters via new `hooks/useUrlFilters.ts`: `?days` (Expiring/Active), `?status&days` (Download
  License), `?is_expired&is_null` (SION); defaults written with replace, no double fetch.
- Tests: frontend gate exit 0 (lint, typecheck, vitest 147 files/1057, build); `e2e/reports-menu.spec.ts` 11/11 exit 0.
  `e2e/navigation.spec.ts` + `reports-menu.spec.ts` 19/19 exit 0 (after d3's `items?.length` null-guard, 2026-11-20).
- Item Report ↔ Item Pivot alignment: handed to license-manager-d3 (owner of that WIP); D1–D4 owner decisions in
  docs/decisions/2026-11-20-item-pivot-attribution-owner-decisions-d1-d4.md; d3 re-confirming D1–D3 with the owner.
- Next: owner review + commit authorisation.
<!-- CHECKPOINT:reports-menu-audit:END -->

<!-- CHECKPOINT:erp-formatting:BEGIN -->
**Global ERP formatting standardisation — VERIFIED, uncommitted (2026-11-20)** · audit `docs/erp-formatting/2026-11-20-formatting-standardisation-audit.md`
- Excel: shared `apps/core/exporters/excel/cell_formats.py`; numeric cells, DD-MM-YYYY date cells, text identifiers, live SUM/SUMIF totals (length-safe) across licence/allotment/BOE/master exporters. Financial Ledger workbook keeps canonical DTO totals (CIF audit B1: SUM would double count multi-company licences).
- Dates: API stays DD-MM-YYYY (owner, ISO switch deferred); PDFs → `%d-%m-%Y`; frontend ad-hoc formats → `utils/dateFormatter`. Native date inputs listed, not replaced (owner).
- Tests: backend gate pytest 4100 passed + 1 xfailed, 246 passed; makemigrations clean; ruff 1 F401 in peer file `test_import_item_mapping_approval.py` (gate EXIT 1 for that only). Post-fix targeted reruns 130 + 20 + 83 passed (exit 0). Frontend gate EXIT 0 (vitest 1057/147, build OK, eslint 0 errors).
- Deferred (peer WIP): `item_pivot_excel.py`, `item_pivot_helpers.py`, `item_report.py` Excel typing/SUM totals.
- Next: owner review + commit authorisation; ISO API migration and native date-input replacement are separate tasks.
<!-- CHECKPOINT:erp-formatting:END -->

<!-- CHECKPOINT:cross-surface-reconciliation:BEGIN -->
**Cross-surface reconciliation — Phase 8 (2026-11-20) — PARTIAL, waiting on peer gates + owner decisions** · report `docs/reports/cross-surface-reconciliation-2026-11-20.md` §8
- Audit complete: `/tmp/recon_full2.json` exit 0 — 2,182 licences / 26,818 items / 14,314 pivot cells / 4,831 discrepancies on 2,071 licences. The licence-level CIF reconciles on every surface; the item level does not (RC3, RC4a/b, RC13–RC15).
- Independent Opus cif-balance-auditor: ESCALATE-TO-OWNER. RC4a and RC16 are canonical-rule conflicts (D-A, D-C). RC3 and RC4b are PARTIAL (relabelled). New findings: N1 PDF item Balance CIF = RC4a value (HIGH); N2 PDF Total CIF = opening_balance; N3 dead "never exceeds balance" guard; N4 PDF unit-key split.
- No application code changed in Phase 8 (docs only).
- Targeted tests: 305 passed, exit 0 (`TEST_DB_NAME=test_lmanagement_p8_targeted`).
- Full gates, Playwright and /review-diff: NOT RUN. They wait for peer `license-manager-d3` to finish its in-flux pivot/Item Report work, after which that session runs quality-gate backend + frontend once.
- Owner decided D-A … D-F + approvals 2026-11-20: `docs/decisions/2026-11-20-cross-surface-owner-decisions-da-df.md` (BUSINESS-RULE CHANGE approved, not implemented).
- Next: peer gate results → /review-diff → implement decisions (coordinate peer-owned files: item_report.py, item_pivot_*) with characterisation tests + Opus cif-balance-auditor.
<!-- CHECKPOINT:cross-surface-reconciliation:END -->

<!-- CHECKPOINT:sat-cif-recon:BEGIN -->
**SAT P0 addendum — licence CIF / import item / planning reconciliation — DONE (audit only, 2026-11-20, session license-manager-2c)**
- Reports (docs/qa): SAT_IMPORT_ITEM_CIF_RECONCILIATION.md (§10 = consolidated exception table), SAT_PLANNING_BALANCE_AUDIT.md, SAT_INVOICE_BOE_QUANTITY_AUDIT.md, SAT_ZERO_BALANCE_VALIDATION.md, SAT_CIF_RECON_INDEPENDENT_REVIEW.md. Evidence: ~/lm_sat_evidence/cifrecon/.
- Independent SQL = engine: 26,818 items × 8 metrics, 0 diffs; 2,185 licences, 0 diffs. API live fields = engine (526 licences / 6,679 items). Independent reviewer: 0 figure disagreements (19 items, 3 licences).
- FAIL / open: API stored fields (RC3/RC13, decided D-D/D-F, not implemented); item CIF over-use unflagged (DEC-50); null-DFIA thresholds 100/200/500 (SAT-DEF-140); saved plans not capped by the live balance (DEC-11; SAT-DEF-100 reclassified as a business-rule question); Plan tab balance ignores the hidden-BOE rule (SAT-DEF-102); invoice qty rule 15 FAIL on the test DB (SAT-DEF-120…132); unlinked allotment + BOE double count (SAT-DEF-150, 420,407.75).
- Tests: throwaway characterisation tests on test DBs: qty 31 passed (exit 0), planning 21 passed + 114 existing planning tests passed (exit 0). No repo code changed; no gates run (audit only).
- Register rows handed to SAT controller license-manager-ac (owner of SAT_USER_DECISION_REGISTER / SAT_DEFECT_REGISTER). Numbering: DEC-11…14, 20…26, 50…52, 60; SAT-DEF-100…106, 120…132, 140…142, 150…151.
- Next: owner decisions; no fix without approval.
<!-- CHECKPOINT:sat-cif-recon:END -->

**CHECKPOINT:sat-decisions — 2026-11-20 (docs only, no code, no tests)**
- All SAT owner decisions recorded: `docs/qa/SAT_USER_DECISION_REGISTER.md` (decision closure section + question log).
- Gate report awaiting owner approval: `docs/qa/SAT_IMPLEMENTATION_APPROVAL_REPORT.md` (WS0–WS8, G1–G8, migrations, data repair, rollback).
- Next: owner approval → WS0 characterisation tests → WS1 engine (financial-integrity owner). Peer-dirty files in scope: license serializers/views, item_usage.py, signals.py.

<!-- CHECKPOINT:item-pivot-license-numbers:BEGIN -->
**Item Pivot — License Numbers filter — VERIFIED + COMMITTED (2026-11-20, feature/v5, not pushed)** (only these hunks; peers' WIP in the same files left uncommitted)
- Backend: `license_numbers` GET param (comma/newline/;/tab split, trim, dedupe, exact `IN`, AND-ed with all filters, max 5000 → 400)
  in `item_pivot_selection.py` (`parse_license_numbers`, `license_number_filter_summary`), threaded through `item_pivot_report.py`,
  `item_pivot_generate.py`, `item_pivot_excel.py`. Additive response key `license_number_filter` {requested, matched,
  excluded_by_filters[{license_number, sion_norms}], not_found}. Excel matrix sheet CIF/qty cells now written as numbers (were text).
- Frontend: textarea + count + Apply (Ctrl+Enter) + Clear in `ItemPivotFilters.tsx`; state/export/chips/notice in `ItemPivotReport.tsx`.
- Tests: pytest `-k pivot` 294 passed (exit 0) incl. new `test_item_pivot_license_numbers.py` (19); balance pins 144 passed (exit 0);
  vitest ItemPivot* 41 passed (exit 0); tsc 0; eslint 0; build 0; Playwright new spec 1/1 passed. Existing `item-pivot.sticky.spec.ts`
  fails: seeded norm "E2E2509" absent from the current local DB (pre-existing data dependency).
- Snapshot gate (`quality-gate.sh all`, detached worktree of the exact commit tree): all PASS except 2 pre-existing, unrelated:
  ruff F401 `apps/accounting/selectors/licence_bank_ledger.py:25` (present at HEAD; peer WIP fixes it) and mds-client in `all`
  mode (gate leaks `DJANGO_SETTINGS_MODULE=mds.settings`; standalone mds-client runtests exit 0). cif-balance-auditor: PASS.
  Playwright spec re-run against a backend+Vite started from the snapshot: 1/1 passed.
- Next: none for this feature. Open: other norm tabs are separate pivots (by design); GET URL length (~600 numbers at nginx 8 KB default).
<!-- CHECKPOINT:item-pivot-license-numbers:END -->

**CHECKPOINT:sat-ws1 — 2026-11-20 (uncommitted)**
- WS0 + WS1 implemented and verified: backend app-level 4,194 passed / 1 xfailed; `tests/` 246 passed after fixes; ruff/flake8/check/migrations clean. Evidence `~/lm_sat_evidence/ws1/`. Opus cif-balance-auditor APPROVE-WITH-FIXES (F1/F4/F6 fixed).
- Open: F2 (exception/over-use surfaces not exposed), F3, F5, F7, F9 legacy consumers (→ WS3/WS4). Next: commit approval, then WS2.

<!-- CHECKPOINT:item-name-merge:BEGIN -->
**Item Name merge engine — VERIFIED + 6 approved merges EXECUTED on local dev DB (2026-11-21; uncommitted)**
- Owner reviewed all 15 similarity groups one by one: 6 MERGE (final-confirmed), 7 KEEP SEPARATE, 0 deferred.
  Record: `docs/decisions/2026-11-21-item-name-similarity-review-decisions.md` (+ `data/*.json`).
- Engine: `apps/core/services/item_name_merge.py`, command `item_name_merge` (register/list/preview/execute/rollback),
  models ItemNameMerge/Source/Audit (`core/0020_item_name_merge_engine`, additive, reversible — tested down/up).
  Merges that move references are refused by default (review B1/S1: replan/cache propagation + item-level snapshot missing).
- Local DB: applied `license/0067` + `core/0020` only (reconciliation 0006/0007 left unapplied). Executed 6 merges:
  0 refs moved, financial difference 0; 110 names kept, 9 sources inactive, 271 gained E126/E132/A3627.
- Tests: engine 16 passed (exit 0); core + architecture + item-name/mapping suites 871 passed (exit 0);
  backend gate exit 1 = 4222 passed, 1 failed (`test_sat_dec50…::test_new_boe_row_records_transfer_once_per_transaction`,
  order-dependent: file passes alone 12/12; unrelated to this change), ruff PASS.
- Next: commit (needs owner OK); API + Item Names review workspace UI; replan/cache wiring before enabling reference-moving merges.
<!-- CHECKPOINT:item-name-merge:END -->

<!-- CHECKPOINT:item-report-wpc:BEGIN -->
**WPC Item Report — backend retained on `feature/v5` (uncommitted)**

- The WPC page presentation was superseded by the two-tab licence-wise list below.
- `/api/reports/item-report/?layout=wpc` exposes the full persisted DFIA plan CIF for each included licence, the display-only item planned CIF ÷ planned quantity, and filtered totals. Excel uses the same projection. Protected balance and planning calculations were left intact.
- Verification: 21 Item Report frontend tests passed. TypeScript, scoped ESLint and production build passed. Reports menu Playwright passed 12/12, including a 1,000-item mobile WPC scroll and export-request check. The pagination scroll-reset check passed on rerun. The frontend gate reported two unrelated Item Pivot summary precision assertions.
- Local PostgreSQL Item Report regression rerun passed 34/34, including JSON and Excel WPC assertions. Targeted Ruff and Flake8 passed. The broad backend gate reported an unrelated cross-app private import and unused imports.
<!-- CHECKPOINT:item-report-wpc:END -->


<!-- CHECKPOINT:item-report-licence-list:BEGIN -->
**Item Report licence-wise list — implemented on `feature/v5` (uncommitted)**

- The existing product and import tabs now use the same grouped ten-column list. The product tab keeps product/SION selection and on-demand licence references. The import tab uses the existing Item Name PATCH and reloads the list after edits.
- The Products API accepts `include_items=1` for a bulk read of existing display fields and attribution keys. Existing product metrics, import source, permissions, mapping rules, and exports retain their behavior.
- Focused PostgreSQL report regressions passed 35/35, including the opt-in projection, legacy Excel, and flat product-list query count. Scoped Ruff and Flake8 passed.
- Mapping approval and propagation suites passed 48/48. The frontend quality gate passed 1,079 tests, TypeScript, ESLint, and production build. The report menu Playwright suite passed 12/12, including a 1,000-item mobile test across both tabs. The final table styling passed a focused browser rerun.
<!-- CHECKPOINT:item-report-licence-list:END -->

<!-- CHECKPOINT:item-report-licence-ui:BEGIN -->
**Item Report toolbar and table modernization on `feature/v5`**

- Both report tabs use the Licenses workspace toolbar, collapsible filter grid and reset, common pagination, and a shared ten-column ERP table with merged licence cells. Product context and import-item mapping still use their respective existing report sources.
- The frontend quality gate passed with 1,079 unit tests. All 12 Reports menu browser tests passed. The focused mobile retest also verified top-aligned merged cells and the Item Name menu outside the table scroller.
- The isolated local PostgreSQL run passed 88 report, licence-item permission, mapping validation, and cross-licence propagation tests.
<!-- CHECKPOINT:item-report-licence-ui:END -->

<!-- CHECKPOINT:item-report-performance:BEGIN -->
**Item Report performance on `feature/v5`**

- Read-only local PostgreSQL benchmark of both Django views with the requested active, minimum-CIF and purchase-status filters. The scope returned 3,134 import rows and 3,292 product-attributed rows across 216 licences.
- Three-run server medians: full import JSON 1.26 s / 32 queries → 0.62 s / 24 queries. The import tab now opts into `layout=list` at 0.44 s / 19 queries and 1.26 MB, down from 63.5 MB. Products with `include_items=1` went from 2.39 s / 541 queries to 1.76 s / 199 queries.
- The default JSON and product JSON matched before/after in a single repeatable-read snapshot. The list projection matched the corresponding full-response fields and kept all rows. Signed balance and condition-pool arithmetic, permissions, and export schemas were preserved. The scoped SQL plans did not justify an index or migration.
- PostgreSQL report, Item Pivot and balance regressions passed 173/173. The frontend gate passed 1,079 tests, TypeScript, ESLint and build. Reports menu Playwright passed 12/12 with a 1,000-item two-tab browser fixture.
- The final report and balance rerun passed 54/54 after replacing the legacy whitespace condition fallback's per-row credit query with the same batched export credit. The broad backend gate passed Django and migration checks, then failed on existing architecture, Ruff, and allotment issues outside this change.
<!-- CHECKPOINT:item-report-performance:END -->

<!-- CHECKPOINT:item-report-mapping-and-batch-reads:BEGIN -->
**Item Report batching and continuous mapping on `feature/v5`**

- The active-scope Django view benchmark used read-only local PostgreSQL with 2,185 licences and 26,818 import items in the database. Two-run averages for Product were 1,798 → 1,108 ms, 199 → 83 SQL statements and 695 → 312 ms in captured SQL. Import Item went from 409 → 294 ms and 116 → 93 ms in captured SQL, with 19 statements in both runs. Duplicate statements fell from 20 → 0 and 1 → 0 respectively. Both sorted JSON hashes matched the pre-change baseline.
- The all-status scope returned identical payloads and took 8,032 → 5,731 ms for Product (462 → 175 statements) and 2,317 → 1,427 ms for Import Item (22 statements). The common bottlenecks were norm-specific allocation and usage reads, model hydration, and Python matrix projection. No indexes or Redis response caching were needed for these improvements.
- The report's Item Name cell uses the existing debounced master search and licence mapping approval endpoint. The compact save response includes exact applied import-item IDs. Only those cells receive the confirmed link, including cached rows on other licences. Mapping saves preserve the loaded report snapshot and never trigger a list GET. Product group membership and totals remain scoped to the loaded snapshot until the next normal report query.
- All 12 Reports browser tests passed. With 1,000 mocked records and 500 rows rendered per page, Chromium recorded 104 ms Product and 62 ms Import Item from response end to table commit, 24 ms for cached Product activation, and 285 ms for the mocked save interaction. The save kept both scroll offsets and page two, and the run issued exactly two report GETs.
- Focused tests passed 105 report/mapping regressions, 55 final report/pivot regressions, and 130 balance/mapping regressions. The broad backend gate encountered the existing cross-app private import, four Ruff errors and an allotment query budget failure. Its app suite was interrupted after the failure to isolate the benchmark.
<!-- CHECKPOINT:item-report-mapping-and-batch-reads:END -->

<!-- CHECKPOINT:item-report-continuous-mapping:BEGIN -->
**Continuous Item Report mapping on `feature/v5`**

- The existing global approval save returns confirmed affected IDs through `return=changes`. The report updates those chips in both loaded tabs and keeps its table, filter, page and scroll state. Failed saves leave confirmed values intact. Product membership/totals and active filter membership remain at the loaded report snapshot while corrections are applied.
- The shared Licenses table uses an on-demand searchable editor. The master search is debounced and cached per user. The loaded tab panes remain mounted with independent pagination.
- With the exact report filters on local PostgreSQL, three-run median product time was 1.25 s and 83 queries, down from 1.65 s and 154 queries. Import list was 0.30 s and 19 queries, comparable to its 0.29 s and 19-query baseline. Both response hashes matched.
- Backend regressions passed 205/205 and the final focused rerun passed 6/6. Frontend gate passed 1,082 tests, TypeScript, ESLint and build. Chromium passed 12/12. Its 1,000-item fixture measured 26 ms to cached product table commit and 207 ms from the mocked save action to the updated chip. The real three-record save test measured 3.80 s in the isolated PostgreSQL fixture.
<!-- CHECKPOINT:item-report-continuous-mapping:END -->

<!-- CHECKPOINT:item-report-fourteen-columns:BEGIN -->
**Shared 14-column Item Report table on `feature/v5`**

- Both tabs put ITEM NAME immediately after DESCRIPTION, in column 8. DFIA number, expiry, total CIF and balance CIF are merged per licence. Quantity, debit, unit price and planned CIF remain per import item. Both tabs use the existing searchable editor and targeted approval updates.
- Bulk projections reuse the canonical licence credit and signed balance, raw-item debit and availability, persisted plan CIF, and the existing Item Report unit price calculation.
- Local read-only active query averaged 1.30 s for Product (3,292 rows, 95 queries) and 0.33 s for Import Item (3,134 rows, 23 queries). The browser fixture measured 93 ms and 51 ms from mock response end to table commit, and verified no report reload after saving.
- The frontend gate passed 1,082 tests, TypeScript, ESLint and build. The two-tab Chromium regression and 124 focused PostgreSQL regressions passed.
<!-- CHECKPOINT:item-report-fourteen-columns:END -->

<!-- CHECKPOINT:item-report-frozen-totals-excel:BEGIN -->
**Frozen columns, report totals and matching Excel on `feature/v5`**

- Both tabs freeze the first five columns and keep the header sticky. Desktop widths are preserved. Narrow layouts reduce the frozen widths and Item Name column so the scrolling section and editor remain reachable.
- The final page footer sums the full filtered snapshot with one CIF contribution per licence and per-item quantity, debit and planned CIF totals. ITEM NAME is column 14 in both tabs.
- ExcelJS generates workbooks from the same sorted, grouped snapshot and totals, including confirmed Item Name edits. The workbook has 14 columns, merged licence details, frozen header and first five columns, filters, and typed dates, amounts and codes.
- The frontend gate passed 1,082 tests, ESLint, TypeScript and build. All 12 Reports browser tests passed; the final targeted rerun verified the original desktop widths and workbook parity with 1,000 records per tab.
<!-- CHECKPOINT:item-report-frozen-totals-excel:END -->

- Follow-up column order: both report tabs and their Excel exports now show HSN CODE, DESCRIPTION, then ITEM NAME in column 8. The frozen columns and total row remain aligned. TypeScript, 12 focused unit tests, and the two-tab Chromium workbook and mapping regression passed.

- Item Report inline approval saves request `extend_sion: true`. The licence mapping API adds missing SION associations for eligible rows in the same transaction as Description + HSN propagation and records the additions in the mapping audit. Existing HSN validation, permission checks, record overrides, and master restrictions still apply. The focused PostgreSQL suites passed 51 tests; the Item Report frontend suite passed 12 and TypeScript passed.

- Item Name detail actions now resolve expired licences independently of the Licenses list defaults. Verified read-only that local licence ID 2195 is excluded from the default list and reachable by the mapping save action. The approval regression suite passed 40 tests, including the expired-licence save and manager permission check.

- Item Report now saves a complete multi-name selection to every row covered by a Description + HSN approval. Migration `license.0068_approval_additional_item_names` adds protected references for additional selections and preserves older single-name approvals. The migration ran in isolated regression databases. The backend mapping suites passed 54 tests, the frontend gate passed 1,082 tests, and the focused Chromium mapping test passed.

- `/mapping` now shows a four-column Product Mapping workspace grouped by the existing Description + HSN approval identity. It uses the existing approval endpoint for inline multi-name saves, updates the affected cached row, and preserves search, pagination, and scroll. Existing BOE, allotment, and audit tools remain at `/mapping/tools`. The read-only local benchmark over 26,818 import items measured 123–150 ms and five SQL queries for the new listing, compared with 542–653 ms and eight queries for the prior description-only listing. The two projections return different group populations. Verified with 1,087 frontend tests and the frontend gate, 62 backend mapping tests plus two focused workspace reruns, and the mobile Chromium route and save test.
- Product Mapping saves with `item_ids` now extend missing SION master associations for otherwise eligible rows, matching Item Report. A rolled-back local dry run for DFIA `0511040285`, HSN `15132110`, added E132 to SUNFLOWER OIL and applied the two-name set to one row with zero conflicts.

<!-- CHECKPOINT:import-item-approval-api-audit:BEGIN -->
- Product Mapping sends Licence Import Item confirmations to the existing approval POST. Item Report keeps its licence-scoped correction path, which calls the same approval service with an expected row-link set and supports clears. Product Mapping updates the cached confirmed keys and reconciles its active page. Item Report patches returned import-item IDs in place.
- Local PostgreSQL endpoint tests verified exact Description + HSN propagation across licences, future-row inheritance after commit, source revision checks, correction history, and rollback of links and history on late failure. BOE and Allotment resolve approved names from their linked Licence Import Item. With three matching records on two licences, the fixture workspace create took 50.5 ms and 78 SQL statements. The duplicate took 19.6 ms and 36 statements.
- The frontend gate passed with 1,089 tests. The backend gate found an unrelated cross-app private import and four unused imports. The broad app run was stopped after those gate failures.
<!-- CHECKPOINT:import-item-approval-api-audit:END -->

<!-- CHECKPOINT:import-item-approval-workspace-schema:BEGIN -->
- Reproduced HTTP 500 on all three workspace GETs against local PostgreSQL. The Import query and the joined BOE and Allotment source queries referenced `legacy_mapping_version_id`. The database was at `license.0070`, and the existing `license.0071_preserve_legacy_approval_applicability` migration supplies the column and its legacy-link backfill.
- The workspace GET validates tab, search length, offset, and limit before querying. The migrated PostgreSQL test database passed 57 workspace and approval tests. The frontend gate passed 1,092 tests, including loading, error, retry and empty responses in each tab. The Chromium Product Mapping smoke test passed.
- Applied migration `0071` to the local development database with approval. All three exact GETs returned HTTP 200 with 25 rows. The Import, BOE, and Allotment queues reported 4,795, 22,075, and 11,610 pending entries, respectively. SQL counts were 18, 17, and 17 with either 1 or 25 rows per page. The retest also verified adjacent pages, empty search results, and HTTP 400 for an invalid limit.
- The full backend gate found the existing cross-app private import and four unused imports. Django checks, migration checks, and Flake8 passed.
<!-- CHECKPOINT:import-item-approval-workspace-schema:END -->

- Follow-up regression after the Exact HSN filter was added. The workspace view passed `hsn` to BOE and Allotment and raised `TypeError: pending_rows() got an unexpected keyword argument 'hsn'`. The operational queues now filter on the linked source's normalized HSN and retain global tab counts. All three local GETs returned HTTP 200 with exact filters, empty searches, and adjacent pages verified. The query counts remained 18, 17, and 17 at page sizes 1 and 25. The focused PostgreSQL suites passed 59 tests.

<!-- CHECKPOINT:central-item-mapping-approval:BEGIN -->
**Central Item Mapping Approval on `feature/v5`**

- The three pending queues share the existing approval registry. Exact original description plus HSN controls propagation. The source revision protects grouped confirmations and sends edited sources back for explicit review. Migrations preserve existing legacy applicability and add independent BOE and allotment confirmation history.
- Live Chromium against an isolated local PostgreSQL fixture exercised two-licence propagation, separate BOE and allotment confirmations, source-edit invalidation, and durable state after reload. Confirming product identification did not navigate the browser.
- On 8,510 synthetic import items, three-run medians were 95 ms for a 25-row queue page and 83 ms for its unfiltered count. Direct atomic propagation took 44 ms for 10 rows across two licences, 107 ms for 500 rows across two licences, and 117 ms for 500 rows across 100 licences, each with 49 SQL statements.
- The active `/mapping` route loads the dedicated three-tab workspace. The parallel combined planning workspace remains in the worktree separately.
- The focused backend run passed 151 tests. The current-schema smoke run passed 22 tests, including migration round-trip and operational confirmation. The frontend gate passed 1,097 tests, lint, TypeScript and build. The final Chromium route check passed after isolating the server port.
<!-- CHECKPOINT:central-item-mapping-approval:END -->

<!-- CHECKPOINT:unified-operational-planning-mapping:BEGIN -->
- The combined operational queue selects a stable page of source-qualified IDs in PostgreSQL and loads related fields for that page in batches. Exact canonical Item Name or exact original description plus HSN defines a confirmation group. A single atomic POST appends line-level Planning Item Name decisions and returns affected IDs by source. Protected selections require an explicit correction for the reviewed line.
- PostgreSQL regression suite passed 72 approval and workspace tests. The final narrow queue projection passed all 10 unified integration tests, including simultaneous retries, rollback, exact matching, and unchanged financial fields. On 33,685 synthetic lines, three-run medians were 55.2 ms for 25 unfiltered rows, 186.9 ms for filtered search, 32.5 ms for 500-row review, and 46.5 ms for 500-row confirmation.
- The frontend shows Licence Import Item and BOE & Allotment as separate tabs. Pending and confirmed operational rows share one table. One POST updates the affected cached rows without a listing refresh. The frontend gate passed 1,095 tests and both Chromium mapping tests passed.
- The backend gate passed Django and migration checks and Flake8. It reported the existing cross-app private import and four unused imports. The app-wide run was stopped after those failures.
<!-- CHECKPOINT:unified-operational-planning-mapping:END -->

<!-- CHECKPOINT:unified-operational-mapping-route:BEGIN -->
- Activated the unified workspace on `/mapping` and updated the route test to exercise the new import. The previous workspace implementation is preserved in the working tree.
- Verified 81 focused PostgreSQL regressions plus the benchmark, 1,097 frontend tests and the frontend quality gate, and the Chromium route workflow with one confirmation POST and no queue reload.
- On 33,685 synthetic lines, three-run PostgreSQL medians were 79.7 ms for a 25-row page (8 SQL statements), 578.9 ms for filtered search (10), 50.7 ms for a 500-row review (7), and 81.1 ms for a 500-row confirmation (11). The broader backend gate ran concurrently.
- The backend gate passed Django checks, migration checks and Flake8. It reported a cross-app private import and four unused imports in pre-existing work. The app-wide run was stopped after those gate failures.
<!-- CHECKPOINT:unified-operational-mapping-route:END -->

<!-- CHECKPOINT:import-approval-pending-reconciliation:BEGIN -->
- The workspace approval response checks the same applicability rules as the pending list after the transaction's writes. It reports link writes, unchanged links, changed decisions, pending records, and completed group keys. Completed keys are removed from cached parent and child rows without a listing request. Partial approvals reconcile the active page.
- Similar descriptions are ranked among pending identities. Mixed groups retain total approved occurrences as a separate count and expose only pending records for action.
- PostgreSQL fixtures verified six link writes, six existing links approved with zero rewrites, and two successful updates with one protected override pending. The focused regression run passed 64 tests, the final workspace retest passed 11, and the added protected-override test passed. The frontend gate passed 1,099 tests, and both Chromium mapping tests passed.
- Read-only local endpoint verification returned HTTP 200 for both tabs after detecting that migration 0072 was already applied. The first 25 Import rows included 123 pending related groups and zero completed children.
- The broader backend gate passed Django, migration and Flake8 checks. The existing private import and four unused imports failed the gate. The app-wide run was stopped after those failures.
<!-- CHECKPOINT:import-approval-pending-reconciliation:END -->

<!-- CHECKPOINT:rule-bulk-import-mapping:BEGIN -->
- Added `/mapping/bulk`, SQL rule filtering, user-scoped review snapshots with 50-row pages, and explicit selection of existing Item Names. A selected record seeds its exact Description + HSN approval across licences. Explicit deselection vetoes that group. Missing HSN and stale membership remain excluded.
- Confirmation reuses the authoritative approval service and saves approval history with an idempotent receipt. Jobs above 75 distinct identities use the default Celery queue. Per-identity savepoints allow partial completion. The frontend patches affected rows and retains rules, selection, page and scroll.
- The combined PostgreSQL run passed 80 tests, the final API retest passed 14, the frontend gate passed 1,103 tests, and Chromium verified one confirmation POST with status polling and no listing request after approval. The backend gate passed Django, migration and Flake8 checks. Existing private-import and unused-import failures stopped the broader app run.
- On 2,500 synthetic records, search took 37.0 ms (8 SQL statements), the next page 10.2 ms (7), and one exact-group confirmation 461.8 ms (75). The queued worker processed 76 distinct identities in 3.53 s. Read-only local search over 3,095 matching records took a five-run median of 79.6 ms.
<!-- CHECKPOINT:rule-bulk-import-mapping:END -->

<!-- CHECKPOINT:bulk-import-item-name-master-search:BEGIN -->
- The Bulk Product Mapping selector queries the existing master by Name and reads every results page for the term. It distinguishes request failures from empty results. The single selected master ID still goes to the existing bulk approval operation.
- The local Item Name master returned active OLIVE OIL (153), PP, and SODA ASH. No active local name matched MILK. The PostgreSQL regression used a MILK fixture, verified master pagination, then persisted the OLIVE OIL ID across three eligible rows.
- All 17 focused PostgreSQL tests and the 1,103-test frontend gate passed. Chromium exercised loading two pages, an API error, an empty search, keyboard selection, and one confirmation with no listing reload.
<!-- CHECKPOINT:bulk-import-item-name-master-search:END -->

- Bulk Product Mapping accepts multiple existing Item Names in one approval, including OLIVE OIL and PALM KERNEL OIL. The API retains single-ID compatibility. Chromium verified both chips through one request. All 16 focused PostgreSQL tests and the frontend gate passed.
- Bulk Product Mapping now hides approved rows from the initial search and removes newly approved rows in place. Conflicts and pending rows remain visible. Stable pagination is retained for the reviewed snapshot. PostgreSQL passed 16 focused tests, and Chromium verified removal without a listing reload.
- Bulk Product Mapping now offers an active SION Norm selector. Multiple norms use OR and combine with other rules using AND. Norm filtering narrows the review, while the approval service still checks exact Description + HSN siblings across licences and revalidates the selected norm at confirmation. The local E132 search returned 727 visible records. The frontend gate, Chromium, and focused PostgreSQL retest passed.
- Bulk Product Mapping commits at most 10 exact Description + HSN groups per transaction. A single confirmation queues larger jobs and reports completed batches. The receipt preserves progress across worker redelivery. PostgreSQL passed 19 tests, including rollback of the second batch after the first 10 groups committed. Chromium verified visible progress, and the frontend gate passed 1,104 tests.
- The bulk HSN filter now supports Does not start with. A record is excluded if its HSN starts with any entered prefix. PostgreSQL and Chromium verified combined HSN prefix and description exclusions. The frontend gate passed.
- Every Bulk Product Mapping confirmation now publishes to Celery after the receipt commits and returns HTTP 202 while the worker applies batches of ten exact groups. Status polling can recover a receipt interrupted before publication. The local solo worker was started and registered the task. All 21 focused PostgreSQL tests passed. An isolated Redis and Celery smoke test returned HTTP 202 in 5.2 ms and verified both exact members were approved in PostgreSQL.
- The unified BOE & Allotment workspace now uses stored BOE Product Name and Allotment Item Name as its exact grouping identity. It confirms Planning Item Names without a licence import item and keeps licence and HSN fields for reference. Existing allocation targets remain protected. All 31 focused PostgreSQL tests, the frontend gate and Chromium passed. The local read-only queue returned 33,631 pending lines and its native-name preview matched both sources.
- The BOE and Allotment pending queue now lists one row per document. Each confirmation stores one Planning Item Name per document, and selected documents can be reviewed and applied in bulk. An eligible BOE carries the same choice to directly linked allotments and current active allocation links, with conflicting choices protected. Both `/mapping` tabs show pending work only. The local queue returned 14,375 BOEs and 6,526 allotments before this change was used to make live approvals.
- PostgreSQL passed 55 focused tests. Both Chromium cases verified linked allotments disappearing after a single document or bulk confirmation without a listing reload. The frontend gate passed. In an isolated 200-document fixture, review took 89.4 ms and confirmation took 18.3 ms.
- Fixed bulk Select All treating previously approved hidden rows as explicit exclusions. The frontend now sends only user deselections, and the worker disregards a legacy exclusion when the record already has the same valid approval. The reported local receipt had 21 such IDs and 10 false group exclusions. Two genuine HSN compatibility exclusions remain governed by the existing validation. PostgreSQL passed 22 tests, and the frontend gate and Chromium passed. The local worker was restarted with the fix.
- BOE & Allotment now selects matching pending documents across pages, capped at 1,000 unique source-qualified documents per confirmation. It uses the current search and excludes blank names. The PostgreSQL regression confirmed all 1,000 selected documents with 51 further matches left pending. Frontend gate and both Chromium mapping cases passed.
- Item Pivot Item Summary and Excel now group by canonical Item Name ID across the filtered licence scope, with separate HSN/SION metadata and an Unmapped Items section. Current valid mappings replace stale plan labels in the summary. C969 keeps its category entitlement separately. The existing matrix financial calculations and allocations supply the same amounts. Committed mapping updates invalidate cached summaries.
- Read-only local E1 comparison covered 80 licences and 22 canonical IDs. All listed Item Names matched the active master, the financial totals matched the earlier report exactly, and reconciliation passed. The 161-test pivot/product suite, 79-test final cache/mapping suite, the frontend gate and Chromium passed. The broader backend gate surfaced the existing private import and four unused imports. Its newly detected reconciliation import edge was corrected and verified by the architecture retest.

<!-- CHECKPOINT:canonical-parent-split-attribution:BEGIN -->
**Canonical parent identity and split attribution on `feature/v5`**

- Started with 81 modified, one deleted and 46 untracked paths. Existing work includes the exact Description + HSN approval registry, BOE and Allotment document confirmations, and a canonical Item Pivot projection over the planning matrix.
- Owner decision: keep historical multi-name approvals unresolved for parent reporting, require one parent for new approvals, and retain existing split labels. Approval writes and mapping selectors now enforce one choice. Automatic application skips legacy multi-name decisions. Item Pivot parent labels come from the linked import source rather than document targets or split labels.
- Read-only local baseline: 26,818 import items, with 5,383 zero-link, 20,462 one-link and 973 multi-link rows. These are stored link counts, not approval verification counts. There are 41 approval records with additional names. There are 2,520 plan lines, of which 2,518 have a name.
- Raw document debit baseline: 22,075 BOE rows, quantity 706,998,704.439, CIF 1,738,161,573.610. The same ledger table has 146,554 credit rows without BOE documents. Raw allotment baseline: 11,610 rows, quantity 378,729,002.000, CIF 872,226,527.65. Every allotment line has an import parent, 86 have a line target and none has a live `plan_line` FK.
- Local canonical financial engine baseline across 2,185 licences: debit 1,733,748,635.750, outstanding allotment 32,258,401.18, trade 0, utilisation 1,766,007,036.930 and financial available CIF 623,117,353.49.
- Historical split review found 31 parents with multiple projected percentage targets. Of their 100 document debit rows, 80 had a target that uniquely matched an existing plan, and 20 had no saved target. The unresolved rows include descriptions incompatible with the two existing split labels. Asked the owner how to handle those rows. No historical rows were changed.
- Initial focused backend run returned 83 passing and 2 failing assertions for old behavior. Initial focused frontend run returned 32 passing and 3 failing assertions for old multi-select behavior. Updated the affected assertions and started reruns.
<!-- CHECKPOINT:canonical-parent-split-attribution:END -->
<!-- CHECKPOINT:item-name-group-planning:BEGIN -->
**Item Name groups and parent entitlement on `feature/v5`**

- Item Names Master accepts an optional parent. Existing master IDs and mappings are retained. Planning expands all active children for a verified parent and keeps blank children available without reserving quantities. Existing exact-source split lines are reused and group totals are bounded by one import item's entitlement and the existing capacity checks.
- BOE attribution uses the debit's actual import item and records verified child links. Unknown products on a verified group can register a child without creating a plan. The scoped historical command previews existing BOEs by ID. Allotments retain exact-source child targets and plan links.
- Item Pivot and its workbook show parent entitlement once alongside child plans, BOE debits, outstanding allotments and transaction details. Canonical balance services supply remaining item availability. Grouped legacy plans without a verified child stay visible in the parent allocation total.
- The frontend gate passed 1,111 tests. MDS and MDS client gates passed 26 and 34 tests. The final integrated PostgreSQL run passed 174 tests, and the CIF audit approved the grouped Pivot projection. The backend gate reproduced the prior architecture, lint and app-suite failures. Its newly detected read-only Planning Norms regression was corrected, and all 27 tests in the focused Planning and Allotment retest passed. No existing database was migrated or backfilled.
<!-- CHECKPOINT:item-name-group-planning:END -->

<!-- CHECKPOINT:reviewed-item-name-child-deletion:BEGIN -->
- Parent edits now record hierarchy membership only. Licence Import Item mappings and prior Planning or transaction references stay in place.
- Child deletion requires a fresh dependency preview and confirmation. Reassignment requires verified parent usage; independent or ambiguous mappings block it. Unmapping clears active child links and routes newly unmapped sources to Product Mapping. The child remains archived for posted transactions and merge audit history.
- Focused PostgreSQL verification passed 173 tests, including entitlement, reviewed deletion, Planning, allocation and balance regressions. The MDS gate passed. No existing data was remapped or deleted during verification.
<!-- CHECKPOINT:reviewed-item-name-child-deletion:END -->

<!-- CHECKPOINT:reviewed-item-name-deletion-verification:BEGIN -->
- Added the two-licence PP regression. Option A reports one independent mapping and one verified Packing Material source, refuses the deletion, and preserves both maps, the plan, and the active Item Name. Added ambiguous Planning and both-choice cross-module cases. The isolated focused run passed 177 tests and compared the same canonical financial balance before and after each successful fixture retirement.
- Read-only local PostgreSQL inspection initially found 930 direct PP links across 829 licences. Of 149 open PP target plans, 122 used verified PP sources, 17 had another verified Item Name, and 10 had ambiguous source mappings. Direct PP sources were linked to 306 BOE and 150 allotment documents. These source links are not child attribution.
- The first snapshot had PP - E1 and PP - E5 under PP, with no current import, Planning, BOE, or allotment references to either child and one preserved merge-source reference each. Preview counts matched independent queries. A later read-only snapshot had no configured children and no corresponding merge-source rows. There was no Packing Material master in the inspected data, so the mixed and transaction-bearing scenarios were verified in isolated fixtures.
- Completed the full backend gate on the isolated PostgreSQL test database. It reported 4,586 passing tests, 19 previously observed failures and one expected failure. The four existing Ruff unused imports remain. No new test failures were identified relative to the prior full run. The branch stayed at `feature/v5` / `c13ca3c0` with no commit or push.
<!-- CHECKPOINT:reviewed-item-name-deletion-verification:END -->

<!-- CHECKPOINT:norm-driven-item-mapping:BEGIN -->
- Phase 0 audited current models and recorded a read-only E126/E132 financial baseline on the local database. The development database has no new norm-membership schema.
- Phases 1 and 6 added reusable product memberships, the master UI/API and reviewed scoped retirement. Focused PostgreSQL and browser-component regressions passed. Membership history and global product references are preserved.
- Phase 2 added SION review, row-level and exact-rule confirmation, source-change audit and history. Unconfirmed historical links remain readable and no historical relationship is inferred.
- Phase 3 expanded verified child membership drafts and protected saved scoped allocations from licence-wide rule replacement. Scoped reconciliation retains saved quantities and records excess usage.
- Phase 4 added durable norm-child BOE and allotment attribution. Exact linked source, active norm and canonical parent are verified. Unknown verified products can add membership without a plan quantity.
- Phase 5 added norm-specific Item Pivot and Excel details, filters and drill-down. Integration tests cover E126/E132 using the same reusable PKO identity and compare canonical balances.
- Phase 7 passed 185 integrated backend tests, 55 focused mapping and Excel tests, both feature Chromium workflows, and the frontend, MDS and MDS client gates. The broader backend run had 19 known failures plus four integration findings. Fresh CI-style Planning tests passed and the updated reversible schema round-trip regression passed. Both local read-only norm balances matched the initial baseline on a second read. Live end-to-end validation awaits approved migrations and configured memberships.
<!-- CHECKPOINT:norm-driven-item-mapping:END -->

<!-- CHECKPOINT:allotment-dgft-visibility:BEGIN -->
- The existing DGFT ownership request requires a known scrip number, issue date, IEC, application ID and authorized session. The ERP ownership batch loops over known licences. No authorized enumeration, pagination or item-level USD entitlement contract was found. A full synchronization and DGFT dataset exports require that source contract.
- Allotments now projects stored transfer history in one batch and displays the latest transferee and acceptance status for each linked licence. Missing or ambiguous initiation times yield Status Unavailable. An empty history cannot establish No Transfer. This feature adds no migration or transaction writes.
<!-- CHECKPOINT:allotment-dgft-visibility:END -->

<!-- CHECKPOINT:allotment-transfer-status-column:BEGIN -->
- The Allotments register and grouped Excel export now share a single formatted Transfer Status per linked DFIA, derived from stored DGFT transfer records. Use the latest unique initiation timestamp and the recorded transfer date, falling back to the local initiation date. No live request runs during display or export.
- The existing ownership cache does not preserve affirmative no-transfer evidence separately from absent or incomplete history. Empty history and unresolved transfer information display Status Unavailable.
- Ten focused backend cases and ten Allotments frontend cases passed, along with TypeScript checking. The feature required no schema or financial changes.
<!-- CHECKPOINT:allotment-transfer-status-column:END -->

<!-- CHECKPOINT:allotment-dgft-refresh:BEGIN -->
- Removed the transfer display from Allotments rows and kept Transfer Status in the existing Excel export.
- Added Fetch from DGFT for allotment managers. A Celery job resolves each distinct licence linked to an allotment independently of list filters and pagination. It reuses the configured DGFT lookup in transfer-only mode, reports progress and failures, and serializes active runs with a Redis lock.
- Verified queueing, scope, idempotent transfer storage, and unchanged expiry using controlled responses. A live refresh requires the running worker and an authorized DGFT session.
<!-- CHECKPOINT:allotment-dgft-refresh:END -->

<!-- CHECKPOINT:filtered-allotment-dgft-refresh:BEGIN -->
- Fetch from DGFT snapshots distinct licence IDs from the canonical filtered Allotments queryset before pagination. The worker receives the verified IDs and reports matching allotments, duplicate links, and lookup outcomes.
- Restored one Transfer Status field in the existing rows. Excel uses the same formatted value and the same normalized search and filters as the list.
- Licence ownership migration 0075 records explicit empty-history and unavailable lookup outcomes without modifying historical transactions or financial data. Validation used isolated PostgreSQL and controlled DGFT responses.
<!-- CHECKPOINT:filtered-allotment-dgft-refresh:END -->

<!-- CHECKPOINT:allotment-dgft-transfer-tab:BEGIN -->
- Added the DGFT Transfer workspace tab. It reuses the detail response, shared status formatting, and existing Celery progress endpoint. The detail POST resolves its scope from the URL allotment and deduplicates linked licences server-side.
- The table shows ERP-recorded import item entitlement figures and latest transfer status, with summaries counted per licence. The inline Allocate Licence tab no longer exposes its legacy DGFT fetch action. The list status and filtered fetch are available, and Excel keeps its single status column.
- Fifteen focused PostgreSQL tests and twenty-eight frontend tests passed. TypeScript passed. No additional schema or financial changes were required. Live DGFT verification remains dependent on the configured worker and authorized session.
<!-- CHECKPOINT:allotment-dgft-transfer-tab:END -->

<!-- CHECKPOINT:allotment-workspace-tabs:BEGIN -->
- Kept seven workspace tabs, moved linked BOEs into an on-demand Overview section, and retained the existing BOE permissions and Allotted Licences shortcut. Added persistent header metadata, Overview allocation completion, and requested Allotted Licences fields and server-supplied totals.
- The existing allocation workbench retains its four sections, filter logic, release flow and transfer-letter generation. DGFT Transfer remains the transfer display inside the accordion; the Excel column is preserved.
- Verified 28 frontend cases, TypeScript, focused lint and 11 isolated backend cases for DGFT scopes, list behaviour and Excel. No financial or schema changes.
<!-- CHECKPOINT:allotment-workspace-tabs:END -->

<!-- CHECKPOINT:allocation-workbench-presentation:BEGIN -->
- Reorganized the available-item filters into compact collapsible groups. Active chips and the header share the same count, and both clear controls restore the route's allocation defaults. Candidate queries and allocation calculations remain in the existing workflow.
- Updated the transfer-letter form with labelled recipient fields, saved-company address autofill, custom entries, template and duplicate validation, a compact licence selection table, and a selected CIF total. Kept PDF and both ZIP options and preserved selection at licence level when linked item rows refresh.
- Verified focused frontend and backend cases, TypeScript, focused lint, and Chromium layouts at 390, 820 and 1440 pixels. PDF download integration was verified with a mocked document response.
<!-- CHECKPOINT:allocation-workbench-presentation:END -->

<!-- CHECKPOINT:licence-overview-register-redirect:BEGIN -->
- Legacy licence detail, overview and balance links open the matching licence card in the Licenses register. Supported legacy tab parameters select the equivalent card tab. Direct links can find expired licences through the exact licence-number lookup.
- The routing and register hand-off suites passed all 14 tests.
<!-- CHECKPOINT:licence-overview-register-redirect:END -->

<!-- CHECKPOINT:percentage-plan-actual-utilization:BEGIN -->
**Licence Plan Utilization — percentage entitlement reconciliation**
- The expanded planning row previously showed operational remaining quantity and CIF. The plan serializer now exposes a read-only `percentage_utilization` object with percentage target, utilized and signed remaining quantities and CIF, an over-utilization flag, and an attribution issue when applicable.
- Reuses existing BOE eligibility and plan attribution. Direct invoice residuals, ambiguous BOEs, mixed units, and shared targets without a per-line basis require review. Outstanding allotment reservations remain outside the actual-utilization figures.
- Backend feature and canonical-balance regressions passed (56 tests), including the batched query-count guard.
- Frontend gate passed (1,119 unit tests, lint, type checking, build). Playwright passed ten Plan Utilization and planning workspace tests, including the Olive Oil fixture at 1440, 1024, and 390 pixels. The legacy standalone overview accessibility spec still expects the previous route.
- Repository-wide backend gate remains red. The app suite reported 4,385 passed, 18 failed, and one xfailed. The final architecture rerun has one remaining private-import failure from allotment, and repository-wide Ruff reports unused imports outside this change.
<!-- CHECKPOINT:percentage-plan-actual-utilization:END -->

<!-- CHECKPOINT:rule-bulk-mapping-multiple-item-names:BEGIN -->
- The Item Name picker on `/mapping/bulk` accepts multiple names. Bulk confirmation saves the selected set to each selected exact Description + HSN group. The bulk entry point explicitly enables the existing multi-name approval representation, which is unresolved for canonical-parent reporting.
- Focused coverage passed for 22 backend tests and six frontend tests, including sending and applying both selected names. Frontend type checking and changed-file lint passed.
<!-- CHECKPOINT:rule-bulk-mapping-multiple-item-names:END -->

<!-- CHECKPOINT:item-report-item-name-autosave:BEGIN -->
- Item Report's licence item rows use the shared searchable multi-select. Chip changes save in order, show their save status, and roll back to confirmed selections when a request fails.
- The existing Item Name SAVE endpoint accepts an explicit multi-name opt-in and reuses the classification approval path used by Bulk Mapping. Expected Item Name IDs still guard against stale writes.
- The frontend gate and the focused Item Name approval tests passed, including rapid edits, rollback, multi-name persistence, and stale-write rejection.
- All 131 targeted balance and ledger tests passed. The full backend gate failed on a cross-app private import, unused imports, and CIF attribution tests outside this change. The app-wide run was stopped after those failures.
<!-- CHECKPOINT:item-report-item-name-autosave:END -->

<!-- CHECKPOINT:item-report-filter-engine:BEGIN -->
- Item Report shares the Planning expression evaluator and recursive editor, with SQL search across descriptions and HSN prefixes, report URL hydration, live rule preview and named browser presets.
- Both report views apply the new predicates to original import IDs. Filtered Excel output and pagination were exercised without changes to the balance calculators or pivot attribution formulas.
- Focused backend verification passed 58 tests. The frontend gate passed lint, typecheck, build and 1,126 unit tests. A local 200,000-row SQL search probe and the acceptance gaps are recorded in [the Item Report audit](audit/item-report-filter-engine.md).
<!-- CHECKPOINT:item-report-filter-engine:END -->

<!-- CHECKPOINT:item-report-filter-engine-acceptance:BEGIN -->
- The final focused backend run passed 58 Item Report tests. The frontend gate passed lint, TypeScript, 1,126 unit tests and build.
- Final acceptance remains open. The broader backend tests reported one repository-test failure and 17 app-test failures. Workspace-wide Ruff reported four unrelated unused imports. The audit records the SQL and pagination limits.
<!-- CHECKPOINT:item-report-filter-engine-acceptance:END -->

<!-- CHECKPOINT:dfia-manual-effective-price:BEGIN -->
- Manual DFIA Plan Utilization previews and saves the effective rate with the same locked Decimal waterfall. Requested rates and usage-at-save baselines are stored in plan provenance. The live projection reuses canonical BOE and allotment attribution to recalculate outstanding planning values.
- The final focused backend run passed 38 tests. Another 131 balance calculator, ledger and balance Excel regressions passed. The final frontend gate passed lint, TypeScript, 1,127 unit tests and build.
- The backend gate remains red on the baseline architecture test, 17 app regressions, and repository-wide Ruff findings. No migration is required. See [the pricing decision](decisions/2026-11-28-dfia-manual-effective-price.md).
<!-- CHECKPOINT:dfia-manual-effective-price:END -->

<!-- CHECKPOINT:boe-report-date-order:BEGIN -->
- Grouped Bill of Entry PDF and Excel exports sort BOE rows by date ascending across ports within each company and product. PDF port totals follow the product's BOE rows.
- Updated the two affected export snapshots. All 33 focused BOE export and API tests passed with an isolated local test database.
<!-- CHECKPOINT:boe-report-date-order:END -->


<!-- CHECKPOINT:planning-group-allotment-provenance:BEGIN -->
- PLAN-mode allotment allocation now stores the server-resolved active `LicenseItemPlan` on `AllotmentItems.plan_line`, preserving PlanningGroup and PlanningGroupItem provenance through the existing plan row while keeping allocation validation based on stable business dimensions.
- Focused verification passed: the new RED→GREEN provenance test, the 17-test allotment plan-line regression file, the 77-test PlanningGroup plus allotment backend regression set, targeted Ruff/Flake8 checks, and migration dry-run.
- The complete ERP remains not ready. Remaining work includes all planning modes, allotment idempotency/concurrency, BOE/invoice reservation conversion, recalculation, pivots, frontend workflows, exports, performance and independent review.
<!-- CHECKPOINT:planning-group-allotment-provenance:END -->


<!-- CHECKPOINT:planning-group-allotment-api-provenance:BEGIN -->
- PLAN-mode allocation responses now include the resolved plan line, planning target item, PlanningGroup and PlanningGroupItem identifiers. Serialized allotment detail rows expose the same plan and group provenance for downstream UI and reconciliation drilldown.
- Focused verification passed: RED→GREEN provenance response/serializer test, 17 affected allotment plan-line tests, 77 combined PlanningGroup plus allotment tests, Ruff, Flake8 and migration dry-run.
- Independent read-only review was dispatched after the backend slice. Review disposition remains pending while BOE/reconciliation inspection continues.
<!-- CHECKPOINT:planning-group-allotment-api-provenance:END -->


## 2026-12-03 Codex continuation — allotment provenance review fix and BOE auto-link provenance

Branch and state verified on `feature/v5`; worktree remains dirty with extensive pre-existing modified and untracked work preserved. No reset, clean, stash, rebase, merge, push, deployment, production migration, or production data change was performed.

Completed in this slice:
- Processed independent review from Parfit for the allotment provenance slice.
- Added regression coverage proving a stale raw `plan_line_id` in an allocate-items request is ignored and the current server-resolved planning target is used.
- Split the unknown planning target rejection case so raw availability fallback remains pinned.
- Made `AllotmentItemSerializer.plan_line` explicitly read-only and added a serializer trust-boundary regression.
- Added BOE auto-link integration coverage for a PlanningGroup-derived PLAN allotment exact-matching a BOE.
- Extended `AUTO_LINK_ALLOTMENT` audit evidence to include `allotment_item_id`, `plan_line_id`, `planning_target_item_id`, `planning_group_id`, and `planning_group_item_id` for linked allotment items.
- Confirmed exact auto-link still converts the reservation into BOE linkage without double-counting the balance, preserving existing balance math.

Changed files in this slice:
- `backend/apps/allotment/api/serializers.py`
- `backend/apps/allotment/tests/test_allocate_items_plan_line_balance.py`
- `backend/apps/reconciliation/services/allotment_auto_link.py`
- `backend/apps/reconciliation/tests/test_allotment_auto_link.py`
- execution/audit docs

Migrations:
- None created. `makemigrations --check --dry-run` reported `No changes detected`.

Verification evidence:
- `cd backend && .venv/bin/python -m pytest apps/allotment/tests/test_allocate_items_plan_line_balance.py::TestPlanLineLedgerResidual::test_allotment_item_serializer_keeps_plan_line_read_only -q` → 1 passed, exit 0. Red run before serializer change failed because `plan_line.read_only` was False.
- `cd backend && .venv/bin/python -m pytest apps/reconciliation/tests/test_allotment_auto_link.py::AutoLinkTests::test_planning_group_plan_allotment_auto_link_preserves_plan_provenance -q` → 1 passed, exit 0. Red run before service change failed with missing `allotment_item_id` in log item.
- `cd backend && .venv/bin/python -m pytest apps/allotment/tests/test_allocate_items_plan_line_balance.py -q && ruff check apps/allotment/api/views_actions.py apps/allotment/api/serializers.py apps/allotment/tests/test_allocate_items_plan_line_balance.py && .venv/bin/python -m flake8 apps/allotment/api/views_actions.py apps/allotment/api/serializers.py apps/allotment/tests/test_allocate_items_plan_line_balance.py --select=F821,F822,F823 && .venv/bin/python manage.py makemigrations --check --dry-run` → 19 passed, Ruff passed, Flake8 passed, no migrations, exit 0.
- `cd backend && .venv/bin/python -m pytest apps/reconciliation/tests/test_allotment_auto_link.py apps/allotment/tests/test_allocate_items_plan_line_balance.py -q && ruff check apps/reconciliation/services/allotment_auto_link.py apps/reconciliation/tests/test_allotment_auto_link.py apps/allotment/api/serializers.py apps/allotment/tests/test_allocate_items_plan_line_balance.py && .venv/bin/python -m flake8 apps/reconciliation/services/allotment_auto_link.py apps/reconciliation/tests/test_allotment_auto_link.py apps/allotment/api/serializers.py apps/allotment/tests/test_allocate_items_plan_line_balance.py --select=F821,F822,F823 && .venv/bin/python manage.py makemigrations --check --dry-run` → 37 passed, Ruff passed, Flake8 passed, no migrations, exit 0.

Review findings and fixes:
- Important review finding fixed by adding direct stale raw `plan_line_id` coverage. The implementation already ignored the raw id, and the test now pins that behavior.
- Minor review finding fixed by making serializer `plan_line` read-only.
- Self-review of BOE auto-link change found no balance formula change. The change only enriches append-only reconciliation log evidence from existing linked allotment item and plan FK fields.

Remaining incomplete requirements:
- Full all-five planning-mode confirmation coverage and persistence validation.
- Confirmation concurrency stress tests.
- Allotment idempotency and duplicate request protection beyond current plan-line cap enforcement.
- Formal BOE allocation, invoice, trade and SYS-OD-002 quantity precedence lifecycle integration for PlanningGroup-derived rows.
- Automatic recalculation and discrepancy reporting.
- Product and PlanningGroup Item Pivot reconciliation, Plan Not Debited, dashboard, frontend workflows, Excel exports, performance validation and full acceptance gates.

Exact next task:
- Continue test-first into formal BOE/invoice lifecycle integration: add a failing test that a PlanningGroup-derived allotment linked through `BOEAllotmentAllocation` and invoice allocation preserves plan/group/import-item provenance and applies reservation-to-actual conversion without double counting under SYS-OD-002.

Resume commands:
- `cd /Users/drushahardiksottany/PycharmProjects/license-manager && git status --short`
- `cd backend && .venv/bin/python -m pytest apps/reconciliation/tests/test_allocation_service.py apps/reconciliation/tests/test_allotment_auto_link.py apps/allotment/tests/test_allocate_items_plan_line_balance.py -q`

## 2026-12-03 Codex continuation — formal BOE allocation provenance

Completed in this slice:
- Added PlanningGroup-derived allotment coverage for formal `BOEAllotmentAllocation` creation.
- Extended allotment-side allocation audit snapshots with `plan_line_id`, `planning_target_item_id`, `planning_group_id`, and `planning_group_item_id`.
- Preserved existing independent invoice-side and allotment-side BOE allocation ledgers and balance formulas.

Changed files in this slice:
- `backend/apps/reconciliation/services/allocation_service.py`
- `backend/apps/reconciliation/tests/test_allocation_service.py`
- execution/audit docs

Migrations:
- None created. `makemigrations --check --dry-run` reported `No changes detected`.

Verification evidence:
- Red: `cd backend && .venv/bin/python -m pytest apps/reconciliation/tests/test_allocation_service.py::BOEAllotmentAllocationTests::test_planning_group_allotment_allocation_snapshot_preserves_plan_provenance -q` failed with `KeyError: 'plan_line_id'`.
- Green: same command passed, 1 passed, exit 0.
- Regression: `cd backend && .venv/bin/python -m pytest apps/reconciliation/tests/test_allocation_service.py apps/reconciliation/tests/test_allotment_auto_link.py apps/allotment/tests/test_allocate_items_plan_line_balance.py -q && ruff check apps/reconciliation/services/allocation_service.py apps/reconciliation/tests/test_allocation_service.py apps/reconciliation/services/allotment_auto_link.py apps/reconciliation/tests/test_allotment_auto_link.py apps/allotment/api/serializers.py apps/allotment/tests/test_allocate_items_plan_line_balance.py && .venv/bin/python -m flake8 apps/reconciliation/services/allocation_service.py apps/reconciliation/tests/test_allocation_service.py apps/reconciliation/services/allotment_auto_link.py apps/reconciliation/tests/test_allotment_auto_link.py apps/allotment/api/serializers.py apps/allotment/tests/test_allocate_items_plan_line_balance.py --select=F821,F822,F823 && .venv/bin/python manage.py makemigrations --check --dry-run` → 62 passed, Ruff passed, Flake8 passed, no migrations, exit 0.

Review notes:
- Self-review found this is an audit evidence extension only. It does not alter remaining-balance calculation, allocation validation, reversal, or edit/supersede behavior.

Remaining incomplete requirements:
- SYS-OD-002 invoice/BOE greater-valid quantity precedence across full lifecycle remains to be verified and integrated with PlanningGroup-derived flows.
- Confirmation for all planning modes, concurrency, recalculation, pivots, frontend, exports, performance and full acceptance remain incomplete.

Exact next task:
- Run a broader focused backend regression for planning + allotment + reconciliation, then continue test-first into invoice/BOE quantity precedence and Plan Not Debited/recalculation integration.

## 2026-12-03 Codex continuation — focused backend regression checkpoint

Regression evidence:
- `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_groups.py apps/license/tests/test_planning_group_api.py apps/license/tests/test_planning_group_optimizer_adapter.py apps/license/tests/test_split_planning_optimizer.py apps/license/tests/test_planning_entitlement_service.py apps/allotment/tests/test_allocate_items_plan_line_balance.py apps/reconciliation/tests/test_allotment_auto_link.py apps/reconciliation/tests/test_allocation_service.py -q` → 122 passed in 55.56s, exit 0.

Current status:
- PlanningGroup preview/confirmation, live entitlement facade, allotment plan provenance, BOE exact auto-link provenance, and formal BOE-allotment allocation provenance have focused backend coverage.
- System remains NOT READY for owner acceptance. The full lifecycle, frontend, exports, recalculation, performance and final acceptance gates are still incomplete.

Exact next task:
- Continue with SYS-OD-002 invoice/BOE quantity precedence in the full lifecycle. Add a failing integration test that links a PlanningGroup-derived allotment to BOE and invoice/trade records where invoice and BOE quantities differ, verifies the greater valid normalized quantity is used once, preserves original quantities and provenance, and reports the mismatch without double-counting.

Resume commands:
- `cd /Users/drushahardiksottany/PycharmProjects/license-manager && git status --short`
- `cd backend && .venv/bin/python -m pytest apps/reconciliation/tests/test_allocation_service.py apps/reconciliation/tests/test_allotment_auto_link.py apps/allotment/tests/test_allocate_items_plan_line_balance.py -q`

## 2026-12-03 Codex continuation — SYS-OD-002 report selector integration verified

Implemented SYS-OD-002 read-only reconciliation report integration for formal invoice/BOE allocations. `qty_comparison()` now includes active, current `InvoiceBOEAllocation` rows even when the legacy `trade.boes` M2M is not populated, reports original invoice quantity, original BOE quantity, greater-valid `consumption_total`, `quantity_source`, and `quantity_mismatch`, and suppresses only duplicate legacy rows for the same trade. Unrelated legacy quantity mismatches remain visible. Source `LicenseTradeLine.qty_kg` and `RowDetails.qty` are preserved. No balance math, allocation validation, reversal, or migration behavior was changed.

Changed files in this milestone:
- `backend/apps/reconciliation/selectors.py`
- `backend/apps/reconciliation/tests/test_reconciliation.py`
- Prior SYS-OD-002 lifecycle evidence remains in `backend/apps/reconciliation/services/allocation_service.py` and `backend/apps/reconciliation/tests/test_allocation_service.py`.

Test-first evidence:
- Red: `cd backend && .venv/bin/python -m pytest apps/reconciliation/tests/test_reconciliation.py::QtyComparisonQueryTests::test_formal_invoice_boe_allocation_reports_greater_valid_quantity_evidence -q` initially failed with `AssertionError: 0 != 1`, proving the selector ignored formal allocations.
- Green focused: `cd backend && .venv/bin/python -m pytest apps/reconciliation/tests/test_reconciliation.py::QtyComparisonQueryTests::test_formal_invoice_boe_allocation_reports_greater_valid_quantity_evidence apps/reconciliation/tests/test_reconciliation.py::QtyComparisonQueryTests::test_formal_quantity_rows_do_not_hide_unrelated_legacy_quantity_mismatches -q` → 2 passed in 32.86s, exit 0.
- Related regression and checks: `cd backend && .venv/bin/python -m pytest apps/reconciliation/tests/test_reconciliation.py apps/reconciliation/tests/test_allocation_service.py apps/license/tests/test_sale_trade_quantity_consumption.py apps/license/tests/test_quantity_parity.py apps/license/tests/test_boe_invoice_representation.py -q && ruff check apps/reconciliation/selectors.py apps/reconciliation/tests/test_reconciliation.py apps/reconciliation/services/allocation_service.py apps/reconciliation/tests/test_allocation_service.py && .venv/bin/python -m flake8 apps/reconciliation/selectors.py apps/reconciliation/tests/test_reconciliation.py apps/reconciliation/services/allocation_service.py apps/reconciliation/tests/test_allocation_service.py --select=F821,F822,F823 && .venv/bin/python manage.py makemigrations --check --dry-run` → 91 passed in 55.22s, Ruff passed, Flake8 F821/F822/F823 passed, no migrations, exit 0.

Review notes:
- Self-review checked SYS-OD-002 Option B behavior, source quantity preservation, no double-counting in `ItemBalanceCalculator`, API/report compatibility, and legacy mismatch visibility. No Critical or Important findings remain for this slice.
- Limitation retained for later lifecycle work: formal quantity report rows are allocation-pair evidence. Broader aggregate dashboards, frontend presentation, exports, partial/multiple invoice UI flows, automatic recalculation and final acceptance remain incomplete.

Current status:
- SYS-OD-002 backend allocation audit evidence and reconciliation selector evidence are implemented and focused-regression verified. The full ERP remains NOT READY because frontend, exports, all planning modes, confirmation concurrency/idempotency hardening, recalculation, pivots, performance and full acceptance gates remain open.

Exact next task:
- Continue the autonomous loop into the next incomplete backend dependency: inspect remaining planning confirmation/idempotency/stale-preview implementation and add failing tests for the highest-risk unverified gap that is not already covered by the current SYS-OD-002 regressions.

## 2026-12-03 Codex continuation — PlanningGroup confirmation stale-preview gate verified

Implemented an additional stale-preview protection gate for PlanningGroup confirmation. Confirmation now requires a `preview_fingerprint` from the preview endpoint instead of allowing a direct confirm request to silently generate and confirm a fresh server-side preview. This closes the bypass where a user could confirm without proving which preview was reviewed. The preview fingerprint material now excludes volatile `calculated_at` provenance so identical material inputs produce a reproducible fingerprint across preview and confirm while the response payload can still display live provenance.

Changed files in this milestone:
- `backend/apps/license/api/views/planning_group.py`
- `backend/apps/license/tests/test_planning_group_api.py`

Test-first evidence:
- Red: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_group_api.py::test_planning_group_confirm_requires_preview_fingerprint -q` failed with status 201 instead of 400, proving direct confirmation bypassed preview-fingerprint validation.
- Intermediate diagnostic: after requiring the fingerprint, existing confirmation/idempotency tests failed with `STALE_PREVIEW` because the fingerprint included volatile `calculated_at`. Root cause was traced to `_preview_material()` hashing unsanitized provenance.
- Green focused: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_group_api.py::test_planning_group_confirm_requires_preview_fingerprint apps/license/tests/test_planning_group_api.py::test_planning_group_api_confirms_live_preview_into_plan_lines_with_provenance apps/license/tests/test_planning_group_api.py::test_planning_group_confirm_retries_same_idempotency_key_without_duplicate_plan_lines apps/license/tests/test_planning_group_api.py::test_planning_group_confirm_rejects_same_idempotency_key_with_different_payload apps/license/tests/test_planning_group_api.py::test_planning_group_confirm_rejects_stale_preview_fingerprint_after_balance_change -q` → 5 passed in 33.39s, exit 0.
- Related planning regression and checks: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_group_api.py apps/license/tests/test_planning_group_optimizer_adapter.py apps/license/tests/test_planning_entitlement_service.py -q && ruff check apps/license/api/views/planning_group.py apps/license/tests/test_planning_group_api.py apps/license/services/planning_group_optimizer.py && .venv/bin/python -m flake8 apps/license/api/views/planning_group.py apps/license/tests/test_planning_group_api.py apps/license/services/planning_group_optimizer.py --select=F821,F822,F823 && .venv/bin/python manage.py makemigrations --check --dry-run` → 25 passed in 34.01s, Ruff passed, Flake8 F821/F822/F823 passed, no migrations, exit 0.

Review notes:
- Self-review checked stale-preview semantics, idempotency retry behavior, conflict behavior, request fingerprint stability and migration impact. No Critical or Important findings remain for this slice.
- API behavior intentionally changed for this incomplete V5 workflow: clients must call preview first and send `input_fingerprint` as `preview_fingerprint` to confirm. Existing backend tests were updated to follow that workflow. Frontend confirmation behavior still needs to be verified and updated if it does not send the fingerprint.

Current status:
- PlanningGroup VALUE_OPTIMIZATION confirmation has stronger stale-preview validation and reproducible input fingerprints. The full ERP remains NOT READY because all planning modes, frontend confirmation retry/stale handling, direct-sale source integration, recalculation, pivots, exports, performance and final acceptance remain incomplete.

Exact next task:
- Inspect the React PlanningGroup confirmation workflow and API client usage. Add or update frontend tests so confirmation sends the preview `input_fingerprint`, handles `PREVIEW_FINGERPRINT_REQUIRED`, stale `STALE_PREVIEW`, and idempotent retry responses without fake success states.

## 2026-12-03 Codex continuation — PlanningGroup all-mode backend preview/confirmation path verified

Implemented backend PlanningGroup preview/confirmation routing for all configured modes:
- `VALUE_OPTIMIZATION` continues to use the existing value optimizer.
- `QUANTITY_SPLIT`, `FIXED_RATE_SPLIT`, and `FLEXIBLE_RATE_SPLIT` now use the existing pure split optimizer and persist resulting plan lines through the same confirmation/idempotency/stale-preview path.
- `PRIORITY_BASED_QUANTITY` now allocates deterministically by configured PlanningGroupItem priority, respecting live entitlement max quantity, requested quantity, CIF budget, and configured member rate.

The API no longer rejects non-`VALUE_OPTIMIZATION` groups at preview/confirm. Confirmed plan rows continue to carry PlanningGroup, PlanningGroupItem, canonical item, import item and provenance through the existing `LicenseItemPlan` persistence path.

Changed files in this milestone:
- `backend/apps/license/services/planning_group_optimizer.py`
- `backend/apps/license/api/views/planning_group.py`
- `backend/apps/license/tests/test_planning_group_api.py`

Test-first evidence:
- Red: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_group_api.py::test_planning_group_api_previews_and_confirms_quantity_split_mode -q` failed because preview returned a 400 response without `input_fingerprint`, proving non-value modes were rejected.
- Green: same command passed, 1 passed in 33.39s, exit 0.
- Red: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_group_api.py::test_planning_group_api_previews_and_confirms_priority_based_quantity_mode -q` failed because preview returned a 400 response without `input_fingerprint`, proving priority mode was still unsupported.
- Green: same command passed, 1 passed in 33.25s, exit 0.
- Related planning regression and checks: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_group_api.py apps/license/tests/test_planning_group_optimizer_adapter.py apps/license/tests/test_split_planning_optimizer.py apps/license/tests/test_planning_groups.py -q && ruff check apps/license/services/planning_group_optimizer.py apps/license/api/views/planning_group.py apps/license/tests/test_planning_group_api.py apps/license/tests/test_split_planning_optimizer.py apps/license/tests/test_planning_groups.py && .venv/bin/python -m flake8 apps/license/services/planning_group_optimizer.py apps/license/api/views/planning_group.py apps/license/tests/test_planning_group_api.py apps/license/tests/test_split_planning_optimizer.py apps/license/tests/test_planning_groups.py --select=F821,F822,F823 && .venv/bin/python manage.py makemigrations --check --dry-run` → 57 passed in 35.11s, Ruff passed, Flake8 F821/F822/F823 passed, no migrations, exit 0.

Review notes:
- Self-review checked mode routing, provenance continuity, deterministic Decimal quantization, no new migrations, and no replacement of the pure split optimizer. No Critical or Important findings remain for this slice.
- Limitation retained for later work: API-level tests now cover value optimization, quantity split and priority quantity. Fixed/flexible API paths share the split adapter and are covered by pure optimizer tests, but still need dedicated API lifecycle tests, frontend workflows and export reconciliation before final acceptance.

Current status:
- PlanningGroup backend preview/confirmation is no longer limited to `VALUE_OPTIMIZATION`. The full ERP remains NOT READY because frontend workspace, direct-sale source completeness, allotment idempotency, BOE/invoice lifecycle UI, recalculation, pivots, exports, performance and full acceptance gates remain open.

Exact next task:
- Add dedicated API lifecycle tests for `FIXED_RATE_SPLIT` and `FLEXIBLE_RATE_SPLIT` confirmations, then continue to frontend PlanningGroup workspace/API integration so preview fingerprints, stale conflicts and idempotent retry behavior are exercised from the UI.


## 2026-12-03 Codex continuation — PlanningGroup fixed/flexible API lifecycle coverage verified

Implemented dedicated API lifecycle coverage for `FIXED_RATE_SPLIT` and `FLEXIBLE_RATE_SPLIT` planning groups. The adapter now resolves inherited group-level fixed and flexible rates/bounds for active PlanningGroupItem rows, so group-level owner configuration is reflected in preview allocations and persisted `LicenseItemPlan` rows. Flexible rate mode accepts a below-USD-3 minimum rate when policy/configuration allows it. Existing preview fingerprint, idempotency retry, stale-preview rejection, deterministic provenance and `LicenseItemPlan` persistence paths are reused.

Changed files in this milestone:
- `backend/apps/license/services/planning_group_optimizer.py`
- `backend/apps/license/tests/test_planning_group_api.py`

Test-first evidence:
- Red: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_group_api.py::test_planning_group_api_fixed_rate_split_inherits_group_rate_and_idempotently_confirms apps/license/tests/test_planning_group_api.py::test_planning_group_api_flexible_rate_split_inherits_group_bounds_allows_below_three_and_rejects_stale_preview -q` failed with both allocations reporting rate `0.00` instead of inherited `1.70` and `1.20`.
- Green focused: same command passed, 2 passed in 32.67s, exit 0.
- Related planning regression and checks: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_group_api.py apps/license/tests/test_planning_group_optimizer_adapter.py apps/license/tests/test_split_planning_optimizer.py apps/license/tests/test_planning_groups.py -q && ruff check apps/license/services/planning_group_optimizer.py apps/license/api/views/planning_group.py apps/license/tests/test_planning_group_api.py apps/license/tests/test_split_planning_optimizer.py apps/license/tests/test_planning_groups.py && .venv/bin/python -m flake8 apps/license/services/planning_group_optimizer.py apps/license/api/views/planning_group.py apps/license/tests/test_planning_group_api.py apps/license/tests/test_split_planning_optimizer.py apps/license/tests/test_planning_groups.py --select=F821,F822,F823 && .venv/bin/python manage.py makemigrations --check --dry-run` → 59 passed in 36.63s, Ruff passed, Flake8 F821/F822/F823 passed, no migrations, exit 0.

Review notes:
- Self-review checked that the implementation changes only group/member rate resolution in the PlanningGroup adapter, keeps Decimal arithmetic, does not alter persistence schema, does not bypass preview fingerprint validation, and preserves existing member-level fixed/flexible overrides. No Critical or Important findings remain for this slice.
- No production deployment, push, merge, rebase or production/shared database operation was performed.

Current status:
- PlanningGroup backend API acceptance now has direct lifecycle tests for all five modes. The full ERP remains NOT READY because frontend PlanningGroup workspace, direct-sale source completeness, allotment idempotency/concurrency hardening, full BOE/invoice/trade reconciliation UI, ledgers, Plan Not Debited, recalculation, pivots, exports, performance and full acceptance gates remain open.

Exact next task:
- Inspect the existing frontend API/client routing and React design-system patterns, then add a real PlanningGroup frontend workspace that lists groups, previews allocations, sends `preview_fingerprint` on confirmation, handles `PREVIEW_FINGERPRINT_REQUIRED` and `STALE_PREVIEW`, and shows confirmation history without fake data or inert controls.


## 2026-12-03 Codex continuation — PlanningGroup frontend preview/confirmation workspace introduced

Implemented the first real API-backed PlanningGroup frontend workspace. The workspace lists active PlanningGroups, displays the selected group, accepts total quantity/CIF inputs, calls the preview endpoint, displays allocation rows and the returned `input_fingerprint`, confirms by sending that fingerprint as `preview_fingerprint`, and surfaces stale-preview/API errors without showing a fake success state. It is wired to `/planning-groups` behind the existing `LICENSE_MANAGER` route guard and added to the main route config.

Changed files in this milestone:
- `frontend/src/api/planningGroupApi.ts`
- `frontend/src/api/index.ts`
- `frontend/src/pages/planning-groups/PlanningGroupWorkspace.tsx`
- `frontend/src/pages/planning-groups/PlanningGroupWorkspace.test.tsx`
- `frontend/src/routes/AppRoutes.tsx`
- `frontend/src/routes/config.ts`

Test-first evidence:
- Red: `cd frontend && npm test -- PlanningGroupWorkspace.test.tsx` failed because `./PlanningGroupWorkspace` did not exist.
- Green focused: `cd frontend && npm test -- PlanningGroupWorkspace.test.tsx` → 1 test file passed, 2 tests passed, exit 0.
- Frontend typecheck: `cd frontend && npm run typecheck` → exit 0.
- Frontend lint on touched files: `cd frontend && npx eslint src/api/planningGroupApi.ts src/pages/planning-groups/PlanningGroupWorkspace.tsx src/pages/planning-groups/PlanningGroupWorkspace.test.tsx src/routes/AppRoutes.tsx src/routes/config.ts` → exit 0.

Review notes:
- Self-review checked that the UI uses real `planning-groups/`, `planning-groups/:id/preview/`, and `planning-groups/:id/confirm/` calls through the central axios client, preserves the preview-fingerprint confirmation contract, does not use fake/demo data, and keeps route authorization aligned with existing license-manager planning access.
- Limitations retained for later work: this is a first vertical frontend workspace. It does not yet include full member management, editing group definitions, confirmation history API display, pagination/sorting, Playwright coverage, exports, or reconciliation dashboard integration.
- No production deployment, push, merge, rebase or production/shared database operation was performed.

Current status:
- PlanningGroup backend all-mode API coverage and a frontend preview/confirm workflow are implemented and focused-verified. The full ERP remains NOT READY because direct-sale source completeness, allotment idempotency/concurrency hardening, full BOE/invoice/trade reconciliation UI, ledgers, Plan Not Debited, automatic recalculation, pivots, exports, performance and full acceptance gates remain open.

Exact next task:
- Resume at direct-sale source completeness for SYS-OD-001. Inspect direct-sale/trade source models and balance services, add failing tests showing missing source data is not silently treated as verified zero, then connect verified direct-sale quantity into available quantity without double-counting BOE-linked sales or formal invoice/BOE allocations.

## 2026-12-03 SYS-OD-001 direct-sale source completeness slice

- Current branch verified as `feature/v5`; worktree was already dirty with substantial modified and untracked backend, frontend and documentation work. No reset, clean, stash, rebase, merge, push, deployment or production/shared database action was performed.
- Implemented direct-sale source completeness evidence for the planning entitlement facade without adding a second direct-sale source of truth.
- `PlanningEntitlementService` now consumes `ItemBalanceCalculator.direct_sale_source_evidence()` so planning direct-sale quantity/CIF uses the same BOE/allocation-aware SALE-line population as the balance engine.
- Added explicit `direct_sale_source_status` values on planning entitlement results: `VERIFIED_ZERO`, `VERIFIED_SOURCE_ROWS`, and `INCOMPLETE`.
- Missing direct-sale source coverage is now surfaced when stored import-item availability differs from the canonical recalculation and no traceable direct-sale source rows exist. This avoids treating missing/unavailable source data as verified zero.
- Source references now include direct-sale line IDs and trade IDs in `source_transaction_refs`.
- Changed files in this slice: `backend/apps/license/services/balance_calculator.py`, `backend/apps/license/services/planning_entitlement.py`, `backend/apps/license/tests/test_planning_entitlement_service.py`, plus this execution log and audit status documents.
- Tests executed:
  - RED before implementation: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_entitlement_service.py::test_entitlement_marks_missing_direct_sale_source_when_cached_balance_implies_untraced_consumption apps/license/tests/test_planning_entitlement_service.py::test_entitlement_verified_zero_direct_sale_has_explicit_source_status -q` exited 1 with 2 failed because `PlanningEntitlementResult` had no `direct_sale_source_status`.
  - GREEN after implementation: same command exited 0 with 2 passed.
  - Related regression: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_entitlement_service.py apps/license/tests/test_sale_trade_quantity_consumption.py apps/license/tests/test_quantity_parity.py -q` exited 0 with 37 passed.
  - Static checks: `cd backend && ruff check apps/license/services/balance_calculator.py apps/license/services/planning_entitlement.py apps/license/tests/test_planning_entitlement_service.py && .venv/bin/python -m flake8 apps/license/services/balance_calculator.py apps/license/services/planning_entitlement.py apps/license/tests/test_planning_entitlement_service.py --select=F821,F822,F823` exited 0.
  - Migration consistency: `cd backend && .venv/bin/python manage.py makemigrations --check --dry-run` exited 0 with no changes detected.
- Review notes: the implementation is additive and uses the existing balance-engine direct-sale query. It does not create transactions, infer missing rows as zero, or overwrite original source quantities. `balance_calculator.py` already contained unrelated prior dirty-worktree changes, including `calculate_financial_balance_for_licenses(..., purchase_credit_map=None)`; those were preserved and not reclassified as this slice's work.
- Remaining SYS-OD-001 work: expose source completeness in relevant APIs/UI beyond planning entitlement, add stale-cache reconciliation workflow, duplicate-source exception reporting, and broader direct-sale reversal/correction coverage.
- Next exact task: continue with allotment idempotency and concurrency hardening unless the direct-sale API/UI exposure is selected as the next smallest independent vertical slice.

## 2026-12-03 allotment allocation idempotency slice

- Implemented durable idempotency for `POST /api/allotment-actions/{id}/allocate-items/` using the `Idempotency-Key` header or `idempotency_key` request body field.
- Added `AllotmentActionRequest` as a database-backed idempotency ledger with a unique `(allotment, action, idempotency_key)` constraint and stored request fingerprint/response payload.
- Replayed identical allocation requests now return the original response without increasing `AllotmentItems.qty` or `cif_fc` again.
- Replayed keys with a different request fingerprint return `409 IDEMPOTENCY_KEY_CONFLICT`.
- Migration created: `backend/apps/allotment/migrations/0017_allotmentactionrequest.py`.
- Changed files in this slice: `backend/apps/allotment/models/core.py`, `backend/apps/allotment/models/__init__.py`, `backend/apps/allotment/api/views_actions.py`, `backend/apps/allotment/tests/test_module3_allocation_scenarios.py`, `backend/apps/allotment/migrations/0017_allotmentactionrequest.py`, plus durable docs.
- Tests executed:
  - RED after correcting test setup: `cd backend && .venv/bin/python -m pytest apps/allotment/tests/test_module3_allocation_scenarios.py::TestCanonicalAllocationScenarios::test_24_idempotency_key_replay_returns_original_allocation_without_double_reserving -q` exited 1 because replay doubled the row from `50.000` to `100.000`.
  - GREEN: same command exited 0 with 1 passed.
  - Related regression: `cd backend && .venv/bin/python -m pytest apps/allotment/tests/test_module3_allocation_scenarios.py -q` exited 0 with 29 passed in 314.37s.
  - Static checks: `cd backend && ruff check apps/allotment/api/views_actions.py apps/allotment/models/core.py apps/allotment/models/__init__.py apps/allotment/tests/test_module3_allocation_scenarios.py && .venv/bin/python -m flake8 apps/allotment/api/views_actions.py apps/allotment/models/core.py apps/allotment/models/__init__.py apps/allotment/tests/test_module3_allocation_scenarios.py --select=F821,F822,F823` exited 0.
  - Migration consistency: `cd backend && .venv/bin/python manage.py makemigrations --check --dry-run` exited 0 with no changes detected.
- Review notes: the idempotency record is locked inside the same transaction after locking the parent allotment, preserving the existing deterministic allocation serialization boundary. The replay response is returned only after a completed response payload/status exists, so an interrupted transaction does not certify a partial allocation.
- Remaining allotment work: add focused conflict-key coverage, expand concurrent idempotent retry coverage, cancellation/reversal lifecycle coverage, and reconciliation of planned versus allotted versus BOE-debited quantity/CIF.
- Next exact task: add idempotency conflict and concurrent same-key retry regression, then continue to cancellation/reversal and BOE conversion coverage.

### 2026-12-03 allotment idempotency follow-up verification

- Additional related regression: `cd backend && .venv/bin/python -m pytest apps/allotment/tests/test_allocate_items_plan_line_balance.py apps/allotment/tests/test_available_licenses_plan_mode.py -q` exited 0 with 34 passed in 42.82s.
- Refactored `_idempotency_key()` for readability after the green tests. Static recheck: `cd backend && ruff check apps/allotment/api/views_actions.py && .venv/bin/python -m flake8 apps/allotment/api/views_actions.py --select=F821,F822,F823` exited 0.
- Review note: the visible `git diff` for `backend/apps/allotment/api/views_actions.py` also contains pre-existing changes from prior work in this dirty checkout, including public `parse_condition_percentage` usage and plan-line provenance in response payloads. Those were preserved, not reimplemented in this segment.

## Execution update — 2026-12-04 10:42 IST — SYS-OD-001 direct-sale source completeness API/UI surfacing

| Field | Evidence |
|---|---|
| Feature | PlanningGroup preview provenance and frontend visibility for direct-sale source completeness. |
| Status | Verified focused slice. System remains NOT READY. |
| Root cause | `PlanningEntitlementResult` carried `direct_sale_source_status`, warnings, and source refs, but optimizer/API preview provenance and the PlanningGroup UI did not expose that evidence. |
| Implementation | `PlanningEntitlementResult.as_optimizer_entitlement()` now includes `source_transaction_refs`; `PlanningGroupOptimizer` carries direct-sale source status, warnings, and source refs into allocation provenance for all live modes; `PlanningGroupWorkspace` renders direct-sale source completeness badges from allocation provenance. |
| Database | No model change. `makemigrations --check --dry-run` reported no changes. |
| Tests | RED backend API test failed with missing `direct_sale_source_status`; RED frontend test failed with missing “Direct-sale source incomplete” text. GREEN verification: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_entitlement_service.py apps/license/tests/test_planning_group_api.py -q` → 28 passed, exit 0. `cd frontend && npm test -- --run src/pages/planning-groups/PlanningGroupWorkspace.test.tsx` → 3 passed, exit 0. |
| Static/type checks | `cd backend && ruff check apps/license/services/planning_entitlement.py apps/license/services/planning_group_optimizer.py apps/license/api/views/planning_group.py apps/license/tests/test_planning_group_api.py && .venv/bin/python -m flake8 apps/license/services/planning_entitlement.py apps/license/services/planning_group_optimizer.py apps/license/api/views/planning_group.py apps/license/tests/test_planning_group_api.py --select=F821,F822,F823` → passed, exit 0. `cd frontend && npm run typecheck -- --pretty false` → passed, exit 0. |
| Review | Second-pass review found the slice additive and provenance-only. It does not alter quantity/CIF calculation, source row selection, or permissions. |
| Remaining | Direct-sale exception workspace category, duplicate-source exception reporting, stale cached balance reconciliation workflow, reversals/corrections coverage, broader UI surfacing outside PlanningGroup, and full acceptance gates remain pending. |
| Next action | Continue SYS-OD-001 by adding missing-direct-sale-source exception reporting to the reconciliation/exception workspace, then continue allotment idempotency conflict/concurrency tests. |

## Execution update — 2026-12-04 10:50 IST — SYS-OD-001 missing direct-sale-source reconciliation queue

| Field | Evidence |
|---|---|
| Feature | Reconciliation exception category for missing direct-sale source coverage. |
| Status | Verified focused backend slice. System remains NOT READY. |
| Root cause | Direct-sale source completeness was available in planning entitlement evidence, but reconciliation had no actionable queue or summary count for import items where stored availability differs from canonical recalculation and no direct-sale source rows exist. |
| Implementation | Added `reconciliation.selectors.missing_direct_sale_source()` using `PlanningEntitlementService`; added `GET /api/reconciliation/missing-direct-sale-source/`; added `missing_direct_sale_source` to reconciliation summary. Rows include licence, import item, canonical item, HSN, stored versus canonical availability, direct-sale source status, reason, recommended action, warnings, and source refs. |
| Database | No model change. `makemigrations --check --dry-run` reported no changes. |
| Tests | RED tests failed with missing selector/route. GREEN verification: `cd backend && .venv/bin/python -m pytest apps/reconciliation/tests/test_reconciliation.py::MissingDirectSaleSourceQueryTests apps/reconciliation/tests/test_reconciliation.py::SummaryQueryTests -q` → 4 passed, exit 0. Related regression: `cd backend && .venv/bin/python -m pytest apps/reconciliation/tests/test_reconciliation.py -q` → 29 passed, exit 0. |
| Static/type checks | `cd backend && ruff check apps/reconciliation/selectors.py apps/reconciliation/api/views.py apps/reconciliation/tests/test_reconciliation.py && .venv/bin/python -m flake8 apps/reconciliation/selectors.py apps/reconciliation/api/views.py apps/reconciliation/tests/test_reconciliation.py --select=F821,F822,F823` → passed, exit 0. |
| Review | Second-pass review found the selector reuses the canonical planning entitlement service and does not infer direct-sale quantities. It is read-only and permission-gated by existing `ReconciliationPermission`. Performance is acceptable for focused correctness but may need batching/caching before large-data acceptance because it evaluates entitlement per import item. |
| Remaining | Frontend tab/card for the new queue remains to be added; duplicate-source exception reporting, stale cached balance reconciliation workflow, reversals/corrections coverage, and broad acceptance gates remain pending. |
| Next action | Add the ReconciliationPanel frontend tab/card for `missing-direct-sale-source`, then continue duplicate-source and stale-cache reconciliation coverage. |

## Execution update — 2026-12-04 10:52 IST — ReconciliationPanel missing direct-sale-source frontend workspace

| Field | Evidence |
|---|---|
| Feature | Frontend ReconciliationPanel tab/workspace for `GET /api/reconciliation/missing-direct-sale-source/`. |
| Status | Verified focused frontend integration slice. System remains NOT READY. |
| Backend contract used | `GET /api/reconciliation/missing-direct-sale-source/`; DRF page envelope `{count,next,previous,results}`; summary field `missing_direct_sale_source`; row fields `exception_type`, optional `id`, `import_item_id`, `license_id`, `license_number`, `sr_number_label`, `canonical_item_id`, `canonical_item_name`, `hsn`, optional `description`, optional `quantity_unit`, `stored_available_quantity`, `canonical_available_quantity`, `stored_available_cif`, `canonical_available_cif`, optional `direct_sale_quantity`, optional `direct_sale_cif`, `direct_sale_source_status`, `reason`, `recommended_action`, `warnings`, `source_transaction_refs`. |
| Implementation | Added a typed, contract-validating missing direct-sale-source tab with summary count visibility through the existing `StatCard`, paginated queue table, source completeness badges, stored/canonical quantity labels, mathematically valid difference only when both values exist, unknown-value dash placeholders, expandable record details, traceable source refs, permission/error state, retry, loading skeleton, empty state, and real licence/import-item links only when `license_id` is present. No fake resolution actions were added. |
| Files changed | `frontend/src/pages/ReconciliationPanel.smoke.test.tsx`, `frontend/src/pages/reconciliation/MissingDirectSaleSourceTab.tsx`, `frontend/src/pages/reconciliation/useReconTabQuery.ts`. Note: `MissingDirectSaleSourceTab.tsx` was already untracked in the dirty handoff and remains part of this feature's working tree state. |
| Tests | RED before implementation: `cd frontend && npm test -- --run src/pages/ReconciliationPanel.smoke.test.tsx` exited 1 with 4 failed and 1 passed because the queue lacked contract labels, details, safe malformed-response handling, and retry. GREEN focused: same command exited 0 with 5 passed. Related frontend regression: `cd frontend && npm test -- --run src/pages/ReconciliationPanel.smoke.test.tsx src/pages/planning-groups/PlanningGroupWorkspace.test.tsx` exited 0 with 8 passed. Backend contract regression: `cd backend && .venv/bin/python -m pytest apps/reconciliation/tests/test_reconciliation.py::MissingDirectSaleSourceQueryTests apps/reconciliation/tests/test_reconciliation.py::SummaryQueryTests -q` exited 0 with 4 passed. |
| Static/type checks | `cd frontend && npm run typecheck` exited 0. `cd frontend && npm run lint -- src/pages/ReconciliationPanel.tsx src/pages/ReconciliationPanel.smoke.test.tsx src/pages/reconciliation/MissingDirectSaleSourceTab.tsx src/pages/reconciliation/useReconTabQuery.ts` exited 0 with 20 existing warnings and 0 errors. |
| Review | Self-review found no frontend calculation override, no invented source fields, no client-side full-dataset filters, and no resolution action. Independent reviewer is running for this slice and must be checked before the next SYS-OD-001 backend slice is marked reviewed. |
| Remaining | Duplicate-source exception reporting, stale cached balance reconciliation workflow, direct-sale reversal/correction lifecycle coverage, full frontend regression, critical Playwright journeys, and full ERP acceptance gates remain pending. |
| Next action | Continue SYS-OD-001 with duplicate direct-sale source detection. Start from `backend/apps/license/services/balance_calculator.py`, `backend/apps/reconciliation/selectors.py`, `backend/apps/reconciliation/tests/test_reconciliation.py`, and direct-sale trade/allocation models; add RED backend tests before implementing duplicate-source classification. |

<!-- CHECKPOINT:management-command-audit:BEGIN -->
**Management command audit — IN PROGRESS (2026-12-04)**
- Verified repo `/Users/drushahardiksottany/PycharmProjects/license-manager` on `feature/v5`; dirty baseline recorded before edits. No reset, clean, stash, push, deploy or production DB action.
- Discovered 84 project command package files under `backend/apps/**/management/commands`; 83 executable project commands plus private helper `_item_linking.py`. All 83 `manage.py <command> --help` checks exited 0; raw evidence in `docs/audit/.management_command_help_raw.json`.
- Required docs created/updated: `docs/audit/MANAGEMENT_COMMAND_INVENTORY.md`, `MANAGEMENT_COMMAND_TEST_MATRIX.md`, `MANAGEMENT_COMMAND_CONSOLIDATION.md`, `MANAGEMENT_COMMAND_REMOVAL_REGISTER.md`, `MANAGEMENT_COMMAND_ACCEPTANCE.md`.
- Consolidation implemented: `compare_sion_planner` and `compare_all_sion_planners` now share `latest_planning_profile_for_norm` and `count_shadow_differences` in `apps/license/services/sion_shadow_comparison.py`; public command names preserved.
- Tests: SION focused 8 passed; command help registry 83 passed; existing command-focused regression sweep 184 passed.
- Remaining: fixture-backed execution for commands without direct tests; output/stderr/DB-effect evidence expansion; full backend gate, lint, migration check after further cleanup.
<!-- CHECKPOINT:management-command-audit:END -->

## Execution update — 2026-12-04 10:57 IST — Missing direct-sale source review fixes

| Field | Evidence |
|---|---|
| Scope | Closed independent review findings for the ReconciliationPanel missing-direct-sale-source frontend slice. |
| Changes | `MissingDirectSaleSourceTab.tsx` now formats Decimal strings with scaled `BigInt` display arithmetic, labels `VERIFIED_SOURCE_ROWS`, and removes the unsupported `item` query parameter from the import-item drilldown link. `ReconciliationPanel.smoke.test.tsx` now covers large precise Decimal values and the supported import-item route. |
| Review findings resolved | Summary contract expected `duplicate_sources` was already fixed. Decimal precision no longer goes through JavaScript `Number`. Status label support includes `VERIFIED_SOURCE_ROWS`. Import-item navigation now uses the existing licence overview items tab route only. |
| RED evidence | `cd frontend && npm test -- --run src/pages/ReconciliationPanel.smoke.test.tsx` exited 1 before the fix because the large Decimal value rendered through `Number` and the import-item link still contained the unsupported `item` parameter. |
| GREEN evidence | `cd frontend && npm test -- --run src/pages/ReconciliationPanel.smoke.test.tsx` exited 0 with 7 passed. `(cd frontend && npm run typecheck)` exited 0. `(cd frontend && npm run lint -- src/pages/ReconciliationPanel.tsx src/pages/ReconciliationPanel.smoke.test.tsx src/pages/reconciliation/MissingDirectSaleSourceTab.tsx src/pages/reconciliation/DuplicateSourcesTab.tsx src/pages/reconciliation/useReconTabQuery.ts)` exited 0 with 20 existing warnings and 0 errors. `(cd backend && TEST_DB_NAME=test_lmanagement_recon_directsale .venv/bin/python -m pytest apps/reconciliation/tests/test_reconciliation.py::DuplicateSourceQueryTests apps/reconciliation/tests/test_reconciliation.py::MissingDirectSaleSourceQueryTests apps/reconciliation/tests/test_reconciliation.py::SummaryQueryTests -q)` exited 0 with 8 passed in 37.91s. |
| Remaining | ERP remains NOT READY. Continue duplicate-source detection beyond current duplicate trade source reference and duplicate formal invoice/BOE allocation coverage, then stale cached balance reconciliation and SYS-OD-001 closure. |
| Next action | Inspect current duplicate-source selector/model coverage and add the next RED regression for authoritative source-line/effective-movement/conflicting-relationship duplicates. |

## Execution update — 2026-12-04 11:03 IST — Duplicate source-line detection and stale cached balance workspace

| Field | Evidence |
|---|---|
| Scope | Continued SYS-OD-001 closure after the missing direct-sale-source review fixes. |
| Duplicate-source change | Added deterministic detection for duplicate sale source-line identities using `LicenseTradeLine.transaction_pair_uuid` scoped to sale consumption lines and licence item. Legitimate sale/purchase counterpart lines sharing the same UUID remain unflagged. Existing duplicate source document and duplicate active formal invoice/BOE allocation coverage was preserved. |
| Stale-cache change | Added a native ReconciliationPanel `Stale Cached Balances` summary card and tab backed by `GET reconciliation/stale-cached-balances/`. The tab displays original, debited, allotted, direct-sale, stored and canonical quantities, discrepancy difference, source completeness, warnings, and a real dry-run button calling `POST reconciliation/reconcile-cached-balance/` with `dry_run: true`. |
| RED evidence | Duplicate source-line test initially failed with `0 != 1` for the expected missing `DUPLICATE_TRADE_SOURCE_LINE` row. Stale-cache frontend smoke test initially failed because no `Stale Cached Balances` tab existed. |
| GREEN evidence | `cd backend && TEST_DB_NAME=test_lmanagement_dup_source_line .venv/bin/python -m pytest apps/reconciliation/tests/test_reconciliation.py::DuplicateSourceQueryTests::test_detects_duplicate_sale_source_line_identity apps/reconciliation/tests/test_reconciliation.py::DuplicateSourceQueryTests::test_legitimate_sale_purchase_counterpart_lines_are_not_duplicate_source_lines -q` exited 0 with 2 passed. `cd backend && TEST_DB_NAME=test_lmanagement_dup_source_full .venv/bin/python -m pytest apps/reconciliation/tests/test_reconciliation.py::DuplicateSourceQueryTests -q` exited 0 with 6 passed, with coverage parse warnings from shared `.coverage`. `cd backend && ruff check apps/reconciliation/selectors.py apps/reconciliation/tests/test_reconciliation.py && .venv/bin/python -m flake8 apps/reconciliation/selectors.py apps/reconciliation/tests/test_reconciliation.py --select=F821,F822,F823` exited 0. `cd frontend && npm test -- --run src/pages/ReconciliationPanel.smoke.test.tsx` exited 0 with 8 passed. `(cd frontend && npm run typecheck)` exited 0. `(cd frontend && npm run lint -- src/pages/ReconciliationPanel.tsx src/pages/ReconciliationPanel.smoke.test.tsx src/pages/reconciliation/MissingDirectSaleSourceTab.tsx src/pages/reconciliation/DuplicateSourcesTab.tsx src/pages/reconciliation/StaleCachedBalancesTab.tsx src/pages/reconciliation/useReconTabQuery.ts)` exited 0 with 20 existing warnings and 0 errors. `(cd backend && TEST_DB_NAME=test_lmanagement_stale_cached .venv/bin/python -m pytest apps/reconciliation/tests/test_reconciliation.py::StaleCachedBalanceReconciliationTests apps/reconciliation/tests/test_reconciliation.py::DuplicateSourceQueryTests apps/reconciliation/tests/test_reconciliation.py::SummaryQueryTests -q)` exited 0 with 12 passed in 36.23s. |
| Files changed in this slice | `backend/apps/reconciliation/selectors.py`, `backend/apps/reconciliation/tests/test_reconciliation.py`, `frontend/src/pages/ReconciliationPanel.tsx`, `frontend/src/pages/ReconciliationPanel.smoke.test.tsx`, `frontend/src/pages/reconciliation/StaleCachedBalancesTab.tsx`, plus durable audit/status docs. |
| Remaining | ERP remains NOT READY. SYS-OD-001 still needs broader duplicate-source classifications for conflicting source identities and duplicate reversal/correction evidence, apply-action UI with operator reason if required, direct-sale lifecycle coverage across creation/linkage/partial/reversal/correction/BOE/formal allocation, full backend/frontend gates, Playwright journeys, independent review after the new slice, and the remaining ERP acceptance queue. |
| Next action | Continue with RED backend tests for conflicting source relationships and duplicate reversal/correction source identities in `backend/apps/reconciliation/tests/test_reconciliation.py`, then extend `duplicate_sources()` without classifying by amount/date/product similarity. Resume command: `cd /Users/drushahardiksottany/PycharmProjects/license-manager && git status --short && sed -n '428,540p' backend/apps/reconciliation/selectors.py`. |

## Execution update — 2026-12-04 11:08 IST — SYS-OD-001 duplicate-source and stale cached balance reconciliation

| Field | Evidence |
|---|---|
| Feature | ReconciliationPanel missing direct-sale-source UI, duplicate-source exception queue, and stale cached balance reconciliation workflow. |
| Status | Verified focused slice. System remains NOT READY. |
| Root cause | SYS-OD-001 had backend direct-sale source completeness evidence, but the operator workspace lacked missing-source UI, duplicate authoritative source detection, and an audited way to compare and correct stale import-item availability caches against the canonical formula. |
| Implementation | Added ReconciliationPanel cards/tabs for missing direct-sale-source and duplicate-source queues; added read-only `missing_direct_sale_source`, `duplicate_sources`, and `stale_cached_balances` reconciliation selectors and endpoints; added `reconcile-cached-balance` dry-run/apply action using `PlanningEntitlementService` and row-level `select_for_update(of=("self",))`; applied corrections update only derived `available_quantity`/`available_value` and write a `ReconciliationLog` entry. |
| Database | No model change. No migration generated. |
| Tests | RED duplicate-source and stale-cache tests failed on missing selectors/routes/summary key before implementation. GREEN verification: `cd backend && .venv/bin/python -m pytest apps/reconciliation/tests/test_reconciliation.py -q --reuse-db` → 40 passed, exit 0. `cd frontend && npm test -- --run src/pages/ReconciliationPanel.smoke.test.tsx src/pages/reconciliation/useReconTabQuery.test.tsx` → 2 files passed, 10 tests passed, exit 0. |
| Static/type checks | `cd backend && ruff check apps/reconciliation/selectors.py apps/reconciliation/api/views.py apps/reconciliation/tests/test_reconciliation.py` → passed, exit 0. `cd backend && .venv/bin/python -m flake8 apps/reconciliation/selectors.py apps/reconciliation/api/views.py apps/reconciliation/tests/test_reconciliation.py --select=F821,F822,F823` → passed, exit 0. `cd backend && .venv/bin/python manage.py makemigrations --check --dry-run` → no changes detected, exit 0. `cd frontend && npm run typecheck -- --pretty false` → passed, exit 0. `cd frontend && npm run lint -- src/pages/ReconciliationPanel.tsx src/pages/ReconciliationPanel.smoke.test.tsx src/pages/reconciliation/MissingDirectSaleSourceTab.tsx src/pages/reconciliation/DuplicateSourcesTab.tsx src/pages/reconciliation/useReconTabQuery.ts` → exit 0 with 20 existing warnings and 0 errors. |
| Review | Focused review requested from subagent `01a23f89-82be-75a1-b6a4-4a5ed28a0170`; pending at time of this log update. Local second-pass found no data deletion, no fake UI actions, and no new migration. Minor maintainability note: `ReconciliationPanel.smoke.test.tsx` contains duplicated mock response blocks from the frontend error-state tests and should be cleaned during the next frontend pass. |
| Remaining | SYS-OD-001 still needs broader direct-sale lifecycle coverage for reversals/corrections and duplicate effective movement prevention beyond current authoritative identifiers, plus frontend stale-cache queue/action surfacing. Full ERP acceptance, ledgers, allotment concurrency, reports/exports, security, performance, and Playwright remain pending. |
| Next action | Handle code-review findings when available, then continue SYS-OD-001 by adding the stale cached balance queue/action to the ReconciliationPanel UI or proceed to allotment idempotency/concurrency if review requires no changes. |

## Execution update — 2026-12-04 11:12 IST — Review fixes for SYS-OD-001 reconciliation slice

| Field | Evidence |
|---|---|
| Scope | Closed focused review findings for duplicate-source detection and stale cached balance reconciliation. |
| Review findings fixed | Critical: `reconcile-cached-balance` no longer applies corrections when `source_completeness` is `INCOMPLETE`, preserving missing direct-sale source uncertainty. Important: applying a cached-balance correction now requires `LICENSE_MANAGER` in addition to reconciliation write access. Important: duplicate trade source references are grouped by direction, source document number, `from_company_id`, and `to_company_id` to avoid false duplicates across unrelated parties. Important: legacy quantity-comparison rows are no longer suppressed trade-wide when a formal allocation mismatch exists. Important/Minor frontend findings: `StaleCachedBalancesTab` now shows returned dry-run evidence, handles malformed responses safely, and shows a loading skeleton. |
| Tests | `cd backend && .venv/bin/python -m pytest apps/reconciliation/tests/test_reconciliation.py -q --reuse-db` → 43 passed, exit 0. `cd frontend && npm test -- --run src/pages/ReconciliationPanel.smoke.test.tsx src/pages/reconciliation/useReconTabQuery.test.tsx` → 2 files passed, 12 tests passed, exit 0. |
| Static/type checks | `cd backend && ruff check apps/reconciliation/selectors.py apps/reconciliation/api/views.py apps/reconciliation/tests/test_reconciliation.py` → passed, exit 0. `cd backend && .venv/bin/python -m flake8 apps/reconciliation/selectors.py apps/reconciliation/api/views.py apps/reconciliation/tests/test_reconciliation.py --select=F821,F822,F823` → passed, exit 0. `cd backend && .venv/bin/python manage.py makemigrations --check --dry-run` → no changes detected, exit 0. `cd frontend && npm run typecheck -- --pretty false` → passed, exit 0. `cd frontend && npm run lint -- src/pages/ReconciliationPanel.tsx src/pages/ReconciliationPanel.smoke.test.tsx src/pages/reconciliation/MissingDirectSaleSourceTab.tsx src/pages/reconciliation/DuplicateSourcesTab.tsx src/pages/reconciliation/StaleCachedBalancesTab.tsx src/pages/reconciliation/useReconTabQuery.ts` → exit 0 with 20 existing warnings and 0 errors. |
| Review status | Independent review findings from subagent `01a23f89-82be-75a1-b6a4-4a5ed28a0170` were addressed with regression coverage. No known Critical or Important findings remain for this focused slice. |
| Remaining | ERP remains NOT READY. SYS-OD-001 still needs broader direct-sale lifecycle coverage for reversals/corrections and duplicate effective movement prevention beyond current authoritative identifiers. Remaining master queue includes allotment concurrency/idempotency hardening, CIF and quantity ledgers, full transaction reconciliation, reports/pivots/exports, security, performance, and full acceptance. |
| Next action | Continue with SYS-OD-001 duplicate reversal/correction source identity tests or move to the next dependency, allotment idempotency/concurrency, starting with RED PostgreSQL-backed concurrent allotment tests. |


## CHECKPOINT:item-pivot-mapping-optimization — 2026-12-04

Status: In progress, design/audit checkpoint.

Evidence:
- Branch verified as `feature/v5`.
- Dirty worktree preserved. No reset, clean, stash, merge, rebase, push, deploy, or database mutation performed.
- Read project instructions, business rules, orchestration notes, durable audit docs, and index/code-map entries for Item Pivot, mapping, PlanningGroup, and split optimizer.
- Created `docs/superpowers/specs/2026-12-04-item-pivot-mapping-optimization-audit.md` with architecture/data-flow map, gaps, business questions, phased plan, and safe independent tasks.

Commands:
- `git branch --show-current` exit 0, output `feature/v5`.
- `git status --short` exit 0, heavy pre-existing dirty/untracked state captured in session output.
- Repository inspection commands using `rg` and targeted file reads exit 0.

Tests:
- Not run in this checkpoint. The latest user directive requests targeted tests only, and this checkpoint is audit/design without product code changes.

Next exact action:
- Await owner approval/answers for split policy questions Q1-Q7, then start Phase 1 with RED backend tests for item-centric pivot projection grouped by `canonical_item_id + normalized_sion`.
- If continuing only independent work before answers, add characterization tests for existing Item Pivot API/frontend shape and policy-validation tests that reject unresolved split policy.

## Execution update — 2026-12-04 — Item Pivot canonical item × normalized SION projection

| Field | Evidence |
|---|---|
| Feature | Item Pivot read-only canonical item projection. |
| Status | Focused backend slice implemented and verified. System remains NOT READY. |
| Root cause | The reporting projection still collapsed the same canonical Item Name across SIONs in reporting identity mode, producing one row keyed like `canonical_id:`. The new Item Pivot contract requires `canonical_item_id + normalized_sion`. |
| Implementation | `project_item_summary()` now normalizes SION text by trimming whitespace and uses `(canonical_item_id, normalized_sion)` as the bucket identity for canonical items. Existing null/unmapped identity handling remains separate through the existing no-item-name and unattributed paths. |
| Files changed | `backend/apps/license/services/item_pivot_item_summary.py`; `backend/apps/license/tests/test_item_pivot_total_summary_identity.py`. Note: `item_pivot_item_summary.py` already had pre-existing dirty edits in the worktree, so this slice's reviewed behavior is the identity-key change and related tests. |
| Tests | RED: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_item_pivot_total_summary_identity.py::TotalSummaryIdentityTests::test_reporting_projection_keeps_same_master_id_separate_per_normalized_sion -q` exited 1 because the projection returned one row with identity key `canonical_id:`. RED review fix: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_item_pivot_total_summary_identity.py::TotalSummaryIdentityTests::test_reporting_projection_keeps_unresolved_identity_with_usage_visible_as_exception -q` exited 1 because no null exception row was produced. GREEN focused: the two focused tests exited 0 with 2 passed. Related regression: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_item_pivot_total_summary_identity.py apps/license/tests/test_item_pivot_planned_import_item.py apps/license/tests/test_item_pivot_license_numbers.py apps/license/tests/test_description_mapping.py -q` exited 0 with 56 passed. |
| Static/checks | `cd backend && ruff check apps/license/services/item_pivot_item_summary.py apps/license/tests/test_item_pivot_total_summary_identity.py` exited 0. `cd backend && .venv/bin/python -m flake8 apps/license/services/item_pivot_item_summary.py apps/license/tests/test_item_pivot_total_summary_identity.py --select=F821,F822,F823` exited 0. `cd backend && .venv/bin/python manage.py makemigrations --check --dry-run` exited 0 with `No changes detected`. |
| Review | Independent reviewer `01a240b2-7dbb-7fc0-b148-97b492778a8c` reported one Important finding: unresolved identities with positive usage could fall back to a display canonical id and hide null/unmapped rows. Fixed by removing that fallback and adding `test_reporting_projection_keeps_unresolved_identity_with_usage_visible_as_exception`. No Critical findings. |
| Remaining | Frontend item-centric pivot presentation, Excel tab parity, explicit pagination/filter projection contract, exports, canonical mapping consolidation, and policy-dependent optimizer expansion remain incomplete. |
| Next action | Handle independent review findings, then add the next RED test for Item Pivot export/UI parity or universal search depending on review outcome. |


## Execution update — 2026-12-04 — Item Pivot Excel export/UI parity slice

| Field | Evidence |
|---|---|
| Feature | Item Pivot By Product / Total Summary export and UI parity for canonical item × normalized SION identity. |
| Status | Focused slice verified. System remains NOT READY. |
| Root cause | Export and UI parity were not yet pinned after the backend projection change. The UI displayed the broader `sions` collection ahead of the scoped row `sion`, which made two separate backend rows appear to share `E1, E5`. Excel expiry dates were exported as ISO text cells, and the workbook had no hidden identity metadata for downstream audit of `identity_key`. |
| Implementation | `ItemPivotReport` now keys summary rows by `identity_key` or canonical item + scoped SION and displays `item.sion` before aggregate `sions`. The Excel matrix export converts expiry dates to date cells with `DD-MM-YYYY` formatting. The Total Summary export now includes hidden `TOTAL_Summary_Identities` metadata rows carrying `identity_key`, canonical item id, SION, item name, HSN codes and licence count. Item Summary metric writer now writes Decimal values instead of converting through float. |
| Files changed | `backend/apps/license/api/views/item_pivot_excel.py`; `backend/apps/license/api/views/item_pivot_helpers.py`; `backend/apps/license/tests/test_item_pivot_excel_export.py`; `backend/apps/license/tests/test_item_pivot_total_summary_identity.py`; `frontend/src/pages/reports/ItemPivotReport.tsx`; `frontend/src/pages/reports/ItemPivotReport.render.test.tsx`. Note: `test_item_pivot_total_summary_identity.py` and `ItemPivotReport.tsx` already had pre-existing dirty edits in the worktree. |
| Tests | RED: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_item_pivot_excel_export.py::test_item_pivot_excel_writes_expiry_as_date_cell_with_dd_mm_yyyy_format -q` exited 1 because expiry was text `2027-01-03`. RED: `cd frontend && npm test -- --run src/pages/reports/ItemPivotReport.render.test.tsx -t "renders separate canonical item rows"` exited 1 because rows displayed `E1, E5` and React warned about duplicate key `2`. Review RED: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_item_pivot_total_summary_identity.py::TotalSummaryIdentityTests::test_excel_total_summary_preserves_canonical_item_and_sion_identity_from_api apps/license/tests/test_item_pivot_excel_export.py::test_item_pivot_total_summary_preserves_approved_decimal_precision -q` exited 1 before implementation because `TOTAL_Summary_Identities` did not exist. GREEN focused backend: same two review tests exited 0 with 2 passed. Related backend regression: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_item_pivot_excel_export.py apps/license/tests/test_item_pivot_total_summary_identity.py -q` exited 0 with 29 passed. Related frontend regression: `cd frontend && npm test -- --run src/pages/reports/ItemPivotReport.test.ts src/pages/reports/ItemPivotReport.render.test.tsx src/pages/reports/ItemPivotReport.requests.test.tsx` exited 0 with 3 files passed and 28 tests passed. |
| Static/checks | `cd backend && ruff check apps/license/api/views/item_pivot_excel.py apps/license/api/views/item_pivot_helpers.py apps/license/tests/test_item_pivot_excel_export.py apps/license/tests/test_item_pivot_total_summary_identity.py` exited 0. `cd backend && .venv/bin/python -m flake8 apps/license/api/views/item_pivot_excel.py apps/license/api/views/item_pivot_helpers.py apps/license/tests/test_item_pivot_excel_export.py apps/license/tests/test_item_pivot_total_summary_identity.py --select=F821,F822,F823` exited 0. `cd backend && .venv/bin/python manage.py makemigrations --check --dry-run` exited 0 with `No changes detected`. `cd frontend && npm run typecheck -- --pretty false` exited 0. `cd frontend && npm run lint -- src/pages/reports/ItemPivotReport.tsx src/pages/reports/ItemPivotReport.render.test.tsx src/pages/reports/ItemPivotReport.test.ts src/pages/reports/ItemPivotReport.requests.test.tsx` exited 0 with 20 existing warnings and 0 errors. |
| Review | Independent reviewer `01a240be-5477-74d1-a735-83f109d1487d` reported two Important findings and one Minor. Fixed Important hidden identity metadata by adding hidden `TOTAL_Summary_Identities` sheet and tests. Fixed Important Decimal precision risk by writing Decimal values directly in Item Summary metric cells and adding 3dp/2dp export coverage. Fixed Minor by checking date-cell type before calling `.date()` in the test. |
| Remaining | Item Pivot WPC and By Import Item export contracts need focused parity confirmation after this slice. Canonical mapping consolidation, universal search verification, PlanningGroup/optimizer integration, ledgers, reconciliation, permissions, performance and full acceptance remain incomplete. |
| Next action | Continue Item Pivot acceptance with focused WPC and By Import Item export/UI parity checks, then canonical mapping tests. |

<!-- CHECKPOINT:master-loop:BEGIN -->
**Master loop — Phase 0 discovery DONE (2026-12-29, docs only, no tests run)** · `docs/master-loop/` (MASTER_AUDIT, ARCHITECTURE, MASTER_IMPLEMENTATION_PLAN, AGENT_TASKS, RISK_REGISTER, REGRESSION_TEST_PLAN)
- Finding: mapping, planning, pivot, replan and audit already exist; MISSING = browser automation, encrypted credentials, source-document registry, automation job state, licence classifier, Verification Queue/Automation Dashboard UI.
- Owner decisions pending (D1-D6 in MASTER_IMPLEMENTATION_PLAN.md): AI policy (2026-12-23 rejects it), portal authorisation, new deps (Playwright, cryptography), E132 cheese-rate/Rule 81, confidence bands, alias learning guard.
- **P0b gate baseline VERIFIED (2026-12-29, feature/v5 @ 013c27d0 + uncommitted docs; local Postgres, TEST_DB_NAME=test_lmanagement_p0b), exit 0 for both:**
  backend `manage.py check` PASS · `makemigrations --check` PASS · `pytest tests/` 258 passed, 1 skipped (3:47) · flake8 PASS · ruff F401 PASS · `pytest apps` 4,870 passed, 1 skipped (31:39);
  frontend lint PASS · typecheck PASS · vitest 168 files / 1,195 tests passed · build PASS. Playwright e2e NOT run (not part of the gate). Logs: /tmp/p0b/{backend,frontend}.log.
  The older recorded failures (18 backend, ruff F401, 1 xfail) no longer reproduce; the tree is green.
- **P1a DONE (2026-12-29):** `core.SourceDocument` (migration `core/0026`, reversible: the backwards SQL only removes the new table), service `core/services/source_documents.py` (`register_document`, `is_known`, `record_upload`; unique (source, sha256); failures logged, never raised), wired into the BOE and licence parse-pdf uploads after validation. Tests: `apps/core/tests/test_source_documents.py` + architecture ratchet + upload-limit/security suites = 66 passed (exit 0); `makemigrations --check` clean; flake8 clean. Full gate not re-run (one integration gate at the end). **Dev DB not migrated** (approval needed) — until `migrate`, uploads still work (registration failure is swallowed).
- **Migration `core/0026` APPLIED to the local dev DB `lmanagement` (2026-12-29, owner-approved; host localhost; only pending migration; table empty).**
- **P1b DONE (2026-12-29):** new app `apps.automation` — `AutomationJob`/`AutomationEvent` (migration `automation/0001`, reversible), `services/jobs.py` state machine: idempotent create by (job_type, key), atomic `claim` (skip-locked), bounded retry with exponential backoff (30s..1h cap), dead-letter (`DEAD`) after max attempts, `FAILED` for non-retryable, CAPTCHA/OTP/MFA `NEEDS_HUMAN` hand-off (never claimed, doesn't burn an attempt), pause/resume/cancel/requeue, every transition audited, secrets refused in payloads and redacted in errors. Tests: `apps/automation/tests/test_job_state.py` + architecture ratchet = 33 passed (exit 0); `makemigrations --check` clean; flake8/ruff clean. **`automation/0001` NOT applied to the dev DB (approval needed).** No Celery wiring yet (P1d/P6).
- **Migration `automation/0001` APPLIED to the local dev DB `lmanagement` (2026-12-29, owner-approved; localhost; only pending migration).**
- **P2 DONE (2026-12-29, partial scope):** `license/parsers/licence_category.py` classifies DFIA/MEIS/SEIS/OTHER/UNKNOWN from the explicit header `LICENCE/AUTHORISATION/SCRIP: (<type>)` first, then unambiguous body markers; conflicts/none stay UNKNOWN. `parse_dfia_pdf` now returns additive `licence_category` + `category_evidence` (informational — the view's default scheme code 26 is unchanged). Verified on the repo's real licence PDF (header 'Transferable DFIA' -> DFIA). BOE parser: OCR fallback (`core/services/ocr.py`, pdf2image+pytesseract, already installed) when the PDF has no text layer; unchanged when tooling missing. Tests: new `test_licence_category.py`, `test_boe_ocr_fallback.py`, `test_ocr_service.py` + all 12 parser-touching suites + architecture = 241 passed (exit 0); flake8/ruff/makemigrations clean. OCR quality on a real scanned BOE NOT verified (no sample; tesseract is installed at /opt/homebrew/bin). Not done in P2: MEIS/SEIS parsing (classifier only labels), DFIA parser still uses its own `_ocr_text` copy.
- **D5 DECIDED (owner, 2026-12-29): keep the current confidence bands** (95 HIGH bulk-eligible / 90 STRONG / 80 REVIEW / <80 UNCLASSIFIED; conflicts always block). They already equal 95 / 80-94 / <80 in effect.
- **P3a DONE (2026-12-29):** every suggestion already carries confidence, band, action, explanation, candidates with reasons, checks, history (`product_matching.suggest`); added `band_policy()` (derived from the constants) and `band_policy` in `GET item-pivot/matching/` (additive) so the UI reads one definition. Tests: `test_matching_band_policy.py` (boundaries 100/95/94/90/89/80/79/0, endpoint) + `test_product_matching.py` + architecture = 80 passed, 1 skipped (exit 0). Finding: the Mapping workspace UI deliberately shows NO suggestions (owner spec 2026-11-19: a suggestion is never an approval / never pre-filled) and `/matching/` has no frontend consumer today — confidence display belongs to P5 as an explicit opt-in 'Use suggestion' panel.
- **P5a DONE (2026-12-29) — Automation Dashboard (read-only):** backend `GET /api/automation/dashboard/` (`apps/automation/api/views.py`, `ReportPermission`, read-only; totals zero-filled per status, by job type with last success, needs-a-person list, recent FAILED/DEAD with redacted errors, last success); frontend `pages/automation/AutomationDashboard.tsx`, route `/automation` (REPORT_ROLES), nav item under Mapping. Shows job totals, verification-required count (reuses the existing mapping counts endpoint), people-needed, failures; browser/worker health shown as 'not available yet' (no fabricated health). Tests: backend dashboard+job+architecture = 39 passed (exit 0; ratchet edge automation->accounts added on purpose); frontend 5 new vitest + nav tests; full vitest 171 files / 1,207 tests passed; lint 0 errors (ESLint clean on changed files); typecheck clean; build OK. No Playwright e2e added. No data writes, no migrations.
- **P5b DONE (2026-12-29) — Verification Queue (frontend only, existing APIs):** `pages/mapping/VerificationQueue.tsx`, route `/mapping/verification` (REPORT_ROLES gate; approving needs LICENSE_MANAGER, enforced server-side), nav item under Mapping. One SION at a time (suggestions come from the live pivot) via `GET item-pivot/matching/`; shows band + confidence, suggested Item Name, conflicts, expandable evidence (explanation, candidate scores + reasons, history), band policy from the server; filters Needs verification / High / Unmapped / Conflicts / Approved / All with counts. Owner spec kept: nothing pre-selected, nothing applied until the reviewer chooses 'Use suggestion' (confirm dialog; explicit `item_ids` sent; server re-validates) or 'Reject'; bulk approve limited in the UI to HIGH-band, conflict-free, single-product rows; 'Map manually' links to the workspace. Not included: 'planning failed' filter (no per-suggestion planning status exists), choosing a different Item Name inline. Tests: 6 new vitest (+ nav tests); full vitest: 172 files / 1,213 tests passed on 3 consecutive runs — but one earlier full run reported 1 failing test that did NOT reproduce (failing test not captured; suspected timing flake, unconfirmed); typecheck/ESLint clean; build OK. No backend change, no data writes. No Playwright e2e added.
- **P6 DONE (2026-12-29) — master-loop pipeline engine + licence pipeline (skeleton, no portal):** `apps/automation/pipeline.py` (steps, `StepOutcome` done/skip/human, `run(job_id)`: claim -> run only steps not yet recorded in `job.result` -> progress saved after every step -> resume after retry/human hand-off/restart, cancel checked between steps, failures use the P1b backoff/dead-letter, `StepFailed(retryable=False)`), `tasks.py` (`automation.run_job`, `automation.dispatch_due` — NOT in beat; explicit only), `steps/licence.py` pipeline `snapshot -> map_by_rules (opt-in) -> request_replan (opt-in) -> verify -> reconcile`, command `run_licence_pipeline <licence_no> [--apply-rule-mapping] [--request-replan]`. Read-only by default; mutating steps run only if the job payload asks. Ratchet edge `automation->license` added on purpose. Tests: engine 10 + licence pipeline 6 + job-state 23 + architecture = all green (last runs: 17 passed for engine/licence/command/dispatch; 48 earlier incl. architecture); flake8/ruff/makemigrations clean. **Real run (read-only) on dev DB, licence 3411007711:** SUCCEEDED, 39 import lines, 0 unmapped, 1 blank-description line, reconcile = 1 discrepancy (`RC3_ITEMS_TAB_STORED_COLUMNS`, not investigated). It created AutomationJob #1 (+events) in the dev DB. Celery tasks register (`automation.run_job`, `automation.dispatch_due`). Not done: discover/fetch/normalise stages (need P1c/P1d), learn stage (P3b/D6), report stage beyond the dashboard, beat scheduling.
- **P7 DONE (2026-12-29) — pipeline results as an exception queue:** `automation/services/reports.py` (`pipeline_summary`: latest SUCCEEDED licence-pipeline run per licence -> licences checked, with unmapped lines, with reconciliation discrepancies, licences per root cause, top exceptions; `exceptions_csv`), dashboard API gains `pipeline` block, new `GET /api/automation/pipeline-report/` (CSV, `ReportPermission`), Automation Dashboard page gains 'Licence pipeline results' (counts, by-cause, exceptions table, authenticated CSV download). `run_licence_pipeline` now also batches: `--active --limit N` (active = flags.is_active and expiry > today-30d, same as the pivot). Tests: backend automation suites + architecture = 63 passed (exit 0); frontend full vitest 172 files / 1,215 tests passed, typecheck/ESLint/build clean; flake8/ruff clean; no migration. **Real data (dev DB, read-only runs of 4 licences):** all 4 report exactly 1 reconciliation discrepancy, cause `RC3_ITEMS_TAB_STORED_COLUMNS` = the Import Items tab reads stored per-item columns refreshed by the balance task instead of the live engine (a documented, pre-existing root cause in `cross_surface_reconciliation.py`; not investigated further here). 0 unmapped lines on those 4. Created AutomationJob #2-#4 in the dev DB.
- Next: P8 measurements (RAM, CPU, query counts, job duration) and the full gates once; P1c/P1d gated on D2/D3; P3b on D6.
- Data note: this session applied Item Name mappings/parents to the local DB (E1, E5, E5-2, E126, J373, A3627, PP, E132 + BOE/allotment document targets); not yet reviewed by cif-balance-auditor (R14).
<!-- CHECKPOINT:master-loop:END -->
