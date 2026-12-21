# E132 Cheese Rate Reconciliation and Exception Report

Date: 2026-12-21. Status: READ-ONLY, DRAFT FOR OWNER REVIEW.
Source: local Postgres `lmanagement` (stale schema, NOT production-shaped). No writes, no commit, no migration.
Method: `SionPlanningExecutionService.plan_sion(..., persist=False, mode="ALL", force_plan=True)` for the 14 licences carrying rule 58 plans, run (A) as stored ($7.00) and (B) with rule 58 Cheese row set to $5.50 inside a transaction that was always rolled back (rate verified back to 7.00 afterwards).

## 1. Provenance

| Rate | Origin |
| --- | --- |
| $5.50 | Code-defined and audited: `services/e132_plan.py`, `services/sion_legacy_configurations.py` (rules 003/005/007, CHEESE output mapping), golden case `split_rebalance_exact`, `E126_E132_SEMANTICS_EXTRACTION.md`, tests. |
| $7.00 | DB-only. Rules 37, 38, 40 (inactive) and 58 (ACTIVE), a version chain saved by user id 2 on 2026-08-21 04:25-07:26 UTC. No migration/seed/command writes it. No owner decision found. |

Rule 58: 28 `LicenseItemPlan` rows, 14 licences.

## 2. Reconciliation (rule 58, $7.00 vs $5.50)

Cheese and PKO quantities are identical in both runs (40:60 split cap fixes quantity). Cheese CIF: 1,600,797.87 -> 1,257,769.76, delta **-343,028.11** (USD).
Freed CIF is re-waterfalled to later items:

| Licence | Item | Qty @7.00 | Qty @5.50 |
| --- | --- | --- | --- |
| 3411008159 | Aluminium Foil | 428,888.957 | 466,460.402 |
| 3411008235 | Aluminium Foil | 629,817.862 | 643,631.162 |
| 3411008503 | Aluminium Foil | 62,066.382 | 62,965.000 |
| 3411008503 | Cereals Flakes | 0 | 17,482.214 |
| 3411008504 | Aluminium Foil | 19,504.657 | 24,868.233 |
| 3411008983 | Cereals Flakes | 143,813.042 | 245,783.128 |

Per-licence Cheese qty (kg) / Cheese CIF @7.00 / @5.50 / delta:

| Licence | Qty | @7.00 | @5.50 | Delta |
| --- | --- | --- | --- | --- |
| 5211007631 | 0.190 | 1.33 | 1.04 | 0.28 |
| 3411008159 | 112,714.328 | 789,000.30 | 619,928.80 | 169,071.49 |
| 3411008235 | 41,439.900 | 290,079.30 | 227,919.45 | 62,159.85 |
| 3411008503 | 10,854.218 | 75,979.53 | 59,698.20 | 16,281.33 |
| 3411008504 | 16,090.732 | 112,635.12 | 88,499.03 | 24,136.10 |
| 3411008983 | 47,586.042 | 333,102.29 | 261,723.23 | 71,379.06 |

Remaining CIF: unchanged on all licences except 5211007631 (166,421.59 -> 166,421.87). 3411008983 is 0.00 in both. The other 8 licences have zero Cheese quantity (no effect). Note: the 1-cent difference vs the earlier estimate (343,028.12) is rounding.

## 3. Exceptions

| # | Exception | Severity | Action needed |
| --- | --- | --- | --- |
| E1 | Active rule 58 Cheese $7.00 != audited $5.50; drives 28 persisted plans | HIGH | Owner: confirm authoritative rate + effective date |
| E2 | ~$343k Cheese CIF overstated vs $5.50; shifts to Aluminium Foil / Cereals Flakes | HIGH | Owner: historical licences keep $7.00 or move to $5.50 |
| E3 | Licences 3411007663, 3411007774, 3411008036: persisted rule 58 rows but `SKIPPED_NO_MATCH` under current rules (both runs) | MEDIUM | Review; stale plans or rule drift |
| E4 | Rule-level `max_unit_price` inconsistent across chain (37: $5.00; 38/40/58: $7.00) | LOW | Confirm cap intent |
| E5 | Rules 37/38/40 inactive versions retain $7.00 | LOW | Informational |
| E6 | 5211007631: tiny Cheese qty 0.190 kg (rounding-scale plan) | LOW | Review |

## 4. Not covered (limits)

- BOE debit and allotment/reservation effects not assessed (preview does not use a production-shaped snapshot).
- Production not checked; local schema is stale. `created_by` user 2 not resolved.
- Planned-CIF field empty in rows; CIF derived as qty x rate.

## 5. Owner decisions required

1. Is $5.50 authoritative for E132 Cheese? (evidence: yes)
2. If $7.00 was intended: effective date; do the 14 licences keep it?
3. Is rule 58 test data to exclude from the dry run?
4. Disposition of E3 licences.

No rate, plan, or data has been changed. Next: production-shaped snapshot, then BOE/allotment reconciliation.

## 6. BOE debit and allotment exposure (read-only SQL, local DB, 14 rule-58 licences)

Raw sums (BOE rows with `transaction_type='D'`; allotment items with `is_boe=false`). Not de-duplicated against each other, so an overlap is possible. Treat as indicative.

| Licence | BOE rows | BOE debit CIF FC | Allot rows | Unlinked allot CIF FC |
| --- | --- | --- | --- | --- |
| 3411007663 | 27 | 853,599.14 | 17 | 858,445.71 |
| 3411007774 | 24 | 675,494.91 | 14 | 675,089.78 |
| 3411008036 | 32 | 754,710.16 | 21 | 703,223.44 |
| 3411008044 | 29 | 772,934.87 | 21 | 783,111.88 |
| 3411008045 | 26 | 742,000.40 | 16 | 749,650.67 |
| 3411008150 | 66 | 6,756,852.08 | 56 | 6,498,333.85 |
| 3411008158 | 23 | 1,813,503.33 | 18 | 1,825,002.06 |
| 3411008159 | 20 | 814,273.29 | 9 | 823,945.42 |
| 3411008234 | 14 | 329,638.31 | 4 | 333,939.88 |
| 3411008235 | 10 | 1,231,462.82 | 5 | 1,392,348.47 |
| 3411008503 | 15 | 357,303.74 | 6 | 401,122.87 |
| 3411008504 | 9 | 228,134.61 | 4 | 305,766.04 |
| 3411008983 | 0 | 0 | 0 | 0 |
| 5211007631 | 46 | 124,619.62 | 6 | 0 |

Findings: 13 of 14 licences have real BOE debits, so a re-plan at $5.50 must be capped by actual debit (service already does via `aggregate_license_usage`). Unlinked allotment CIF exceeds BOE debit on 9 licences; needs reservation-mismatch review (E7, MEDIUM). Licence 3411008983 has no BOE/allotment rows, so its plan is pure planning. Not yet done: de-duplicated debit list, reservation mismatch list, restore into scratch DB.


## 7. De-duplicated debit list (14 rule-58 licences)

Method: read-only call of the app's own `aggregate_license_usage` (`planning_usage_reconciliation.py`) per licence inside a read-only transaction. It counts eligible BOE debits plus only allotment items with `allotment.bill_of_entry` null, `allotment.is_boe=False` and `item.is_boe=False`. Allotments already tied to a BOE are therefore not double-counted. Local DB only, not production.

| Licence | BOE debit CIF FC | Open allotment CIF FC | De-dup total | Unmapped rows |
| --- | --- | --- | --- | --- |
| 5211007631 | 124,619.62 | 0.00 | 124,619.62 | 5 |
| 3411007663 | 853,599.14 | 0.00 | 853,599.14 | 9 |
| 3411007774 | 675,494.91 | 0.00 | 675,494.91 | 9 |
| 3411008036 | 754,710.16 | 1,515.20 | 756,225.36 | 16 |
| 3411008044 | 772,934.87 | 35,652.66 | 808,587.53 | 19 |
| 3411008045 | 742,000.40 | 0.00 | 742,000.40 | 16 |
| 3411008150 | 6,756,852.08 | 17,074.80 | 6,773,926.88 | 59 |
| 3411008158 | 1,813,503.33 | 205,414.91 | 2,018,918.24 | 20 |
| 3411008159 | 814,273.29 | 0.00 | 814,273.29 | 8 |
| 3411008234 | 329,638.31 | 0.00 | 329,638.31 | 4 |
| 3411008235 | 1,231,462.82 | 132,480.00 | 1,363,942.82 | 5 |
| 3411008503 | 357,303.74 | 38,364.42 | 395,668.16 | 6 |
| 3411008504 | 228,134.61 | 86,261.82 | 314,396.43 | 5 |
| 3411008983 | 0.00 | 0.00 | 0.00 | 0 |
| **Total** | **15,454,527.28** | **516,763.81** | **15,971,291.09** | |

Findings:
- Raw allotment CIF in section 6 was about 15,349,980 (13 licences). After the app's de-duplication only 516,763.81 remains, so about 14.83M was already represented by BOE or flagged as BOE. **E7 is largely a counting artefact, not a reservation mismatch.** Only the 7 licences with a non-zero open allotment (3411008036, 3411008044, 3411008150, 3411008158, 3411008235, 3411008503, 3411008504) remain to review.
- 5211007631: the 121,513.79 raw `is_boe` allotment CIF is excluded as BOE-linked.
- "Unmapped rows" are BOE/allotment rows with no planning target. They still count toward licence usage but cannot be assigned to a plan item (new exception **E8**, needs target-mapping review).
- Exact-row matching (item, qty, CIF) found only 2 coincident pairs (3411008150, 338,050.00), so the exclusion is by link flags, not by amount equality. Which flag excludes each allotment row was not itemised.

Limits: local stale schema; the row-level duplicate list (BOE rows duplicated on bill/item/qty/CIF) returned zero exact duplicates for these licences. Production data still needed. No writes were made.

## 8. E8 Root Cause Analysis (read-only, local DB)

Method: `aggregate_license_usage` per licence (read-only txn), `unmapped_usage` rows joined to the import item (HSN prefix, whether the item has a `LicenseItemPlan`). 181 rows classified by status/HSN/plan-presence (not itemised per BOE number; the per-row list is reproducible with the same call).

| Source | Persisted status | Rows | CIF FC |
| --- | --- | --- | --- |
| BOE | UNMAPPED_AMBIGUOUS | 142 | 13,177,211.50 |
| BOE | UNMAPPED_NO_TARGET | 28 | 597,364.32 |
| ALLOTMENT | UNMAPPED_AMBIGUOUS | 11 | 516,763.81 |

Largest buckets: HSN 1513 ambiguous, item in plan: 60 BOE rows, 7,590,245.31 (split PKO/Cheese source: two targets by design, category E/H); HSN 0802 ambiguous, item not in plan: 32 rows, 2,901,738.95 (item has no E132 plan row: category A/H); HSN 7607 ambiguous in plan: 10 rows, 861,934.04. NO_TARGET rows are HSN 1302/0713/3902/2106/1514/3913/0802/1513 (no deterministic target).
Root cause (all rows): the status is persisted on `BillOfEntry`/`AllotmentModel` (`planning_mapping_status`, default UNMAPPED_AMBIGUOUS) by the deterministic backfill (`license` migration 0038, `backfill_planning_actual_targets`); `aggregate_license_usage` only honours it (planning_usage_reconciliation.py:124-181). DB-wide BOE statuses: MAPPED_EXPLICIT 4,148; UNMAPPED_AMBIGUOUS 915; UNMAPPED_NO_TARGET 9,711. Confidence: high for mechanism; medium for per-row category (A-I) since not itemised. No application mapping defect proven; no rows reassigned (rule: never assign unknown rows).

## 9. Allotment Flag Analysis

Inclusion condition (code): `allotment.bill_of_entry` null AND `allotment.is_boe=False` AND `item.is_boe=False`; otherwise excluded.
Result for the 14 licences: every excluded row is BOE-linked with `allotment.is_boe=True` (all licences), except 5211007631 (6 rows, 121,513.79 excluded via `item.is_boe`). Included (open) rows: 3411008036 1 / 1,515.20; 3411008044 2 / 35,652.66; 3411008150 1 / 17,074.80; 3411008158 3 / 205,414.91; 3411008235 1 / 132,480.00; 3411008503 1 / 38,364.42; 3411008504 2 / 86,261.82 (total 11 / 516,763.81). 3411008983: no allotments. Exclusion is correct by design (BOE debit already counted); not verified against production. No flags changed.

## 10. Reservation Mismatch Analysis

Partially done. Findings: no negative qty/CIF allotment items DB-wide; 6 allotment items whose CIF exceeds their import item CIF (DB-wide, not yet itemised for the 14); 10,524 BOE debit rows have no allotment item for their item (normal for direct BOEs). Reservation lifecycle (release/reactivation fields) not traced; orphan/duplicate-consumption checks NOT done. Open.

## 11. Application vs SQL Parity

Partial. Exact-duplicate BOE rows: 0. Raw SQL allotment sums (sec. 6) vs app (sec. 7): the 14.83M difference is fully explained by the BOE-link/`is_boe` exclusions in section 9. Independent SQL reconstruction of BOE/open-allotment totals matches the app only at BOE level (sec. 6 BOE sums = app); full record/licence/total parity table with reserved/consumed CIF NOT built.

## 12. Confirmed Software Defects

None confirmed. Observation: the stale-schema local DB, persisted ambiguous statuses and the active $7.00 rule 58 are data/configuration issues, not code defects.

## 13. Implemented Fixes

None (no code changed). Business rules, rates, rules, flags unchanged.

## 14. Regression Test Results

No tests run this session (no code changed). Baseline from earlier session unchanged: 125 passed, flake8 clean (not re-run).

## 15. Remaining Data Exceptions

E1-E6 (sec. 3); E7 narrowed to 7 licences / 516,763.81 open allotments; E8 181 unmapped rows / 14,291,339.63 CIF FC (class-level, sec. 8); 6 allotment items over import-item CIF (unitemised).

## 16. Production Validation Readiness

Snapshot `backups/snapshots/e132_snapshot_20261221.dump` (see manifest) exists, not restored. Proposed procedure: create isolated scratch DB, `pg_restore` with owner approval, run with `TESTING=true`, re-run the sec. 7/8/9 scripts and compare. STOP: explicit approval needed before any restore. Production dump still required (local schema stale).

Not done in this pass: independent second-agent review, itemised per-row E8 list, full reservation trace, full parity table, full backend suite/ruff/frontend.

## 17. Completion pass (read-only, local DB, 2026-12-21)

**Parity (sec. 11, completed for BOE and open allotment).** Independent SQL (`sum(rowdetails.cif_fc) where transaction_type='D'` per licence) equals `aggregate_license_usage` BOE CIF (mapped + unmapped) exactly on all 14 licences (diff 0.000 each; total 15,454,527.28). Independent SQL open allotment (`not allotment.is_boe and not item.is_boe`) = 516,763.81 over 11 rows = app value. No join multiplication, NULL or rounding differences. Reserved/consumed split is not a separate stored quantity in this schema (no reservation table; the BOE link / `is_boe` flags are the lifecycle), so those two measures are not applicable.

**Reservation checks (sec. 10, completed to schema limits).** Duplicate allotment items (same item+allotment): 0. Orphan allotment items (no import item): 0. Negative qty/CIF: 0. Six DB-wide allotment items exceed their import-item CIF (allotment ids 295, 602, 9147, 9995, 10033, 10054); **none belong to the 14 rule-58 licences** (different licence numbers: 0310831148, 0310681614, 0310833701, 0310835311, 0310837961, 0310838862). Two are open (allotment 295, 602: 10,628.37 vs 0.01; 27,543.45 vs 1.00), four are BOE-flagged. Classified as historical data exceptions (E9), not code defects; no records changed.

**Defects / fixes:** none confirmed, none implemented. **Tests (actually run, `TESTING=true`):** `test_e132_plan.py` + `test_e132_auto_plan.py` + `test_sion_legacy_configurations.py` = 104 passed, 0 failed (62.5s); flake8 on `e132_plan.py` and `test_e132_auto_plan.py` clean. Full backend suite, frontend and ruff not run (no code changed).

**Still open:** itemised per-row E8 list; independent second-agent review (no reviewer available in this environment); production-shaped validation (snapshot restore needs owner approval; local schema stale).

## 18. Itemised E8 list (read-only, local DB, 2026-12-21)

File: `docs/engineering/E132_E8_ITEMISED.csv` — 181 rows, one per unmapped BOE/allotment row for the 14 rule-58 licences (licence, source, record id, BOE no./invoice, import item id, serial, HSN, qty, CIF FC, mapping status, root-cause class). Generated by `aggregate_license_usage(...)["unmapped_usage"]` in a read-only transaction.

Counts: BOE `UNMAPPED_AMBIGUOUS` 142, BOE `UNMAPPED_NO_TARGET` 28, allotment `UNMAPPED_AMBIGUOUS` 11.
Classification: NO_TARGET = class A (missing planning target); AMBIGUOUS = class E/F (multiple candidate targets persisted by the earlier backfill). Confidence: medium; the per-row cause beyond the persisted status was not verified. No row was reassigned, no data changed.

## 19. Independent review of the E8 list (2026-12-21)

Method: separate read-only script that did not call `aggregate_license_usage`. It re-selected BOE debits (`eligible_boe_debits_for_license`) and open allotment items directly and filtered on the persisted `planning_mapping_status` / null `planning_target_item`. Then it compared the result with `E132_E8_ITEMISED.csv`.

| Check | Result |
| --- | --- |
| Row count | 181 in both (BOE ambiguous 142, BOE no-target 28, allotment ambiguous 11) |
| Missing from CSV / extra in CSV | 0 / 0 (record-id set equality) |
| Duplicate (source, record_id) keys | 0 |
| CIF FC total | 14,291,339.63 in both |
| Blank HSN / serial | 0 / 0 |

Challenges (not defects):
- The 14.29M unmapped CIF is about 89% of the 15.97M de-duplicated usage. Mapping gaps do not change licence-level usage, but any per-item reconciliation of these 14 licences is mostly unattributed.
- Root-cause classes (A for no-target, E/F for ambiguous) come only from the stored status, so they are unproven. Candidate-target lists per ambiguous row were not derived. Confidence stays medium.
- Mapping status is stored on the BOE/allotment header, so every line of a bill inherits it. Row-level attribution is not independent.
- Local stale schema; production not checked. No writes, no row reassigned.

Verdict: the list is complete and accurate against the source data. Class labels need candidate-target evidence before any fix.

## 20. Candidate targets for E8 rows (read-only)

Method: for each of the 181 E8 rows, `resolve_targets_for_source(import_item)` (`planning_actual_target_mapping.py`) was run in a read-only transaction against the CURRENT active rules. This is the same resolver that stamps mapping status, so candidates are configuration-derived, not name-guessed. Itemised output: `E132_E8_CANDIDATES.csv` (adds `n_candidates`, `candidate_targets`, `sion_count`). Every licence has exactly one SION. No row was reassigned.

| Stored status | Candidates now | Rows |
| --- | --- | --- |
| UNMAPPED_AMBIGUOUS | 2 | 118 |
| UNMAPPED_AMBIGUOUS | 1 (unique today) | 35 |
| UNMAPPED_NO_TARGET | 1 | 21 |
| UNMAPPED_NO_TARGET | 2 | 6 |
| UNMAPPED_NO_TARGET | 0 (truly no target) | 1 |

Candidate sets by CIF FC (rows / CIF):
- Ambiguous: CHEESE | PALM KERNEL OIL 76 / 8,603,866.04; APPLE DICES | FOOD FLAVOUR 42 / 3,292,843.10; ALUMINIUM FOIL 13 / 931,629.22; Yeast 11 / 622,406.61; CEREALS FLAKES 11 / 243,230.34.
- No-target: Yeast 17 / 298,096.12; CEREALS FLAKES 4 / 98,143.83; APPLE DICES | FOOD FLAVOUR 1 / 94,617.37; ALUMINIUM FOIL | PP 3 / 71,985.92; CHEESE | PALM KERNEL OIL 2 / 29,289.47; none 1 / 5,231.61 (licence 5211007631 serial 3, HSN 39139090).

Findings:
1. 118 ambiguous rows are genuine split sources (two candidates, e.g. the 40:60 PKO/Cheese split). They cannot be assigned without an explicit owner/user choice; the app forbids guessing.
2. 35 ambiguous rows now resolve to ONE candidate. The stored status is stale or inherited from the BOE/allotment header (a header with lines for several targets is stamped ambiguous). These are the safe candidates for deterministic re-resolution, but only through an approved backfill.
3. 27 of 28 no-target BOE rows (21 + 6) now have candidates. The status was stamped before the rules existed or changed. Only 1 row is truly unmappable (class A confirmed).
4. Class refinement: ambiguous-1 and no-target-with-candidates are class F (historical/stale status); ambiguous-2 are class E (legitimate split, needs choice); the single zero-candidate row is class A.
5. Resolver result depends on the current rule set, which includes rule 58 ($7.00 rows); candidate sets are unaffected by the rate.

Limits: local stale schema; candidates are today's configuration, not what was configured when each row was stamped. Not a recommendation to assign. Next: owner decision on 118 split rows; any re-resolution of the 62 resolvable rows is a historical write needing approval.

## 21. Minimal reuse-first schema proposal (PROPOSAL ONLY - nothing applied)

Principle: reuse `SionPlanningRule`, `LicenseItemPlan`, and the existing `planning_target_item` / `planning_mapping_status` / `planning_mapping_source` fields on `BillOfEntryModel` and `Allotment`.

1. **E8 re-resolution (62 rows now unique/resolvable): NO schema change.** Use existing fields; set `planning_mapping_source` to a new value (e.g. `BACKFILL_UNIQUE_TARGET`) and status `MAPPED_DETERMINISTIC`. Needs a data-only management command: dry-run default, `--apply` flag, idempotent, transaction per BOE/allotment, skips rows whose status is already mapped. Requires owner approval to run. The 118 true splits and 1 no-target row stay unmapped until owner/user selection (existing `validate_explicit_target` path).
2. **Cheese rate effective date ($5.50 from 2026-12-21): one nullable column** `effective_from` (DateField, null) on `SionPlanningRule`, with the planner ignoring rules whose `effective_from` is in the future and historical plans keeping their rule link. Alternative with zero schema change: deactivate rule 58 and create a new versioned rule (the existing editor already versions this way) - but that is a rule/data write needing approval, and does not record an effective date. Recommend the nullable column only if the owner wants date-gated rates.
3. **Plan provenance:** `LicenseItemPlan` already links `planning_rule`; no new column needed to know which rule/rate produced a plan. Rate snapshot per plan is optional and NOT recommended now.
4. **No new tables, no changes to posted financial records, no backfill of historical plans.** Rule 58 is untouched.

Order: owner review -> approve (1) and/or (2) -> migration review -> run on scratch DB (needs restore approval) -> production.

## 22. Rule 80 Group 1 / PKO product-mapping simulation (NOT published)

Proposed Rule 80 expression (description OR-match): CHEESE, CREAM, BUTTER, SUNFLOWER, CANOLA, RAPESEED (one canonical CANOLA / RAPESEED pool, no double count), plus PALM KERNEL / word PKO for the 40% $1.80 group. Rows unchanged (PKO 40% @1.80, Group 1 60% @5.50). Rules 69/81/E5 untouched; original descriptions/HSN not modified.

Method: `SionPlanningExecutionService.plan_sion(E132, persist=False)` run twice (current Rule 80 vs proposed) inside a rolled-back transaction on local `lmanagement`; `LicenseItemPlan` stayed 2,298 rows. Not production.

Result: 62 of 106 licences change; 4 move SKIPPED_NO_MATCH -> PREVIEWED.

| Item | dQty (kg) | dCIF FC |
| --- | --- | --- |
| CHEESE (Group 1) | +729,010.874 | +2,733,674.71 |
| PALM KERNEL OIL | -154,130.516 | -277,434.93 |
| CEREALS FLAKES | -465,304.099 | -325,712.87 |
| ALUMINIUM FOIL | -0.915 | -4.12 |
| PP | +0.054 | +0.06 |

Findings:
- The change is large and mostly new Group 1 allocations on licences that previously had zero Cheese; waterfall CIF is pulled from Cereals Flakes. Owner must confirm intent before publishing.
- Small deltas (<1 kg) on 0311052395, 0511038690/91, 0511040275/55 are waterfall rounding, not a duplicated adjustment; no licence shows a repeated 8.188 kg shift. A row-level check of 8.188 kg against a specific licence was not done (source licence not identified).
- Group 1 and PKO are pooled by expression only; the engine still applies PKO 40 : Group 1 60 on the matched source quantity. Whether PKO source items should join the pooled quantity is an owner decision.
- Not done: applying the rule, historical rewrite, unit tests for the expression.

## 23. Disambiguation of ambiguous E8 BOE rows by BOE product name (read-only proposal)

Source: `BillOfEntryModel.product_name` (a BOE row has no description of its own; the licence import item description is identical for both candidates). Keyword match, local `lmanagement`, no writes. Output: `E132_E8_DESCRIPTION_PROPOSAL.csv` (112 BOE rows; the 6 allotment rows are not covered).

| Pair | Basis | Rows | CIF FC |
| --- | --- | --- | --- |
| Cheese / PKO | Group 1 keyword (cheese, cream, butter, sunflower, rapeseed, canola) | 59 | 4,494,316.80 |
| Cheese / PKO | PKO / palm kernel keyword | 9 | 3,638,600.55 |
| Cheese / PKO | No name | 3 | 213,249.49 |
| Cheese / PKO | Other product name | 1 | 42,170.45 |
| Apple Dices / Food Flavour | Apple keyword | 4 | 339,702.22 |
| Apple Dices / Food Flavour | Other product (nuts, raisins, monk fruit, etc.) | 36 | 2,838,628.48 |

Findings: 72 rows (8.47M CIF) resolve by name; 40 do not. The 36 "other product" rows fit neither candidate, so they may be mis-mapped; they need an owner decision. Names are free text, so this is medium confidence. Nothing reassigned; applying would be a historical write via `validate_explicit_target` and needs approval.

## 24. Trace of the 40 unresolved E8 BOE rows (read-only)

Source: `E132_E8_DESCRIPTION_PROPOSAL.csv`, rows with no proposed target. 40 rows, CIF FC 3,094,048.42, grouped by BOE product name.

| Pair | BOE product name | Rows | CIF FC | Licences |
| --- | --- | --- | --- | --- |
| Apple Dices / Food Flavour | Hazelnut | 15 | 1,097,308.48 | 3411008036, 044, 045, 150, 159 |
| Apple Dices / Food Flavour | Brazil nut(s) | 9 | 1,141,973.01 | 3411007774, 008036, 044, 045, 150 |
| Apple Dices / Food Flavour | Raisins / rasins | 6 | 429,629.70 | 3411008045, 150 |
| Apple Dices / Food Flavour | Cheese / cream cheese | 5 | 161,817.29 | 3411008036, 044, 045 |
| Apple Dices / Food Flavour | Monk fruit | 1 | 7,900.00 | 3411007774 |
| Cheese / PKO | (no name) | 3 | 213,249.49 | 3411008158, 3411008504 |
| Cheese / PKO | Olive oil | 1 | 42,170.45 | 3411008044 |

Findings: 36 rows sit on an Apple Dices / Food Flavour licence item (HSN 08029900) but the bill product is a different good. Neither candidate fits, so these look like items imported against a licence line that does not match the E132 planning targets (class F/H). 5 of them are cheese lines debited against the nut/flavour item, so they cannot be reassigned to Cheese without an owner decision. 3 rows have no product name; 1 is olive oil. Nothing reassigned.

## 25. Owner decision: 40 unresolved E8 BOE rows stay unmapped

Owner decision: leave the 40 rows (CIF FC 3,094,048.42) unmapped. They remain `UNMAPPED_AMBIGUOUS` / no target, still count toward licence usage, and stay listed as exceptions in the reconciliation panel. No reassignment, no `--apply` for these rows. The 72 description-resolved rows are a separate decision.

## 26. Trace of the 72 description-resolved E8 BOE rows

Source: `E132_E8_DESCRIPTION_PROPOSAL.csv` (read-only). 72 rows, CIF FC 8,472,619.57, 10 licences. Nothing reassigned.

| Proposed target | Rows | Qty | CIF FC | Bill product names |
| --- | --- | --- | --- | --- |
| Group 1 (Cheese pool) | 59 | 899,114.35 | 4,494,316.80 | Cheese 36, Rapeseed 9, Sunflower 5, Cheese & Butter 4, Cream 4, Cream & Butter 1 |
| PKO | 9 | 2,038,962.00 | 3,638,600.55 | Palm Kernel Oil 8, PKO 1 |
| Apple Dices | 4 | 24,840.00 | 339,702.22 | Apple Dices 4 |

By licence (CIF FC): 3411008150 3,694,620.59 (29 rows); 3411008158 1,474,780.25 (12); 3411008235 1,045,914.11 (2, both PKO); 3411008159 552,643.48 (4); 3411008045 468,247.72 (6); 3411008503 357,303.74 (5); 3411008234 324,360.26 (3); 3411008044 282,234.89 (7); 3411008504 218,022.20 (2); 3411008036 54,492.33 (2).

Findings:
- Sunflower/Rapeseed -> Group 1 matches the clarified Rule 80 pool; consistent.
- 3411008235: both PKO rows (1,045,914.11) are the rows that drive its Cheese/PKO skew; applying would attribute them to PKO.
- 3411008503: the 5 resolved rows equal its whole BOE debit (357,303.74).
- Basis is free-text product name only (medium confidence); no row-level item evidence. Applying = historical write via `validate_explicit_target`, needs approval; re-export E8 CSV first (stale rows exist).

## 27. Decision: 72 description-resolved E8 BOE rows stay unmapped

Owner decision: leave the 72 rows (CIF FC 8,472,619.57; 59 Group 1, 9 PKO, 4 Apple Dices) unmapped. No `validate_explicit_target` apply, no reassignment. Rows keep their `UNMAPPED_AMBIGUOUS` status, still count toward licence usage and still appear as exceptions in the reconciliation panel. Consequence: licence 3411008235 keeps its Cheese/PKO skew on replan.

## 28. Trace of the 6 ambiguous allotment rows (read-only)

Source: `E132_E8_CANDIDATES.csv`. These are the open-allotment rows with two candidate targets (the other 5 allotment E8 rows have one candidate each and are re-resolvable). Total 6 rows, qty 36,952, CIF FC 330,041.15.

| Licence | Allotment id | Ref | Item/serial | HSN | Qty | CIF FC | Candidates |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 3411008158 | 27628 | 117018 | 36971 / 7 | 15132110 | 2,485 | 21,696.54 | Cheese / PKO |
| 3411008158 | 27627 | 8821803 | 36971 / 7 | 15132110 | 2,880 | 32,947.20 | Cheese / PKO |
| 3411008158 | 27665 | 951/2026/00 | 36971 / 7 | 15132110 | 19,347 | 150,771.17 | Cheese / PKO |
| 3411008504 | 27629 | 58340 | 39859 / 7 | 15132110 | 3,960 | 10,113.84 | Cheese / PKO |
| 3411008503 | 27017 | IN PLAN | 39855 / 9 | 08029900 | 2,774 | 38,364.42 | Apple Dices / Food Flavour |
| 3411008504 | 27018 | IN PLAN | 39861 / 9 | 08029900 | 5,506 | 76,147.98 | Apple Dices / Food Flavour |

Subtotals: Cheese/PKO 4 rows, 28,672 kg, 215,528.75; Apple Dices/Food Flavour 2 rows, 8,280, 114,512.40.

Findings:
- HSN is identical for both candidates, so HSN cannot choose. Unlike BOE rows, allotments carry no bill product name, so the description method of section 23 does not apply.
- Cheese/PKO: all 3 rows on 3411008158 share one licence item (36971). Unit CIF/kg differs (8.73, 11.44, 7.79), so price does not point to one target either (Cheese $5.50 vs PKO $1.80 planning rates are not actual prices).
- The 2 "IN PLAN" rows are planning-stage allotments; their target is whatever the allotment was planned for, which is not stored on the row.
- These rows stay in licence usage (open allotment CIF) and in the reconciliation panel exceptions. No reassignment made.

Decision needed: leave unmapped, or give explicit per-row targets (via `validate_explicit_target`). No code, data or rule changes.
