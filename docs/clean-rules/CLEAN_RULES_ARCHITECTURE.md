# Clean Rules Architecture (proposal, awaiting owner review)

## Status
Audit complete (7 docs in this folder; raw parts in `audit-parts/`). **No implementation started.** ~190 rule rows, ~40 duplicate clusters, ~55 conflicts across 5 areas (counts from parts; not de-duplicated across parts).

## Key audit findings needing your attention
1. **E132 "Rule 80 / Rule 81" do not exist** in code, seeds, migrations or tests (per prior local-DB audit max rule id is 79). Rule 69 is a standalone PKO rule, not a 40% row. The real 40/60 split is rule 58 (VEG OIL, priority 5) beside standalone CHEESE 39 and PKO 69. CHEESE price differs: 5.50 in code vs 7.00 in DB rule 58. The directive's Rule 80/69/81 wording needs your confirmation of which ids you mean (ids are DB pks, not constants).
2. **Null-DFIA threshold** literal 100 in 6+ places; two reports and Item Pivot default use 200.
3. **Balance**: three live formulas + 5 cache writers; MV SQL subtracts INR from USD (MVs unscheduled/unused).
4. **Float arithmetic on money** throughout FE and JSON report views; 5 rounding methods; no currency field in balance math.
5. **`MI="NP"`** in core/constants.py contradicts production `MI` code (verify data).
6. **Hidden-BOE bypass** via trade create/`update_invoice_no`; duplicate/unlocked invoice numbering.
7. `RULE_AUTO_LINK` documented as off but absent in code. Accounting, UDIN registry, shipping bills: no code in repo (out of scope per owner: no shipping bill).

## Where it lives
The repo has no `backend/core/`. Follow the existing layout: **`backend/apps/core/business_rules/`** with `registry.py, engine.py, exceptions.py, audit.py, versioning.py` and `domains/{license,dfia,cif,fob,boe,allotment,sion,planning,pivot,reconciliation,reporting}_rules.py`. Skip `evaluator.py`/`validators.py` unless a domain needs them (no speculative abstraction). Rules are pure functions on `Decimal` with a `@rule(id, version, effective_from)` decorator; existing canonical services (e.g. `LicenseBalanceCalculator`, `paired_allocation_max`, Item Pivot engine) are WRAPPED, not rewritten, so behaviour is preserved.

DB-backed registry/versioning: only for rules that truly change over time (SION norms/percentages, tolerances, thresholds). Code-defined for the rest. Explanations via an append-only `RuleEvaluation` log (rule id+version, inputs, outputs, result, actor, related object, override reason) written only for significant decisions (allocate, BOE post, plan apply).

## Proposed increments (each reviewable, tests first, no behaviour change unless approved)
1. Constants + rounding/currency policy module (thresholds 100/200, tolerances, rounding) — replace literals.
2. License/DFIA balance + status/expiry single authority.
3. Allotment/BOE ($20 buffer, final settlement, tolerances).
4. SION/planning/pivot single engine path; Item Report aligned to pivot decisions.
5. Reporting/dashboard consume the above; retire/fix MVs.
6. Frontend: delete `constants.js` dead rules, replace FE math with API fields + explanation display.
7. Versioned rule tables + `RuleEvaluation` log (reversible migrations).

## Approvals needed before any behaviour change
- Null threshold 100 vs 200 (and the 30/60/15/0-day grace windows, FE 7/15 bands).
- Canonical balance formula (customs vs raw) and MV fate.
- Rounding method per quantity type (HALF_UP vs HALF_EVEN vs ROUND_UP; allotment cent rounding; trade amount 1.00 vs 1.01).
- CHEESE price 5.50 vs 7.00; CIF-short policy per engine (owner decision #1 scope).
- Hidden-BOE bypass fix and invoice numbering locking.
- `MI`/`NP` constant; RULE_AUTO_LINK.
Approved decisions (D1-D4, D-A..D-F, E126 50:50, HSN/SION Not-verified, %-pool at allocation) are treated as settled.
