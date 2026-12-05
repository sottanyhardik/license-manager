# ERP Business Requirements — Code Gap Audit

**Audit type:** Initial evidence-based repository review  
**Repository:** `sottanyhardik/license-manager`  
**Baseline branch:** `develop`  
**Review branch:** `erp/business-requirements-continuation`  
**Important limitation:** This audit inspects repository source/docs through GitHub. It does not execute the application, inspect the user's local dirty checkout/database, or run tests. Findings below distinguish observed evidence from items still requiring full verification.

## Executive summary

The repository already contains substantial Planning, Item Pivot, BOE, Allotment, reconciliation and accounting functionality. It is not a blank implementation. However, the sampled repository evidence shows architectural duplication and policy conflicts that must be resolved before declaring the 24 requirements complete.

### Confirmed high-priority findings

| Priority | Finding | Evidence | Required action |
|---|---|---|---|
| P0 | Competing allocation implementations have historically existed: live allocation endpoint and a separate service exercised by scenario tests | `docs/modules/MODULE_3_CANONICAL_ALLOCATION_DESIGN.md` describes production path in `backend/apps/allotment/views_actions.py` and a separate `allocation_service.py` test path; it records 10 forensic findings | Re-verify current HEAD and route all production paths through one canonical service. Do not assume old audit findings remain unchanged without reinspection. |
| P0 | Historical BOE auto-reconciliation exists and conflicts with BR-09 if it creates inferred links | `backend/apps/reconciliation/services/boe_link_reconciler.py` contains matching logic and a non-dry-run path calling `create_invoice_boe_allocation()` for a legacy trade.boes relationship | Inventory every auto-link/backfill path. Disable or constrain any path that infers BOE–Allotment relationships. Explicit pre-existing user links may be preserved. |
| P0 | Norm-specific planner modules and examples exist | `docs/modules/MODULE_2_PLANNING_BUSINESS_RULES.md` documents E1/E5/E126/E132/A3627 specific planners and PP coverage gap | Preserve approved SION-specific calculations, but ensure new configurable allocation capabilities use a shared engine and are not hardcoded to illustrative commodities/norms. Resolve legacy planner boundary explicitly. |
| P1 | Planning audit records known calculation defects and unsupported norm coverage | `MODULE_2_PLANNING_BUSINESS_RULES.md` records fractional split CIF mismatch for E126/E132, A3627 partial support and PP auto-plan gap | Reproduce against current HEAD and real/sanitised fixtures; fix without changing approved golden calculations. |
| P1 | Invoice model has GST identification fields, but that alone does not prove invoice tax calculation/ledger treatment | `backend/apps/license/models/invoice.py` contains recipient GST number and invoice totals; separate trade invoice document service explicitly says it does not decide ledger eligibility or compute accounting | Trace all invoice types, ledger posting and tax fields. Apply BR-16 only to licence-trade workflow; do not infer tax logic from GSTIN storage. |
| P1 | Item Pivot architecture has a dedicated display dataset design and backend services | `docs/architecture/ITEM_PIVOT_DISPLAY_DATASET_DESIGN.md`, `backend/apps/license/services/item_pivot_service.py`, `item_pivot_aggregation.py`, and Excel tests | Verify same backend-calculated dataset feeds UI/Excel; preserve golden-reference formulas and original-item rows only. |
| P1 | Allotment has lifecycle, versioning, audit and plan-line identity migrations/services | `backend/apps/allotment/migrations/0005...0015`, `allocation_version.py`, `audit_event.py`, `allocation_service.py`, tests | Map BR-11/12 against current status transitions, reservation calculations, reversal behaviour and explicit BOE link semantics. |
| P1 | Accounting/payment functionality exists, but complete alignment to BR-19..23 is not established by sampled evidence | `ACCOUNTING_VALIDATION_CHECKLIST.md`, `ACCOUNTING_VALIDATION_REPORT.md`, accounting validation scripts and `frontend/e2e/financial-ledger-invoices.spec.ts` | Inspect accounting models, posting services, bank reconciliation, suspense, permissions and migration scripts before implementation claims. |

## Requirement-by-requirement status

Status values: **Evidence found** = relevant code/docs exist; **Gap/Conflict identified** = observed conflict or documented defect; **Unverified** = full code-path and test validation still required. None of these labels means accepted/complete.

| BR | Repository evidence / initial status | Next verification |
|---|---|---|
| 01 Global unit conversion | Unverified | Find UOM master, conversion service, validation, API and precision policy. |
| 02 Percentage totals and capacity | Evidence found for percentage/planning rules; exact generic semantics unverified | Inspect percentage engine and capacity validation; add below/above 100% tests. |
| 03 Fixed initial snapshots | Evidence found for planning versions/snapshots; semantics unverified | Verify immutable basis fields and post-debit invariance. |
| 04 Price-band gap/max | Gap/Conflict risk | Inspect band matcher and unmatched handling; add gap and explicit fallback tests. |
| 05 Full quantity/capped CIF | Gap/Conflict risk | Verify quantity remains full while allocation CIF caps; reconcile source CIF independently. |
| 06 Immutable group membership | Evidence found for allocation version/audit concepts; group snapshot unverified | Inspect group model/version relation and historical replay. |
| 07 Original-item-only reporting | Evidence found | Verify no group summary row and no double-counting in UI/Excel totals. |
| 08 Duplicate invoice/BOE hybrid review | Evidence found for invoice/BOE reconciler; exact uncertainty/manual review policy unverified | Trace candidate scoring, link creation, review queue and source immutability. |
| 09 No automatic historical BOE–Allotment links | Conflict risk | Audit all backfill/reconcile commands, signals, tasks and UI actions; require explicit user action. |
| 10 BOE excess exception | Existing allocation validation/audit concepts found; policy unverified | Test quantity-only excess, CIF-only excess, both, exception permission and audit. |
| 11 Allotment reversal hybrid | Lifecycle/audit models found; actual behaviour unverified | Map status transitions and downstream dependency checks; test cancellation vs reversal. |
| 12 Independent allotment/BOE utilisation by default | Existing BOE/allotment relationships and reconciliation exist; semantics require precise verification | Define independent balance ledger and explicit-link dedupe rule; test 1,000−500−300=200. |
| 13 Configurable UOM precision | Unverified | Inspect UOM master and serializers/export formatting; separate storage precision from display precision. |
| 14 MITC report filters | Unverified | Trace licence type fields and Active/Expiring/Item Pivot filters plus exports. |
| 15 Manual single/split attribution | Existing licence invoice relation and planning mapping services found; exact workflow unverified | Verify NOT ATTRIBUTED state, explicit single/split mapping, independent qty/CIF reconciliation and audit. |
| 16 No GST in licence-trade workflow | GST fields exist; tax calculation scope unverified | Identify all invoice types and posting services; apply only to this workflow. |
| 17 Fixed TDS rules | Unverified | Inspect tax models/configuration/effective dates and automatic calculation. Do not seed statutory rates without verification. |
| 18 Hybrid inventory costing | Unverified | Inspect inventory ledger, costing and adjustment/reserve entries. |
| 19 ERP accounting system of record | Accounting validation assets exist; authority boundary unverified | Trace all posting paths and external Tally/export integrations. |
| 20 Direct payment posting | Unverified | Inspect payment create/post APIs, permissions, approval gates and ledger atomicity. |
| 21 Full bank visibility for accounting roles | Unverified | Inspect serializers, frontend masking and object/field permissions. |
| 22 Audited suspense reopen | Unverified | Inspect suspense status model, reopen/reversal service, immutable event log and period controls. |
| 23 Hybrid payment migration rehearsal | Validation scripts/checklists exist; end-to-end migration rehearsal unverified | Build sanitised rehearsal and synthetic fixtures; reconcile counts and monetary totals. |
| 24 Local-only testing | Environment decision is clear; actual local checkout unavailable in this audit | Execute only on user's MacBook/local DB. No remote staging deployment. |

## Detailed architectural risks to close

### A. Allocation authority
- Identify all live API routes, background jobs, management commands, imports and UI actions that allocate/debit.
- Establish one service as the only write authority.
- Retire or wrap duplicate implementations; do not leave tests exercising dead code.
- Enforce transaction-level locking and live aggregate balance calculation.
- Use Decimal end-to-end; no stale cached balance properties or swallowed refresh errors.
- Enforce strict all-or-nothing semantics unless an explicitly supported best-effort mode is requested.

### B. Source identity and relationship semantics
- A description/HSN match is not a relationship.
- BOE and Allotment remain separate until user-linked.
- Invoice-to-BOE and BOE-to-Allotment are different relationship types; do not conflate them.
- Any explicit link must be auditable and reversible under controlled rules.
- Historical backfill commands must default to dry-run and must not create inferred links.

### C. Planning configuration and snapshots
- Configuration is declarative, validated and versioned.
- Published config immutable; edits create drafts.
- Run stores exact config version and source/target snapshots.
- Percentage basis and unit-price cap rules are explicit.
- Unallocated quantity and unallocated CIF remain first-class residuals.
- No automatic redistribution unless explicitly configured and approved.

### D. Reports and exports
- Item Pivot and Item Report consume saved allocation results.
- Original source item rows remain the reporting grain.
- UI/PDF/Excel share one canonical dataset and calculation output.
- UOM precision is presentation configuration only; it must not alter stored Decimal values.

### E. Accounting integrity
- ERP owns accounting ledger for this workflow.
- Payment direct-posting must still be permissioned, atomic and idempotent.
- Bank suspense corrections append auditable events; do not overwrite source statement rows.
- TDS rule records need effective dates, versioning and accountant verification.
- GST no-tax instruction is workflow-scoped, not a blanket legal assertion.

## Audit limitations

- No code was checked out into an executable environment.
- No Django tests, migrations, frontend typecheck, lint, Playwright or browser QA were run.
- The user’s local uncommitted changes and database state are not visible through this GitHub review.
- Some repository audit documents are older and must be revalidated against current source before acting on their findings.
- This document is a first-pass audit register, not final implementation acceptance.


## Follow-up inspection — concrete current-source observations

The following items were checked directly in the sampled `develop` source after the initial audit draft:

1. **Item Report JSON/Excel row-grain mismatch (BR-07).**  
   `backend/apps/license/views/item_report.py` defines `_merge_report_items_by_group()`. Its docstring states that JSON `generate_report` remains one row per raw import item, while `export_to_excel` uses merged group rows. This conflicts with the confirmed requirement that Item Report and its Excel export show original import items only. Verify the exact call site and any report consumer assumptions, then remove/replace export grouping without changing totals or source identities. Add JSON-vs-Excel row-grain parity tests.

2. **Float conversion in a shared planning primitive.**  
   `backend/apps/license/services/planning_allocation.py` implements `quantize_money()` by returning `float(value.quantize(...))`. This conflicts with the cross-cutting Decimal-only arithmetic requirement if the returned value participates in business calculations. Trace all callers. Keep Decimal through calculation and persistence; convert to formatted text/number only at a presentation boundary with explicit tests.

3. **Invoice–BOE reconciliation is a distinct relationship from BOE–Allotment.**  
   `backend/apps/reconciliation/services/boe_link_reconciler.py` includes a legacy `trade.boes` reconciliation path that can create `InvoiceBOEAllocation` records. This is invoice–BOE linking, not BOE–Allotment linking. Do not disable it merely because BR-09 prohibits inferred BOE–Allotment links. Review it against BR-08: confirmed legacy explicit trade.boes relationships may be migrated; uncertain candidate matches must remain review-only and must not be auto-merged based only on amount.

4. **Item Pivot has classification/grouping helpers.**  
   `backend/apps/license/views/item_pivot_report.py` imports `merge_planned_import_items` and `merge_items_for_classification` from `plan_grouping`. Confirm these helpers are used only for calculation/classification aggregation and that displayed rows preserve original source item identities. The Item Pivot golden reference and existing approved calculations remain controlling.

5. **Norm-specific planning behaviour is documented and must be preserved.**  
   `docs/modules/MODULE_2_PLANNING_BUSINESS_RULES.md` describes E1, E5, E126, E132 and A3627 planner behaviours, and documents E126/E132 fractional split CIF defects plus PP auto-plan coverage gap. This is evidence of existing specialised behaviour, not permission to hardcode new example norms/commodities into the generic engine. Revalidate each finding against current HEAD before changing it.

6. **Accounting validation evidence is historical and narrower than the new accounting scope.**  
   `ACCOUNTING_VALIDATION_CHECKLIST.md` and `ACCOUNTING_VALIDATION_REPORT.md` document 16 passing checks on purchase/sale/profit-loss ledger semantics dated 2026-08-14. They do not establish that payment posting, bank reconciliation, suspense reopen, inventory valuation, TDS or migration requirements BR-17–23 are implemented.

7. **Invoice tax fields are not tax-engine evidence.**  
   `backend/apps/license/models/invoice.py` stores recipient GST identification and invoice totals. This alone does not prove GST computation or tax posting. Apply BR-16 only after tracing the specific licence-trade invoice/ledger flow.

### Revised relationship finding

The earlier initial-audit wording that associated `boe_link_reconciler.py` with BR-09 was too broad. The inspected path is invoice–BOE reconciliation. BR-09 specifically prohibits automatic BOE–Allotment linking. Keep these relationship types separate throughout code, API names, audit events and tests.
