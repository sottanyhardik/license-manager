# Final Readiness Report: Clean Rules programme (Increment 9)

Date 2027-01-01. Branch feature/fix-to-production. Nothing pushed; nothing deployed.

## Verdict
**NOT complete and NOT approved for production under the directive's own acceptance criteria.** The audit is complete and a set of
verified, behaviour-safe fixes has landed, but the central deliverable (one authoritative rule engine for every domain) was deliberately
NOT built: most remaining conflicts change reported or stored numbers and need owner decisions (listed below). Everything that was
changed is tested; everything not changed is documented.

## What landed (commits on this branch)
| Increment | Commit | Change |
|---|---|---|
| 0 Audit | 21687188 | 7 audit docs + 5 raw parts in `docs/clean-rules/` (~190 rules, ~40 duplicate clusters, ~55 conflicts) |
| 1 Constants/rounding | 21687188 | `core/business_rules/policy.py`: null thresholds (100 / report 200 kept), money rounding policy; literals replaced; no behaviour change |
| 2 Balance/status | 21687188 | `is_license_expired`, `EXPIRING_SOON_DAYS`; balance already flows through one canonical calculator |
| 3 Allotment/BOE | 21687188, 8b9f53a9 | BOE create keyed on DB unique key, idempotent rows; hidden-BOE bypass closed (C-06); invoice numbering lock (C-07); CIF ceiling re-checked under licence lock |
| 4 SION/planning | 3f244625 | single definition of the pivot-status tolerance (C6) |
| 5 Reporting/dashboard | 2040d673 | critical-expiry card counts all licences (C5); `MI` constant fixed so 30 MITC licences are no longer dropped from reports (C9) |
| 6 Frontend | 7d115435 | trade line amounts use the backend half-up rule; zero-safe balance fallback; dead `constants.js` removed |
| 7 DB review | cc2b61fe | migration/integrity report, no schema change |
| 8 QA | c442403b | full verification run |

## Acceptance criteria (directive section 14)
| # | Criterion | Status | Evidence / gap |
|---|---|---|---|
| 1 | All business rules documented | **Partly met** | Inventory exists from code-reading; not re-verified rule by rule; accounting, UDIN registry, shipping bills have no code in repo |
| 2 | Duplicate implementations eliminated | **Not met** | A handful removed (thresholds, expired flag, tolerance, trade amount path); ~40 clusters remain (see DUPLICATE_RULES.md) |
| 3 | Conflicts resolved or marked pending | **Met (as documented)** | Resolved: C-06, C-07, C5, C9, 3.1, 3.7, BOE create key. All others listed as pending approval |
| 4 | All modules consume authoritative rules | **Not met** | Only the policy constants and a few helpers are centralized; no registry/engine, no domain modules |
| 5 | No frontend financial calculations remain | **Not met** | Float CIF/INR conversion, allotment rounding, planning sums, DFIA +1y expiry still in React |
| 6 | Historical rule versions reproducible | **Not met** | No versioned registry; reproducible only via git history of constants (design proposed in MIGRATION_REPORT.md) |
| 7 | Every important calculation explainable | **Not met** | No RuleEvaluation log or explanation API |
| 8 | All regression tests pass | **Met for what ran** | Backend 3681 passed/4 xfailed (+123 re-run of one area after a peer mid-edit); Vitest 853 |
| 9 | Browser testing passes | **Partly met** | 30/30 real-backend specs (BOE, trade, money) on a disposable DB; other specs not run this cycle |
| 10 | No critical lint/type errors | **Met** | tsc clean; ESLint 0 errors / 8 warnings |
| 11 | Database integrity verified | **Met (read-only)** | Migrations clean; checks on local DB; is_boe drift 4,809 + 12 found, not repaired |
| 12 | Independent QA approves | **Not met** | No independent QA agent review was performed |

## Outstanding issues register
Severity: H = changes money/stock or compliance exposure; M = report/consistency; L = hygiene.
| ID | Sev | Issue | Needs | Ref |
|---|---|---|---|---|
| O-01 | H | Stored item qty/value writer uses float, floors qty to integers, counts hidden BOEs; disagrees with the Decimal service | Owner approval + before/after data diff | C-6 (LIC) |
| O-02 | H | E132 split: CHEESE price 5.50 (code) vs 7.00 (live rule 58); REBALANCE vs fixed 40/60. (C4 standalone-rule overlap is **resolved**: rules 39/58/69 are mutually exclusive by their conditions, checked read-only on the DB per docs/sion-unification/08, commit 9236dc6f) | Owner decisions on price and rebalance | SPP C1-C3 |
| O-03 | H | CIF-short policy differs by engine (reduce qty vs reduce rate vs floor) | Confirm which engine decision #1 governs | SPP C12 |
| O-04 | H | Rule numbers 80/81 referenced in the directive do not exist in code or DB (max id 79) | Owner to confirm intended ids | SPP |
| O-05 | H | Trade SALE qty gate only on create; `_force_save` flag bypasses the CIF ceiling | Approval to remove flag / gate edits | BAR C-13 |
| O-06 | M | Null threshold 100 vs 200; expiry windows 0/15/30/60; "active" has 5 definitions | Owner policy | C1-C4 |
| O-07 | M | Allotment `is_boe` drift: 4,809 linked-but-false, 12 true-without-link | Choose authority; run `update_is_boe` or derive | C6 (RDH) |
| O-08 | M | Rounding: HALF_UP vs HALF_EVEN (exports, exchange-rate cmd) vs ROUND_UP (allotment); FE uses 5 methods | Owner policy per quantity type | C8 (RDH), BAR |
| O-09 | M | Legacy materialized views mix INR into USD and fan out; unscheduled, unused | Approval to drop (reversible migration) | C2/C2b |
| O-10 | M | Item Report does not follow Item Pivot D1-D3 attribution; Item Summary unit price has 3 definitions | Align per approved D1-D4 | SPP C7/C8 |
| O-11 | M | DFIA default expiry +1 year exists only in React | Decide validity; move to backend | FE 3.4 |
| O-12 | M | FE float arithmetic on money (BOE CIF conversion, allotment, planning); "$"/"₹" chosen per component | Follow-on increment | FE gaps |
| O-13 | M | Credit rows with NULL BOE (146,966) have no DB duplicate guard | Define ledger key, partial unique index | MIGRATION_REPORT |
| O-14 | M | `RULE_AUTO_LINK` documented as off but absent in code; auto-link still runs | Confirm intent | SPP C14 |
| O-15 | M | Second invoice-number generator has string-sort bug past 9999 (unused by API) | Delete or fix | C-07 |
| O-16 | M | Timezone: `date.today()` vs `timezone.now().date()` vs SQL `CURRENT_DATE`; business day is IST | Policy | C12 |
| O-17 | L | Unused legacy `allotment/services/{allocation,validation}_service.py` (double-count bug) | Approval to delete | C-05 |
| O-18 | L | Test harness defaults unsafe/colliding (repo-root venv, port 8000, Playwright port 41731) | Fix script/config | QA report |
| O-19 | L | Hidden-BOE clear paths on trade update/delete not verified against hidden BOEs | Add tests | C-06 |

## Risks to know before any release
- `MI` constant fix (2040d673) **adds 30 MITC licences** to the Active/Expiring reports, Item Pivot and `reconcile_item_pivot`. One-line revert in `core/constants.py`.
- Commit cc2b61fe includes a bare file rename whose importers arrive in the next commit (fbc23afd); the branch tip is consistent, that single commit is not.
- Results describe a shared working tree that still holds other sessions' uncommitted SION/pivot/BOE-ceiling work; a clean-checkout run has not been done.
- Local DB is periodically re-synced; integrity figures must be re-checked before acting on them.

## Recommended order for the next increments
1. Owner decisions on O-02/O-03/O-04/O-06/O-08 (unblocks the single planning engine and the registry).
2. O-01 with a data diff report, then O-07.
3. Registry + RuleEvaluation log only for rules that need effective dates or runtime edits.
4. Remaining frontend calculation removal (O-11/O-12), then full Playwright sweep and an independent QA agent pass.
