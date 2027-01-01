# 06 Database audit (read-only, 2027-01-01)

Scope: models, migrations, signals, Celery beat. No DB access, no source edits. Builds on
`docs/05-database.md` and `docs/master-transformation/database-audit.md` (D1-D8: MV fan-out,
dead MVs, missing CHECKs, activity-log bloat/indexes). Those are cited, not repeated; IDs below are new (E-n).

## Ranked findings

| # | Sev | Where | Finding | Fix |
|---|-----|-------|---------|-----|
| E1 | High | `backend/lmanagement/celery.py:47` and `:79` | Beat schedules `license.tasks.sync_all_licenses` (daily 18:30 UTC) and `cleanup_old_task_records` (hourly). Neither name is defined anywhere in `backend/` (grep over all .py; `apps/license/tasks.py` has no such task, `apps/tasks` has none). Workers log "unregistered task" and drop them every run. The documented nightly licence sync and task-record cleanup never happen. | Define the tasks, or delete the entries. Confirm with `celery inspect registered` on prod before choosing. |
| E2 | High | `apps/license/tasks.py:596-660` (`update_all_license_balances`) | Mutates `LicenseBalance`, `LicenseFlags` and every import item via `.update()`, no per-licence `select_for_update` and no single-flight lock. Beat (04:30 and 14:30 UTC) plus two user-triggered entry points (`reconciliation/views.py:300`, `license/views/item_pivot_report.py:2443`) can run concurrently. Two runs on the same licence race; last writer wins on values computed from different snapshots. `expires` bounds queue time, not overlap. | `pg_advisory_xact_lock(license_id)` or `select_for_update` on the licence row inside the existing atomic block; a Redis/DB lock for the whole task. |
| E3 | High | `apps/core/scripts/calculate_balance.py:38-69,186` | Balance maths mixes Decimal and float. Debit sums go through `float()`/`to_float` and the change test is `float(old) != float(new)`. The model fields are Decimal, so this is not storage precision loss, but float compare can hide sub-paisa differences and produce false "unchanged" or "changed" results. Conversions are used on CIF money and 3dp quantity. The Decimal quantize in `tasks.py:~625` is correct. | Keep Decimal end to end; compare `Decimal` values after quantize. `to_float` only at the JSON boundary. |
| E4 | High | `apps/license/signals.py:207-282` (`_update_all_import_items_available_value`, `update_license_flags`) | Signals mutate balances through `.filter().update()` on `post_save` of `LicenseExportItemModel` (`:389`, `:404`). These bypass `save()`, so no `modified_on`, no `auto_now`, and no audit/sync event (`apps/core/sync` hooks on signals). Peer replication can miss them. No `transaction.on_commit`, so a rolled-back parent still leaves no trace, but a long parent transaction holds row locks. | Emit sync events explicitly for bulk updates, or move recompute to the async replan path that already exists. |
| E5 | Med | Migrations that merge or move data: `apps/license/migrations/0039`, `0040`, `0041`; `apps/core/migrations/0014`, `0015`, `0016`; `apps/allotment/migrations/0015` (`consolidate_master_rows`) | Data migrations use `RunPython.noop` reverse. Schema rolls back, data does not: item-name merges and plan-dimension consolidation are one-way. `0039/0040` hard-code approved alias lists. Approved merges are pending per the owner's rule "never use auto-delete merge commands"; check these do not delete. | Label as irreversible in the release notes. Snapshot `core_itemnamemodel` and `license_licenseitemplan` before deploy. |
| E6 | Med | `apps/license/migrations/0005_licensebalance_licenseflags_licensenotes_and_more.py` (24 ops), `0006/0007` (drop columns), `accounts/0006_repoint_legacy_user_fks.py`, `license/0008_repoint_user_fk_to_accounts_user.py` | Destructive history: column drops and FK repointing in the same line as a big create. Cannot be tested for down-migration (drops lose data). Two parallel migrations with the same number exist: `allotment/0009_*` (x2) and `bill_of_entry/0009_*` (x2), plus `bill_of_entry/0012` and `0013` both "repair" the same unique constraint. Works only because dependencies chain them; no merge nodes, no squash. | Run `showmigrations` plus `makemigrations --check` in CI. Do not squash before the prod DB is at the head. Add a comment on the duplicate-number pairs. |
| E7 | Med | `apps/license/models/core.py:927` (`LicenseImportItemsModel`) | Only `unique_together(license, serial_number)` at `:967`; no CHECKs (see D3). `available_value`/`available_quantity` are stored derived values that the code itself clamps (`calculate_balance.py:189-195` "CRITICAL: never exceeds balance_cif_fc"). The clamp is app-side only; any bulk `.update()` path can violate it. | `CHECK (available_value <= balance_cif_fc)` as NOT VALID then VALIDATE, after a data check. |
| E8 | Med | Celery idempotency (`apps/license/tasks.py:132-315`) | Replan path is well built: `select_for_update`, `acks_late`, `reject_on_worker_lost`, publish via `transaction.on_commit` (`replan_requests.py:80,107`), plus a 5-min recovery task as outbox. Idempotent. Gaps: `cleanup_expired_ledger_packages` (`:549`) has no `acks_late`/lock and deletes files; `update_all_license_balances` (E2) and `process_single_license_task` (`:111`) are not single-flight. | Add a lock to the two; cleanup is safe to re-run but can double-delete files (swallow ENOENT). |
| E9 | Med | `LicenseReplanRequest` (`license/models/core.py:1221`) | Per D7, 32.9k rows, 14% dead tuples; every balance change enqueues a row via signals. Has no retention in beat. Rows grow without bound. | Add a purge of terminal rows older than N days; partial index on non-terminal status for the recovery query. |
| E10 | Low | `core/materialized_views.py`, `core/migrations/0003_create_materialized_views.py` | Migration 0003 calls a helper that issues `CREATE MATERIALIZED VIEW` from code at migration time. The SQL can change later and the migration will not reproduce the historic state. Reverse is unclear. See D1/D2 (drop them). | Freeze SQL inside the migration or drop the views. |
| E11 | Low | Beat conditionals (`celery.py:120,135`) | `MDS_ENABLED` / `SYNC_ENABLED` entries only exist when the setting is true. Fine, but a beat process started with env drift silently schedules nothing. Every schedule runs every 5 min with `expires` 240-300 s, so no pile-up. No duplicate names found. | Log the effective schedule at beat start. |
| E12 | Info | Money types | No `FloatField` in any model (only in the schema-check management commands). Money/qty fields are `DecimalField`. Good. The float risk is in E3 only. | None. |
| E13 | Info | Constraints | `RowDetails` unique `(bill_of_entry, sr_number, transaction_type)` at `bill_of_entry/models.py:432`; BoE unique `(number, date)` at `:235`; FK on_delete CASCADE on RowDetails to BoE (`:386,:394`): deleting a BoE silently removes its debit rows and changes licence balances with no replan snapshot unless the `pre_delete` signal (`signals.py:145`) runs (it does, but not for raw SQL or `QuerySet._raw_delete`). | Keep deletes on the ORM path. |

## Migration health
- Counts: license 60, core 19, allotment 16, bill_of_entry 14, trade 11, accounts 6, reconciliation 5, tasks 1. `accounting`, `automation`, `dfia_parser`, `incentives` have none.
- No explicit merge migrations, no squashes. Duplicate-number pairs listed in E6.
- Reversible `RunPython` with a real reverse: `core/0006,0007-0011`, `trade/0003`. Everything else in E5 is `noop`.
- Not run: `makemigrations --check`, `showmigrations` (no commands executed by instruction).

## Signals and balances
- `license/signals.py` enqueues an async replan on import item, allotment item and BoE row save and delete (`:159-200`); it does not plan inline. That part is sound.
- Balance writes happen in `update_all_license_balances`, `_update_all_import_items_available_value` and `update_license_flags` using `.update()` (E2, E4).
- `core/signals_materialized_views.py:25,40` auto-refresh is disabled (see D2).

## ER overview (core tables)
```mermaid
erDiagram
    LicenseDetailsModel ||--o{ LicenseImportItemsModel : has
    LicenseDetailsModel ||--o{ LicenseExportItemModel : has
    LicenseDetailsModel ||--|| LicenseBalance : balance
    LicenseDetailsModel ||--|| LicenseFlags : flags
    LicenseDetailsModel ||--o{ LicenseReplanRequest : replans
    LicenseDetailsModel ||--o{ LicenseItemPlan : plans
    LicenseImportItemsModel }o--o{ ItemNameModel : items_m2m
    ItemNameModel }o--o{ HeadSionNormsModel : norms
    BillOfEntryModel ||--o{ RowDetails : rows
    RowDetails }o--|| LicenseImportItemsModel : sr_number
    AllotmentModel ||--o{ AllotmentItems : items
    AllotmentItems }o--|| LicenseImportItemsModel : item
    LicenseTrade }o--o{ BillOfEntryModel : boes
    LicenseTrade ||--o{ TradeLine : lines
    CoreActivityLog }o--|| User : user
```
Table names follow the class names in `apps/license/models/core.py`, `apps/bill_of_entry/models.py`, `apps/trade/models.py`; entity names are approximate where the class is in a sub-module.

## Fix order
1. E1 (beat tasks that do not exist), 2. E2 + E3 (balance task locking and Decimal), 3. D3 + E7 (CHECKs, NOT VALID then VALIDATE), 4. E9 + D4 (retention), 5. D1/D2 (drop MVs), 6. E5 deploy notes.

## Not verified
Live DB, prod `pg_stat_*`, EXPLAIN plans, `celery inspect registered`, `deploy-indexes.sh` parity with model Meta, trade and reconciliation model internals, the exact `TradeLine` and `CoreActivityLog` class names in the ER diagram.
