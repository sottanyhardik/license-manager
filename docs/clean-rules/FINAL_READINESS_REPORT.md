# Final Readiness Report: Clean Rules programme (refreshed in Increment 19)

Date 2027-01-01. Branch feature/fix-to-production. Nothing deployed. Nothing was pushed when this was written; the branch (including this report) was pushed to origin afterwards (origin `6bff8cab`). Supersedes the Increment 9 version.

## Verdict
**Still NOT complete and NOT approved for production under the directive's own acceptance criteria.** Since Increment 9 all the owner decisions that were
blocking work have been made and implemented (null threshold, rounding, CIF-short floor, is_boe authority, stored quantity writer, strict expiry,
dead-code removal, E132 rule ids), and every change is tested. What is still missing is the part the directive calls the core deliverable: one authoritative
rule engine for every domain (registry, versioning, explanations), plus removal of frontend financial maths, an independent QA pass and a
clean-checkout verification. One rule edit (E132 rules 58/69) and a few owner-facing items are still open; see the register.

## What landed (commits on this branch)
| Inc | Commit(s) | Change |
|---|---|---|
| 0-3 | 21687188, 8b9f53a9 | audit (7 docs + parts); `core/business_rules/policy.py` (thresholds, money rounding, expiry helpers); BOE create keyed on the DB unique key; hidden-BOE bypass closed (C-06); invoice-number lock (C-07); CIF ceiling re-checked under the licence lock |
| 4 | 3f244625 | single pivot-status tolerance |
| 5 | 2040d673 | critical-expiry card counts all licences; `MI` constant fixed (+30 MITC licences in reports) |
| 6 | 7d115435 | exact-decimal trade amounts in the form; zero-safe balance fallback; dead `constants.js` removed |
| 7-9 | cc2b61fe, c442403b, de9c19f8 | DB review, QA report, first readiness report |
| 10 | c1927986 | HALF_UP money rounding in BOE export and `update_exchange_rate`; licence list states its $200 cut-off ("Min balance $200") |
| 11 | 76d0d346 | CIF-short before/after diff (read-only) |
| 11 | cc92090b | CIF-short: keep quantity, lower rate, floored at 50% of rule price; optional `cif_ceiling` for the canonical stage |
| 12 | 216a2e8a, 966dd8a0 | approved dead code removed (legacy allotment services, second invoice generator, report service, query builder, `EXPIRY_DAY`); legacy materialized views dropped by reversible migration `core.0020` |
| 13 | f366c51f | strict "active" in Item/Planned/Pivot reports; explicit "include recently expired (days)" option |
| 14 | 624b8d21 | `is_boe` follows the BOE link: `m2m_changed` signal + migration `allotment.0016` |
| 15 | d40aae77 | stored item-quantity writer shares the Decimal service formula (3dp, hidden BOEs excluded) |
| 17-18 | c6b2dbe5, a47f1c31 | E132 invariants checked by meaning (`check_e132_rule_invariants`); rule 58/69 edit checklist |
Other sessions' related commits (SION workspace, allotment ledger rows, `is_boe` cleared on BOE delete) are in the same range and not claimed here.

## State of the local database (`lmanagement`, verified today)
- Migrations `allotment.0016` and `core.0020` are **applied**; `migrate --plan` is empty; `makemigrations --check` is clean.
- `is_boe` drift: **0** (was 4,821); legacy materialized views: none.
- E132 rules 58 and 69 still hold their **old** expressions; `check_e132_rule_invariants` still **fails** (28 real lines match both). The edit is not applied.
- Not re-verified: whether the nightly job has refreshed stored item quantities yet (the 155 stale and 30 hidden-BOE items).

## Verification run today
| Gate | Result |
|---|---|
| Backend full suite (`pytest -n 3`, 3,753 tests) | 3,747 passed, 4 xfailed, 1 failed + 1 error. Both are `test_license_ledger_package_jobs.py` (shared username collision under parallel workers); the file passes serially (5/5) |
| `makemigrations --check` / `migrate --plan` | clean / empty |
| Frontend `tsc --noEmit` | clean |
| ESLint | 0 errors, 8 warnings |
| Vitest | 130 files, 867 tests passed |
| Playwright, real backend on a disposable DB: boe-flows, trade-flows, money-flows, pivot-render | 41/41 passed, no flakes or skips; DB and servers cleaned up |
Caveat: these results describe the **shared working tree**, which holds other sessions' uncommitted SION, allotment and BOE edits. A clean-checkout run was not possible (worktrees are barred by the branch policy).
Not run this cycle: a11y sweeps, responsive/dark-mode specs, role-ui, data-bearing, sion-workspace, license-ledger/export specs; UDIN and reconciliation UI remain uncovered.

## Acceptance criteria (directive section 14)
| # | Criterion | Status | Evidence / gap |
|---|---|---|---|
| 1 | All business rules documented | **Partly met** | Inventory from code reading, plus decision records; accounting, UDIN registry, shipping bills have no code in the repo |
| 2 | Duplicate implementations eliminated | **Partly met** | Removed: threshold/expiry/tolerance literals, expired flag, available-quantity formula (3 copies -> 1), active-licence filter (3 reports + 2 callers -> 1), dead services/generators; the remaining clusters are listed in `DUPLICATE_RULES.md` (not re-counted this cycle) |
| 3 | Conflicts resolved or marked pending | **Met (as documented)** | All audited conflicts are resolved, decided-and-implemented, or listed below |
| 4 | All modules consume authoritative rules | **Not met** | Policy module and shared helpers exist; no registry/engine and no domain rule modules |
| 5 | No frontend financial calculations remain | **Not met** | Float CIF/INR conversion, allotment rounding, planning sums, DFIA default expiry still in React |
| 6 | Historical rule versions reproducible | **Not met** | Only via git history of constants; versioned registry not built (design in `MIGRATION_REPORT.md`) |
| 7 | Every important calculation explainable | **Not met** | No RuleEvaluation log or general explanation API; a SION rule explain endpoint exists from another session |
| 8 | All regression tests pass | **Met for what ran** | see Verification; one known parallel-only flake |
| 9 | Browser testing passes | **Partly met** | 41/41 on money/BOE/trade/pivot flows; broader specs not re-run |
| 10 | No critical lint/type errors | **Met** | tsc clean; ESLint 0 errors |
| 11 | Database integrity verified | **Met (read-only)** | migrations clean and applied locally; drift 0; earlier integrity checks unchanged |
| 12 | Independent QA approves | **Not met** | No independent QA agent review performed |

## Outstanding issues register
Status: **Closed** = implemented and tested; **Decided** = decision made, apply step with owner; **Open** = not done.
| ID | Issue | Status | Notes |
|---|---|---|---|
| O-01 | Stored item qty writer vs Decimal service | **Closed** (d40aae77) | stored values refresh on the nightly `update_all_license_balances` run after deploy (includes 155 stale, 30 hidden-BOE items; the latter's availability rises) |
| O-02 | E132 split CHEESE price / rebalance | **Closed** for price ($7.00 live rule authoritative; $5.50 lives only in the legacy oracle). **Open (minor)**: REBALANCE vs fixed 40/60 for E132 was not asked | |
| O-03 | CIF-short differs by engine | **Closed** (cc92090b) | 50% floor; STANDARD path verified live (min rate share 0.50, 0 zero-rate lines); E132 strategy path only approximated; existing plans change only on replan |
| O-04 | Rule numbers 80/81 | **Closed** (c6b2dbe5) | ids are production keys; invariants now checked by meaning. Follow-up O-20 |
| O-05 | `_force_save` bypasses trade CIF ceiling; SALE qty gate only on create | **Open** | still in `trade/serializers.py` |
| O-06 | Null threshold 100 vs 200; expiry windows | **Closed** (c1927986, f366c51f) | both thresholds kept and labelled; strict expiry with explicit opt-in window; FE 7/15-day badge bands and the 30-day "expiring soon" window unchanged |
| O-07 | `is_boe` drift | **Closed** (624b8d21) | applied on the local DB; production migration pending; reverse of `0016` is a no-op |
| O-08 | Rounding inconsistencies | **Closed** for export + exchange-rate command (HALF_UP). **Open**: five rounding methods in React; allotment unit-value ROUND_UP kept as a documented exception | |
| O-09 | Legacy materialized views | **Closed** (216a2e8a) | dropped locally; production migration pending |
| O-10 | Item Report vs Item Pivot D1-D3 attribution; unit-price definitions | **Open** | not re-examined this cycle |
| O-11 | DFIA default expiry (+1 year) only in React | **Open** | validity rule needs an owner answer |
| O-12 | Float arithmetic on money in React; "$"/"₹" chosen per component | **Open** | follow-on increment |
| O-13 | 146,966 credit rows with NULL BOE have no duplicate guard | **Open** | needs a defined ledger key |
| O-14 | `RULE_AUTO_LINK` | **Unverified** | another session's uncommitted change now references `item_matcher.RULE_AUTO_LINK`; not committed, not reviewed here |
| O-15 | Second invoice-number generator | **Closed** (216a2e8a) | deleted |
| O-16 | Timezone of "today" (IST vs UTC) | **Open** | policy needed |
| O-17 | Legacy allotment services | **Closed** (216a2e8a) | deleted |
| O-18 | Test harness defaults (repo-root venv, port 8000, Playwright port 41731) | **Open** | needed `PYTHON_BIN` and port overrides again today |
| O-19 | Hidden-BOE clear paths on trade update/delete untested | **Open** | |
| O-20 | E132 rules 58/69 overlap (28 real lines) | **Decided, awaiting owner apply** | exact edit in `E132_RULE_EDIT_CHECKLIST.md`; planner effect tiny (plan lines 237 -> 238); run the invariant check on production first |
| O-21 | `ledger_package_jobs` tests collide on a shared username under parallel workers | **Open** | passes serially |

## What changes numbers on deploy or replan
- **Reports:** `MI` fix adds 30 MITC licences to Active/Expiring reports, Item Pivot and `reconcile_item_pivot`; strict expiry removes the hidden grace (no rows move today because the nightly task already clears `is_active`); BOE Excel export and `update_exchange_rate` round HALF_UP (0.125 -> 0.13).
- **Planning:** CIF-short keeps quantity at a lower rate down to 50% of price; planned quantity rises ~2-8% on E1/E5/E126/E132 previews; saved plans change only when re-planned.
- **Stored fields:** item available/debited quantity become 3dp and exclude hidden BOE debits (nightly job); `is_boe` is aligned by `allotment.0016` (dashboard pending list 4,981 -> 184 rows; planning-usage reconciliation +15 item rows / 12 allotments).
- **Deploy order:** apply `allotment.0016` and `core.0020` on production; run `check_e132_rule_invariants` there; then the E132 rule edit and a replan. Keep a DB snapshot: `0016`'s reverse does not restore the previous flag values (`evidence/is_boe_mismatches.py` records them).

## Risks
- Shared working tree: other sessions' uncommitted changes are present in every test run here; a clean-checkout run is still owed.
- Commit cc2b61fe includes a bare file rename whose importers arrive in fbc23afd; the tip is consistent, that single commit is not.
- The local DB is periodically re-synced; every figure above is a snapshot.

## Recommended next steps
1. Apply the E132 rule edit in the UI and re-run `check_e132_rule_invariants` (O-20); then decide O-05, O-11, O-16.
2. Build the rule registry + `RuleEvaluation` log only for rules needing effective dates or runtime edits; add explanations (criteria 6-7).
3. Remove remaining frontend money arithmetic (O-11/O-12) behind backend fields.
4. Fix the harness defaults (O-18) and the username flake (O-21); run the broader Playwright sweep and an independent QA agent pass on a clean checkout.
