# System Owner Decisions

Generated: 2026-12-02

This register records decisions that are already answered, currently open, or blocked pending owner/CA approval. It does not silently choose financial, accounting, permission, API, or historical-data policy.

## Answered Decisions To Preserve

| ID | Decision | Current source | Implementation impact | Status |
|---|---|---|---|---|
| OD-01 | Show signed negative licence balances and expose `is_over_utilised`; local allocation/planning caps clamp separately | `.claude/rules/business-rules.md` | Do not floor licence-level balances globally | Approved |
| AD-03 | Accounting paired trades post each leg once in its own entity books; intercompany accounts eliminate on consolidation | `docs/ERP_AUTONOMOUS_EXECUTION_STATUS.md` | Preserve exact-once posting and settlement behavior | Approved |
| AD-05 | GST none on trade-linked invoices until CA confirms otherwise; TDS rates not seeded | `docs/ERP_AUTONOMOUS_EXECUTION_STATUS.md` | Do not invent statutory treatments | Approved with CA policy blockers |
| AD-07 / OD-04 | Entity is a book dimension, not an access boundary | `docs/ERP_AUTONOMOUS_EXECUTION_STATUS.md`, `docs/engineering/OWNER_DECISIONS_REQUIRED.md` | Current accounting roles may see all entities | Approved historically; SYS-OD-003 on 2026-12-02 reaffirmed no V5 entity-scoped access change |
| DEC-50 | Same-licence item CIF over-utilisation may be adjusted against another eligible item's unused CIF; preserve total licence CIF and audit transfers | `docs/qa/SAT_USER_DECISION_REGISTER.md` | Implement/verify audit-backed same-licence CIF transfer, never across licences | Approved; implementation status under audit |
| SAT-DEF-140 / DEC-52 | Null-DFIA uses USD licence `cif_fc` balance thresholds: `<=100`, `>100<=200`, `>200<=500`, `>500` high exception only when null/exhausted with more than 500 | `docs/qa/SAT_USER_DECISION_REGISTER.md` | Use one constant/module and boundary tests | Approved; implementation status under audit |
| RC3 / RC13 | Hybrid calculation architecture: store calculated values for API performance, reconcile against canonical transactions | `docs/qa/SAT_USER_DECISION_REGISTER.md` | Keep stored values as cache, canonical transactions as source of truth | Approved |
| SAT-DEF-150 | Matching BOE converts the matching outstanding allotment reservation into BOE consumption and prevents double counting | `docs/qa/SAT_USER_DECISION_REGISTER.md` | Exact auto-link/review policy and historical data repair need gate evidence | Approved with implementation gate |



## Approved Decisions — 2026-12-02 Codex Execution Update

| ID | Approved option | Approval source | Implementation impact | Status |
|---|---|---|---|---|
| SYS-OD-001 | Option A — store canonical live import-item available quantity at three decimal precision using `available_qty = max(0, qty - debited_qty - outstanding_allotted_qty - direct_sale_qty)` | User approval in current Codex session, 2026-12-02 | Unblocks stored available quantity writer, inventory reports, SION planning, allotment availability, reconciliation tests, and stale-cache checks | Approved; focused verification passed |
| SYS-OD-002 | Option B — for linked invoice/BOE quantity consumption, use the greater valid linked quantity and flag mismatch when linked BOE quantity exceeds invoice quantity | User approval in current Codex session, 2026-12-02 | Supersedes earlier invoice-first policy only for the SYS-OD-002 linked-quantity scope; source invoice and BOE quantities remain separate | Approved; focused verification passed |
| SYS-OD-003 | Option A — preserve existing accounting role-level access across activated entity books | User approval in current Codex session, 2026-12-02 | Entity remains an accounting book dimension, not an authorization boundary; no entity-scoped auth or migrations in this pass | Approved; focused verification passed |
| V5-02B | Option A — expose `parse_condition_percentage` in `apps.license.services.condition_pool` and remove cross-app `_parse_pct` imports | User approval in current Codex session, 2026-12-02 | Unblocks architecture guard while preserving existing parser behavior and condition-pool logic | Approved; focused verification passed |

## Historical Owner Questions — Answered 2026-12-02

The following questions were previously open and are retained for audit traceability. They are answered by the approved-decision table above.

### OWNER DECISION SYS-OD-001 — Stored Import-Item Available Quantity Policy

**Why this decision is required:** Stored `available_quantity` feeds reports, allotment candidates, planning, and displayed item balances. Existing documentation records a conflict between legacy integer-floor expectations and D-F 3-decimal live behavior.

**Example:** An import item has quantity 1000.000, BOE debit 200.000, and allotment reservation 100.000. One report expectation says stored available is 700.000; the active isolated fixture recalculates the stored field to 1000.000.

**Choose one:**

A. Store canonical live available quantity at 3 decimals — reports and APIs read the single-writer cache, and stale values are reconciled.

B. Store legacy integer-floor available quantity — preserve legacy report expectations even when live calculations carry decimals.

C. Recompute reports live from canonical transactions — reports stop trusting the stored field for this measure, with query/performance implications.

D. Alternative/custom behavior — define the exact stored field, report, and planning semantics.

**Recommendation:** A, if it matches D-F/RC3/RC13 and the current active writer. It aligns stored API performance with canonical reconciliation while preserving decimal precision.

**Answer recorded:** Option A approved on 2026-12-02.

### OWNER DECISION SYS-OD-002 — Linked Invoice and BOE Quantity Precedence

**Why this decision is required:** SAT-DEF-120-132 records invoice quantity first, but the same-day DEC-23 note appears to supersede linked pairs with `max(invoice qty, BOE qty)` and mismatch flag. This changes item utilization and availability.

**Example:** A linked invoice has quantity 30 and the BOE has quantity 100. Invoice-first consumes 30 and leaves 70 available. Greater-linked-quantity consumes 100 and flags the invoice/BOE mismatch.

**Choose one:**

A. Invoice quantity first — consume invoice quantity when positive; use BOE quantity only when invoice quantity is blank or zero.

B. Greater linked quantity — for linked invoice/BOE pairs, consume `max(invoice qty, BOE qty)` and flag mismatch when BOE exceeds invoice.

C. Customs BOE quantity wins for linked pairs — consume BOE quantity whenever a linked BOE exists, with invoice used only for billing display.

D. Alternative/custom behavior — define separate customs, financial, and item-availability treatments.

**Recommendation:** B, only if DEC-23 is confirmed as the latest authoritative owner decision. It avoids showing customs-debited quantity as still available.

**Answer recorded:** Option B approved on 2026-12-02.

### OWNER DECISION SYS-OD-003 — Entity-Level Accounting Access Boundary

**Why this decision is required:** Current accounting decisions treat entity as a book dimension, not a permission boundary. Introducing entity-level access changes who can view, post, reconcile, and consolidate company data.

**Example:** A user with `ACCOUNTS_VIEWER` opens consolidated reports. Under the current policy they can see all activated entity books. Under an entity boundary they would see only assigned entities, and consolidation might require a separate role.

**Choose one:**

A. Keep current accounting role policy — accounting roles can view/manage all entities according to their role level.

B. Add entity-scoped viewing and posting — users see and act only on assigned entities; consolidation requires a separate permission.

C. Add entity-scoped posting only — users may view consolidated data but can post/reconcile only assigned entities.

D. Alternative/custom behavior — define role-by-role entity access.

**Recommendation:** A for this audit pass, because OD-04 already approved entity as an accounting dimension. Choose B or C only with a migration and role-management design.

**Answer recorded:** Option A approved on 2026-12-02.

## CA / External Policy Decisions

| ID | Decision | Blocked functionality | Source |
|---|---|---|---|
| SYS-CA-001 | GST treatment of licence trades | Statutory trade-linked invoice tax behavior | `docs/ERP_AUTONOMOUS_EXECUTION_STATUS.md` |
| SYS-CA-002 | TDS sections and rates | Automatic TDS posting defaults | `docs/ERP_AUTONOMOUS_EXECUTION_STATUS.md` |
| SYS-CA-003 | Periodic versus perpetual inventory costing | Licence inventory costing and closing stock automation | `docs/ERP_AUTONOMOUS_EXECUTION_STATUS.md` |

## Data / Operational Approvals

| ID | Approval | Why required | Status |
|---|---|---|---|
| SYS-OP-001 | Historical accounting migration on production | Writes vouchers/postings from historical trades | Not approved |
| SYS-OP-002 | DEC-50 existing-data backfill on real DB | Writes append-only adjustment audit records for existing data | Not approved |
| SYS-OP-003 | Auto-link exact historical BOE/allotment matches | Writes historical links and releases reservations | Dry-run required before approval |
| SYS-OP-004 | Push, merge, deploy | External side effects outside worktree | Not approved |


## 2026-12-02 targeted remaining Playwright remediation — Questions re-presented and answered

- SYS-OD-001 — Stored Import-Item Available Quantity Policy. Option A approved: store canonical live available quantity at 3 decimals.
- SYS-OD-002 — Linked Invoice and BOE Quantity Precedence. Option B approved: DEC-23 greater-linked quantity plus mismatch flag is authoritative within the approved linked-quantity scope.
- SYS-OD-003 — Entity-Level Accounting Access Boundary. Option A approved: preserve ADR-004 entity-as-book-dimension policy and existing accounting role access.
- V5-02B — Public Condition Percentage Parser Interface. Option A approved: expose `parse_condition_percentage` while preserving current parser behavior.

Status: owner approved SYS-OD-001 Option A, SYS-OD-002 Option B, SYS-OD-003 Option A, and V5-02B Option A on 2026-12-02. Focused implementation and verification evidence is recorded in SYSTEM_REMEDIATION_STATUS.md and SYSTEM_FINAL_ACCEPTANCE.md.

## Approved Integrated Split Planning Decisions — 2026-12-02 Consolidated Master Specification

| ID | Approved decision | Implementation impact | Status |
|---|---|---|---|
| SPLIT-OD-001 | Quantity-based split. A 50:50 split of 1,000 kg means 500 kg for each item. Percentages apply to quantity, not CIF. | Optimizer derives CIF from quantity × applied rate and preserves original percentage/quantity after utilization. | Approved; calculation foundation verified |
| SPLIT-OD-002 | Flexible rates may go below USD 3 when required. The mandatory fixture may propose USD 2.30. Rates must stay positive and satisfy applicable business/customs/SION/licence conditions. | Removed the previous illustrative USD 3 lower bound from the mandatory fixture and optimizer foundation. | Approved; calculation foundation verified |
| SPLIT-OD-003 | Allotment consumes planning entitlement immediately on confirmed allotment. A later linked BOE records actual customs debit without deducting the same planning quantity/CIF again. | Optimizer foundation treats allotment and linked BOE quantities as one planning consumption source through explicit linked-BOE overlap fields. | Approved; calculation foundation verified |
| SPLIT-OD-004 | Original split percentages and allocated quantities remain historical basis. Do not automatically rebase original percentages against remaining quantity. | Optimizer reports original quantity, consumed quantity, and remaining quantity separately. | Approved; calculation foundation verified |

Scope note: durable persistence, API confirmation workflows, Item Pivot synchronization, and historical data migrations still require implementation and targeted verification. No additional owner decision is currently pending from the calculation-only foundation.


## 2026-12-03 additional approved planning policy decisions recorded

| ID | Decision | Implementation impact | Status |
|---|---|---|---|
| SPLIT-OD-005 | Planning groups support configurable modes including `QUANTITY_SPLIT`, `VALUE_OPTIMIZATION`, and `PRIORITY_BASED_QUANTITY`; no product names are hardcoded into calculation engines. | Added generic pure `VALUE_OPTIMIZATION` calculation inputs rather than WPC/SWP-specific logic. | Calculation foundation verified; persistence and UI pending |
| SPLIT-OD-006 | WPC/SWP value-optimization example must allocate 500 kg and USD 1,000 across USD 13/kg and USD 1/kg products as 41.667 kg and 458.333 kg, preserving product identity. | Added mandatory regression fixture using generic high-rate/low-rate configurable products. | Verified in focused optimizer tests |
