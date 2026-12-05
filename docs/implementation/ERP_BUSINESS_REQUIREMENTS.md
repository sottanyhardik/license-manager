# ERP business requirements register

**Version:** 1.0  
**Date:** 2026-12-05  
**Status:** 24/24 business questions answered  
**Purpose:** Authoritative business decisions for ERP implementation, validation, testing and acceptance.

Command evidence and implementation status remain in `ERP_PROGRESS.md`. Older decisions remain useful only where they do not conflict with this register.

## Confirmed decisions

| ID | Business decision | Confirmed answer | Formula / example | Affected modules | Approval date | Related implementation / tests |
|---|---|---|---|---|---|---|
| BR-01 | Global unit conversion | Maintain centrally configured conversion factors between units of measure. Allocation calculations use the global conversion master. Do not create item-specific or SION-specific conversion overrides by default. | `1 MT = 1,000 KG` | Masters, allocation, planning, BOE, allotment, reports, Excel | 2026-12-05 | Pending implementation mapping |
| BR-02 | Percentage allocation totals | Percentages below 100% are allowed and leave unused balance unallocated. Percentages above 100% must not over-allocate and must respect target capacity. Do not auto-redistribute unused percentages or excess. | `60% + 30% of 1,000 KG = 900 KG allocated; 100 KG unallocated` | Allocation engine, planning, reports | 2026-12-05 | Allocation API/engine tests to extend |
| BR-03 | Fixed initial percentage snapshots | Snapshot initial eligible quantity and CIF when the allocation configuration is published/run. BOE and allotment consumption reduce remaining balances. Do not recalculate original percentage entitlements after consumption. A new published configuration may establish a new snapshot. | Historical run replays its original basis after later utilisation. | Allocation engine, BOE, allotment, reporting | 2026-12-05 | Versioned run tests to extend |
| BR-04 | Unit-price band gaps | Apply the maximum configured allocation rate. Do not route excess to another band or target automatically. Preserve original source values and report excess as unallocated. | Actual price ₹220/unit with max ₹200/unit uses ₹200 ceiling. | Unit-price allocation, reports, reconciliation | 2026-12-05 | Band tests to extend |
| BR-05 | Maximum-rate calculation | Allocate full eligible quantity subject to target capacity. Calculate allocated CIF using maximum permitted rate and keep excess CIF unallocated. Preserve original source quantity, price and CIF. | `1,000 KG × ₹220 = ₹2,20,000 source CIF`; at max ₹200 allocate ₹2,00,000 CIF and leave ₹20,000 unallocated. | Allocation engine, reports, Excel | 2026-12-05 | Band cap tests to extend |
| BR-06 | Logical group membership | Published configurations are immutable. Membership changes require a new draft/version. Historical runs retain exact membership and results. | Removing a member after publish creates a new draft; old run remains reproducible. | Planning groups, allocation, history | 2026-12-05 | Group version tests to extend |
| BR-07 | Group reporting | Item Pivot and Item Report show original import items as separate rows. Do not add group summary rows. Logical group membership appears through drilldowns/details. Preserve source IDs and prevent group/member double-counting. | Group totals are not counted alongside member rows. | Item Pivot, Item Report, Excel | 2026-12-05 | Report parity tests to extend |
| BR-08 | Duplicate SALE invoice and BOE CIF | Use confirmed explicit invoice-BOE links where available. Detect possible duplicates using identifying information, not CIF alone. Flag uncertain unlinked matches for review. Never silently merge or delete source records. Preserve CIF and reconciliation history. | Unlinked possible duplicate is a review issue, not automatic deletion. | Trade, BOE, balance, reconciliation | 2026-12-05 | Duplicate-source review tests to extend |
| BR-09 | Historical BOE and allotment linking | Historical BOE and allotment records remain separate by default. A relationship exists only when a user explicitly links records. Never auto-link by description, licence, HSN, quantity or CIF. | No automated historical inference. | BOE, allotment, migration, reconciliation | 2026-12-05 | Auto-link safeguards to verify |
| BR-10 | BOE exceeding planned entitlement | Validate quantity and CIF independently. Reject normal debit when either exceeds available plan. Permit excess only through explicit authorised exception with reason, approver, timestamp and audit trail. Never silently over-debit. | Quantity within limit but CIF over limit is rejected unless exception-authorised. | BOE, allocation, audit, permissions | 2026-12-05 | Exception workflow pending |
| BR-11 | Allotment cancellation and reversal | Before downstream linking or consumption, allow cancellation with reason/status history and restore relevant balances. After downstream linking or consumption, require explicit reversal transaction, preserve original allotment and relationships, and do not restore entitlement consumed by linked BOE. | Linked consumed allotment is reversed through transaction history. | Allotment, BOE, audit, reconciliation | 2026-12-05 | Reversal workflow tests to extend |
| BR-12 | Allotment and BOE utilisation | Allotment and BOE are independent utilisation unless explicitly linked by a user. Preserve relationship and utilisation history. Validate quantity and CIF independently. Explicitly linked records need relationship-aware accounting treatment. | `Available = Original entitlement − Allotment usage − BOE usage`; `1,000 − 500 − 300 = 200 KG` | Licence, BOE, allotment, reports | 2026-12-05 | Balance/reconciliation tests to extend |
| BR-13 | Quantity display precision | Maintain central display precision by unit. Apply consistently to UI, Item Pivot, Item Report, BOE, Allotment, PDF and Excel. Retain full calculation precision. Display rounding must not change stored values or balances. | KG 3 decimals, MT 4 decimals, LTR 2 decimals as illustrative defaults. | Masters, UI, reports, Excel, PDF | 2026-12-05 | Precision master pending |
| BR-14 | MITC report visibility | Relevant reports and Excel exports support explicit licence-type filters for all licence types, DFIA only and MITC only. | Active/Expiring reports expose All / DFIA / MITC. | Reports, Excel | 2026-12-05 | Report filter tests to extend |
| BR-15 | Multi-linked import item attribution | New transactions begin as `NOT ATTRIBUTED`. Users may manually assign the entire transaction to one licence or manually split across licences. Never guess or auto-distribute attribution. Validate split quantity and CIF against source totals and preserve audit. | Split quantities and CIF cannot exceed original source totals. | Trade, reports, reconciliation, audit | 2026-12-05 | Manual attribution workflow pending |
| BR-16 | GST treatment | No GST for the selected licence-trade workflow. Do not automatically add GST to these invoices. Preserve configured treatment in invoice calculations and reports. This is the selected ERP rule, not a universal legal conclusion. | GST amount is zero for this workflow. | Trade, invoices, ledgers, reports | 2026-12-05 | Accounting tests to verify |
| BR-17 | TDS treatment | Maintain configured TDS sections, rates and thresholds with effective dates and historical versions. Automatically calculate applicable TDS, allow authorised updates and record deductions in accounting and party ledgers. Actual statutory sections, rates and thresholds must be verified and configured before activation. | TDS uses configured effective rule for transaction date. | Accounting, parties, ledgers | 2026-12-05 | Configured rules pending statutory data |
| BR-18 | Inventory costing | Maintain transaction-level purchase, sale and inventory movements. Preserve original quantities and costs. Allow accountant-entered or adjusted periodic stock valuation/reserves with reasons, dates and audit history. Distinguish transaction history from accounting valuation. | Periodic valuation adjustment does not rewrite purchase history. | Inventory, accounting, P&L, audit | 2026-12-05 | Inventory tests to verify |
| BR-19 | Accounting system of record | ERP is the official system of record for sales and purchase invoices, customer and supplier ledgers, payments and receipts, outstanding balances, bank reconciliation, P&L, adjustments and audit history. Tally is not primary for this workflow. | ERP ledgers are authoritative. | Accounting, migration, reporting | 2026-12-05 | Migration/cutover docs to update |
| BR-20 | Payment approval controls | Authorised accounting users can create and post payments immediately. No separate manager approval workflow is required. Update party ledgers and accounting entries upon posting. Record user, timestamp, reference and audit history. Enforce roles. | Direct posting by authorised accounting user. | Payments, receipts, ledgers, permissions | 2026-12-05 | Existing payment flow to verify |
| BR-21 | Bank account number visibility | Accounting roles can see complete bank account numbers. Do not mask numbers for authorised accounting users. Banking-record access remains permission-controlled. | Full account number visible to accounting role only. | Banking, security, UI | 2026-12-05 | Permission tests to verify |
| BR-22 | Resolved suspense entries | Authorised users can reopen resolved suspense entries. Preserve original bank transaction and previous resolution. Record reversal/correction and new resolution with user, timestamp and reason. Never overwrite historical accounting entries. | Reopen creates audited correction trail. | Bank reconciliation, accounting audit | 2026-12-05 | Reopen workflow pending |
| BR-23 | Historical payment migration testing | Migration acceptance requires three stages: sanitised real-data rehearsal using historical payments, synthetic edge-case testing, and accountant reconciliation. Verify totals, counts, party ledgers, opening balances and outstanding amounts. | Edge cases include duplicates, partial payments, reversals and missing references. | Migration, accounting, QA | 2026-12-05 | Local migration test plan pending |
| BR-24 | Staging and database environment | Final integration and migration testing runs in local development on the user's MacBook using a controlled local database snapshot. No staging-server deployment is authorised. Protect production data and credentials. Future production deployment requires separate approval. | No remote staging smoke claim without later approval. | DevOps, migration, release | 2026-12-05 | Local-only deployment readiness |

## Mandatory cross-module implementation standards

1. One shared allocation engine powers allocation-dependent workflows and reports.
2. Preserve original source identities, transaction IDs and relationships.
3. Calculate and reconcile quantity and CIF independently.
4. Use Decimal arithmetic and avoid floating-point financial calculations.
5. Never manufacture values or force balances to zero.
6. Preserve original source data separately from derived allocation values.
7. Published configurations are immutable and versioned.
8. Simulation is read-only.
9. Commit operations are transactional and idempotent.
10. Historical runs are reproducible using their original configuration and inputs.
11. Exceptions, corrections, reversals and manual relationships have audit history.
12. Excel exports agree with corresponding application reports.
13. Avoid commodity-, item- and SION-specific hardcoded business logic.
14. Use declarative, validated business configuration rather than arbitrary executable user code.
15. Preserve existing approved SION calculations and golden-reference report behaviour.
16. Do not weaken existing tests to make new features pass.

## Discovery status

All 24 previously open business questions have confirmed answers. Implementation and acceptance evidence remain separate workstreams, tracked in `ERP_PROGRESS.md` and `ERP_BLOCKERS.md`.
