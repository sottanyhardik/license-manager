# ERP Business Requirements Register

**Status:** Confirmed by business owner — 24/24 decisions collected  
**Branch:** `erp/business-requirements-continuation`  
**Baseline:** `develop`  
**Purpose:** Authoritative business acceptance rules for implementation. This register records business choices; it does not claim implementation or legal/tax validation.

## 1. Allocation and planning

| ID | Confirmed decision | Required system behaviour |
|---|---|---|
| BR-01 | Global unit conversion | Use centrally configured unit-pair conversion factors. No item/SION overrides by default. Example: 1 MT = 1,000 KG. |
| BR-02 | Percentage total below 100% is allowed; above 100% constrained by capacity | Leave unused percentage unallocated. Never exceed target capacity or eligible source quantity/CIF. Do not redistribute automatically. |
| BR-03 | Fixed initial percentage snapshot | Snapshot original eligible quantity/CIF. Consumption reduces remaining balance, not the original basis. New published configuration can create a new snapshot. |
| BR-04 | Unit-price gap: cap at configured maximum and leave excess unallocated | Apply the maximum configured rate; do not route excess to another band/target automatically. Preserve source price. |
| BR-05 | Full quantity with capped CIF | Allocate full eligible quantity subject to target capacity; allocated CIF = quantity × maximum configured rate; excess CIF remains unallocated. Preserve source quantity, price and CIF. |
| BR-06 | Group membership changes through a new draft | Published versions and committed runs retain immutable membership snapshots. |
| BR-07 | Original items only in Item Pivot/Item Report | Do not show separate group summary rows. Group relationships may appear in drilldowns. No group/member double counting. |

## 2. Source identity, BOE and allotment

| ID | Confirmed decision | Required system behaviour |
|---|---|---|
| BR-08 | Hybrid duplicate SALE invoice/BOE detection | Honour confirmed explicit links. Flag uncertain unlinked possible duplicates for review. Never merge based on CIF alone or delete source records. |
| BR-09 | No automatic historical BOE–Allotment linking | Keep historical BOE and Allotment records separate unless a user explicitly links them. Do not infer from matching description, licence, HSN, quantity or CIF. |
| BR-10 | BOE excess: strict by default, authorised exception | Independently validate quantity and CIF. Reject excess unless an authorised user records an exception, reason and audit trail. |
| BR-11 | Hybrid allotment reversal | Before downstream use: cancellation with reason/audit and restore unused balances. After linking/consumption: explicit reversal; preserve original and relationships; do not restore still-consumed entitlement. |
| BR-12 | Allotment and BOE are independent utilisation by default | Both reduce licence availability independently unless user explicitly links them as the same utilisation. Example: 1,000 KG − 500 KG allotment − 300 KG BOE = 200 KG. Relationship-aware handling must avoid double counting when explicitly linked. |

## 3. Reporting

| ID | Confirmed decision | Required system behaviour |
|---|---|---|
| BR-13 | Quantity precision configurable by unit | Central UOM precision applied consistently in UI/PDF/Excel; calculations retain full precision; display rounding never changes stored values. |
| BR-14 | MITC explicit type filters | Relevant reports support All, DFIA only and MITC only, consistently in UI and exports. |

## 4. Attribution and tax

| ID | Confirmed decision | Required system behaviour |
|---|---|---|
| BR-15 | Manual attribution; single or split | Default NOT ATTRIBUTED. User may assign whole transaction to one licence or manually split across licences. No automatic assignment. Split quantity and CIF must reconcile independently to source totals. |
| BR-16 | No GST for the licence-trade workflow | Configure this workflow to add no GST. This is the owner's ERP business instruction, not a legal conclusion for all transactions; validate scope with accountant before production use. |
| BR-17 | Fixed TDS rules with automatic calculation | Maintain section/rate/threshold/effective-date rules and calculate eligible transactions. Statutory values must be verified by accountant/tax professional before activation. |

## 5. Inventory and accounting

| ID | Confirmed decision | Required system behaviour |
|---|---|---|
| BR-18 | Hybrid inventory costing | Preserve transaction-level movement/cost history and support periodic accountant-entered valuation/reserve adjustments with audit trail. |
| BR-19 | ERP is accounting system of record | ERP is authoritative for invoices, payments, party ledgers, outstanding balances, bank reconciliation and P&L. Tally is not primary for this workflow. |
| BR-20 | Direct payment posting | Authorised accounting users can post without a separate approval workflow. Preserve role permissions and audit metadata. |
| BR-21 | Full bank account visibility for accounting roles | Do not mask account numbers for authorised accounting roles. Banking-record access remains permission-controlled. |
| BR-22 | Audited suspense reopen | Allow authorised reopen; preserve original bank event, previous resolution, reversal/correction, new resolution, user, timestamp and reason. |

## 6. Migration and environment

| ID | Confirmed decision | Required system behaviour |
|---|---|---|
| BR-23 | Hybrid historical payment migration test | Rehearse with sanitised real data, test synthetic edge cases, then accountant-reconcile totals/counts/ledgers/opening balances/outstanding before final migration. |
| BR-24 | Local-only staging/test environment | Final integration/migration tests run locally on owner's MacBook using a controlled local snapshot. No staging-server deployment authorised by this decision. |

## 7. Cross-cutting acceptance rules

- One shared allocation engine must serve Planning, rules, percentage/unit-price/value allocation, BOE, Allotment, Item Pivot, Item Report, balances, reconciliation and Excel.
- Use Decimal arithmetic for quantities and money. Calculate quantity and CIF independently; do not manufacture values or force balances to zero.
- Preserve original source identity, source IDs, canonical item identity, approved aliases, licence, norm, BOE item and logical group provenance.
- Logical groups are non-destructive abstractions; never merge away original source rows.
- Configuration drafts are editable; published versions are immutable. Runs retain exact config version and inputs.
- Simulation is read-only; commit is transactional and idempotent; historical runs remain reproducible.
- Use validated declarative configuration; never arbitrary user Python/SQL/code.
- Preserve approved SION calculations and golden-reference Item Pivot presentation/formulas.
- UI, API, PDF and Excel must agree on the same saved allocation results.
- All manual links, exceptions, reversals and corrections require traceable audit history.
- Do not weaken tests to obtain green results.

## 8. Interpretation notes requiring careful implementation

1. BR-05 rate cap changes allocation CIF, not original source CIF or source price.
2. BR-09 and BR-12 mean no inferred BOE–Allotment relationship. If a user explicitly links the same underlying utilisation, the system must prevent counting that utilisation twice while retaining both records.
3. BR-10 exception approval must be a separate, explicit permissioned action; direct payment posting under BR-20 does not waive BOE exception controls.
4. BR-16 applies to the specified licence-trade workflow only. Do not generalise it to unrelated supplies or accounting transactions.
5. BR-17 fixed rules must be configurable/versioned and accountant-verified; do not hardcode statutory rates.
6. BR-24 prohibits remote staging deployment, not local isolated test databases or local migration rehearsal.

## 9. Acceptance status

Business discovery is complete. Implementation status is tracked separately in `ERP_GAP_AUDIT.md` and `ERP_IMPLEMENTATION_PLAN.md`. A decision recorded here is not evidence that its code, migration, tests or UI are complete.
