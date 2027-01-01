# Migration & Database Integrity Report (Increment 7)

Date 2027-01-01, branch feature/fix-to-production. READ-ONLY: no schema change, no data write, no migration added.
Data checks ran against the local `lmanagement` DB (which is periodically re-synced; re-verify before acting).

## Schema / migration health
| Check | Result |
|---|---|
| `makemigrations --check --dry-run` | No changes detected (models match migrations) |
| `migrate --plan` | Nothing pending |
| `manage.py check` | 0 issues |
| Conflicting leaf nodes | None. Duplicate number prefix `0009` in `allotment` and `bill_of_entry` are parallel branches that share parents; Django resolves them (no merge needed) |
| Irreversible migrations | None found. Only `license/0052` uses `RunSQL`, and it passes a reverse statement |
| Migrations added by Increments 1-6 | None (no model changes) |

## Data integrity (local DB)
| Check | Result | Note |
|---|---|---|
| Duplicate BOE (number, date) | 0 | unique key holds |
| Duplicate invoice numbers (per direction / per buyer for SALE) | 0 | |
| Negative RowDetails cif_fc / qty | 0 | DEF regression holds |
| Negative cached licence balances | 0 | |
| Licences missing flags / balance row | 0 / 0 | |
| `is_null` flag vs cached balance < 100 | 0 mismatches | |
| `is_expired` flag vs expiry date | 0 mismatches | flags are fresh today; C11/C12 are about timing, not present drift |
| RowDetails duplicates on (BOE, sr, type) | 0 among BOE-linked rows | 146,966 credit (`C`) rows have NULL `bill_of_entry`; PostgreSQL treats NULLs as distinct, so the UNIQUE cannot protect them. Not a defect today, but a replayed ledger upload could duplicate credit rows. |
| Hidden (`OTH`) BOEs | 1,319, of which 1,261 have no HIDE log | Expected: the design treats `OTH` without a HIDE log as NOT hidden (literal OTH from import). Only 58 are genuinely hidden. |
| Allotment `is_boe` vs BOE link | **4,809** linked to a BOE but `is_boe=False`; **12** `is_boe=True` with no link | Drift (audit C6). The `update_is_boe` command exists for this. Not repaired: needs owner to apply. |

## Findings needing a decision
1. **`is_boe` drift (4,809 + 12).** Decide the authority: the M2M link (recommended) with `is_boe` derived, or keep the flag and run `update_is_boe`. Reports that use the flag and reports that use the link disagree today.
2. **NULL-BOE credit rows** have no DB-level duplicate protection. Option: partial unique index on (sr_number, transaction_type, ledger key) where `bill_of_entry IS NULL`; needs the ledger key defined first.
3. **Legacy materialized views** (`license_balance_mv`, `dashboard_stats_mv`, `item_balance_mv`) still mix INR into USD and fan out (audit C2/C2b); unscheduled and unused. Recommend a reversible migration dropping them once you confirm nothing external reads them.

## Rule versioning (directive section 8)
Not implemented, deliberately. Today every rule value is a code constant under git history (`core/business_rules/policy.py`, `planning_tolerances.py`), which already makes historical behaviour reproducible by commit. A DB registry is justified only for values an admin must edit at runtime or that must apply by effective date (candidates: null threshold, expiry windows, planning tolerances, SION percentages which already live in DB). Proposed minimal design if approved: `RuleVersion(rule_id, version, params JSON, effective_from, effective_until, status, created_by, approved_by, reason)` plus an append-only `RuleEvaluation(rule_id, version, inputs, outputs, result, actor, related_model/id, override_reason, created_on)` written only for allocate / BOE post / plan apply. Both additive, reversible, no backfill of history.
