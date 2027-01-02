# 04 - Migration plan: current state to one engine, one plan dataset, versioned plans

Additive and reversible. Every step ships alone, has a flag or is inert until read, and has a down path. Facts come from `00-current-state-audit.md`. Paths are under `backend/apps/`. Latest migration today: `license/0063_pivot_columns_palm_kernel_oil`; new ones chain from it. Owner sign-off is needed for steps marked OD (OD-1, OD-3, OD-7 in `OWNER_DECISIONS.md`); none is pre-approved here.

## 1. Design decisions (and the one justification)
| Need | Decision | Why not a new model |
|---|---|---|
| Plan version header | Extend `SionPlanningRun` (`license/models/core.py:1842`): make `profile`/`profile_version` nullable (relax `clean()`), add `license` FK (null), `trigger` char, `rule_fingerprint` char, `source_revision` bigint, `is_current` bool, `superseded_by` self-FK. One run = one plan of one licence and one SION. `config_snapshot` holds the rule snapshot, `result_summary` holds totals. 0 rows locally, so no backfill conflict (prod count: unverified) | the model already is "immutable audit envelope for one planner execution"; only the E5 profile tie blocks reuse |
| Line to version | `LicenseItemPlan.run` FK (null, PROTECT) and `LicenseItemPlan.sion` FK (null, PROTECT). Backfill `sion` from `planning_rule.sion`, else from `resolve_plan_sion` (`services/plan_lifecycle.py:25`) when RESOLVED | removes the join through export norms that `get_current_allocation_plan` does |
| Superseded lines | keep the row, set `is_active=False`, add `superseded_at`. Readers already filter `is_active` | hard delete (`plan_enforcement.py:273`) is what breaks history |
| Downstream reference | add `plan_run` FK (null, SET_NULL) to `AllotmentItems` (`allotment/models/core.py:266`) and to `RowDetails` (`bill_of_entry/models.py:383`), next to `planning_target_item`. Stamped at debit time. `AllotmentItems.plan_line` stays as is | durable keys `planning_sion_key` + `planning_target_item` already exist; the run id adds "which plan version authorised this debit" |
| Rule history | no rule version table. The run's `config_snapshot` stores the matched rule rows (id, name, expression, strategy, priority, percentage rows) as they were at plan time | migration `0061` removed rule versioning on purpose; snapshots per run give history without reviving it |
| Audit detail | versioned schema `allocation_provenance.v2` (keys below) written by the one save gateway | provenance JSON already exists and is read by `serializers/incentive.py:165-314`; add keys, remove none |
| Only new model | none | |

Provenance v2 keys: `schema=2`, `rule_id`, `rule_name`, `rule_stable_key`, `priority`, `strategy`, `matched_criteria` (the leaf conditions that were true), `percentage`, `percentage_base_qty`, `formula` (text), `inputs` (balance cif, qty, unit price, caps, used baseline), `raw_result`, `rounded_result` (3dp qty, 2dp money, HALF_UP), `override` (`none|manual|pinned`, user, time), `computed_at`, `run_uid`. Existing keys (`strategy`, `percentage`, `theoretical_quantity`, `theoretical_cif`, `source_item_ids`, ...) are kept.

## 2. Constraints that stop duplicate canonical planned items
Identity today, enforced only in code (`plan_lifecycle.py:47`): licence + import item + item name + SION. Live data has 0 duplicates, so the indexes can be created.
| Constraint | Definition | Note |
|---|---|---|
| `uniq_active_plan_identity_named` | unique (`license`, `import_item`, `item_name`) WHERE `is_active` AND `item_name` NOT NULL | SION is implied by the licence while it has one SION; add `sion` to the tuple once OD-2 is decided |
| `uniq_active_plan_identity_unnamed` | unique (`license`, `import_item`) WHERE `is_active` AND `item_name` IS NULL | Postgres treats NULLs as distinct, hence two indexes |
| `uniq_current_run_per_license_sion` | unique (`license`, `sion`) WHERE `is_current` on `SionPlanningRun` | one current plan per licence and SION |
| check `plan_line_run_required_when_versioned` | added last (step 8), only after backfill | |
Risk: same item name at two prices inside one split would now violate the first index. Today `plan_enforcement.py:280-286` keys on price too, so first run the dry-run query in 3 (step 2) on a prod copy and decide whether price joins the index.

## 3. Stale-plan detection
`rule_fingerprint` = hash of the active `SionPlanningRule` set (+ rows) of the SION, plus `ItemNameModel.norms` for it. A plan is STALE when `run.rule_fingerprint != current fingerprint` or `run.source_revision < licence revision` (the revision counters already feed `LicenseReplanRequest.source_revision`). One helper `plan_staleness(license, sion)` in `services/sion/plan_views.py`, returned as `stale: bool, stale_reasons: []` on `licenses/{id}/plan-overview/`, `license-item-plans/views/` and the allotment availability response. Consumers warn, never block, until OD-7 picks (a) leave, (b) auto-enqueue or (c) UI flag only. Step 6 implements (c), which is the safe default and needs no policy.

## 4. Phased steps
| # | Step (shippable alone) | Migration / code | Files | Proof (tests) |
|---|---|---|---|---|
| 1 | Schema only: nullable `run`, `sion`, `superseded_at` on plan; nullable `plan_run` on allotment and BOE row; relax run `profile` | additive nulls, no data change. Down: drop columns | `license/models/core.py`, `allotment/models/core.py`, `bill_of_entry/models.py`, new migrations in each app | `makemigrations --check`; migrate forward and back on a DB copy; existing suites `test_canonical_planning.py`, `test_replan_requests.py`, `test_item_plan_bulk_upsert.py` unchanged and green |
| 2 | Duplicate audit command (read-only) and backfill `sion` | `manage.py audit_plan_identity` lists duplicates per 2; data migration fills `sion` (reversible: set NULL) | new `license/management/commands/audit_plan_identity.py`; migration | test: command finds a seeded duplicate; backfill test for rule-linked, RESOLVED and AMBIGUOUS lines (left NULL) |
| 3 | Single save gateway writes a run and v2 provenance, behind `SION_PLAN_VERSIONING` setting (default off) | flag off = today's behaviour byte for byte. Flag on: create run, stamp `run` and `sion`, write provenance v2, snapshot rules, mark the previous run `is_current=False` | `services/plan_enforcement.py` (`save_plan_lines_for_license`), `services/canonical_planning_service.py`, `services/sion_planning_execution.py` | new `test_plan_versioning.py`: one run per save, one `is_current`, snapshot equals the rules used, provenance v2 keys present, rounding 3dp/2dp HALF_UP; flag-off golden test equals current output |
| 4 | Supersede instead of delete (flag on) | `delete_existing` marks old lines inactive with `superseded_at`, links `superseded_by`. Rollback: flag off (old inactive rows are ignored by readers) | `plan_enforcement.py`; check every reader filters `is_active` (`item_pivot_service.py`, `plan_views.py`, `planned_report`, `allocation_availability.py`, `serializers/license.py`) | test: after replan, old rows exist inactive, allotment availability, pivot, planned report numbers equal the flag-off numbers; allotment with a debit survives replan |
| 5 | Stamp `plan_run` on new allotments and BOE debits | set from `get_current_allocation_plan`; read-only elsewhere | `allotment/views_actions.py`, `allotment/services` allocate path, `bill_of_entry` debit path (exact function: unverified) | test: new debit has the current run id; old debits keep NULL; reports ignore the column |
| 6 | Stale detection, read only | add `plan_staleness` and response fields (additive) | `services/sion/plan_views.py`, `views/license.py` overview/views, `serializers/license.py`, frontend `services/api/*` types | test: editing a rule, changing a mapping, or a newer licence revision flips `stale`; no writes (assert query log) |
| 7 | DB uniqueness | create the three partial indexes from 2 (`CREATE INDEX CONCURRENTLY` via `AddIndexConcurrently`, `atomic=False`). Down: drop | `license/models/core.py` Meta, migration | test: second active identical line raises `IntegrityError`; supersede then insert works; step 2 command reports 0 before deploy |
| 8 | Route all planners through the gateway | `save-scoped` and `bulk_upsert` call `save_plan_lines_for_license`; `e126_plan.py`/`e132_plan.py` only seed or test (as now); `strategy` NULL legacy dispatch reported by a command, retired separately | `views/sion_planning_rule.py:643`, `views/item_plan.py`, `services/scoped_sion_planning.py` | test: each entry point yields a run and identical lines to `plan_sion` for the same input; `compare_sion_planner` command shows 0 diffs |
| 9 | Pivot reads persisted lines only | remove in-memory virtual plan lines (`item_pivot_service.py:336-427`) after the planner persists the same lines. File holds uncommitted owner edits: OD-8, coordinate first | `item_pivot_service.py` | golden test: pivot output before and after equals on the dry-run data set |
| 10 | Approval or manual pin (OD-1, OD-3) | only if approved: `approval_status` or `override` flag on the line, replan preserves pinned lines | `LicenseItemPlan`, `plan_enforcement.py`, `PlanningEditor` | decided with the owner; out of scope until then |
| 11 | Optional: one rule API facade | see 5 | `views/sion_rules.py` | contract tests |

Steps 1 to 4 deliver versioning and history with no change to allocation numbers. Step 7 is the first that can reject a write.

## 5. Dry-run and comparison (old versus new)
1. Copy the DB (use the db-tools sync; never write to the shared dev DB).
2. Flag off: run `plan_norms`/auto-plan for every licence of one norm, dump lines to `old.json`: (licence, import item, item name, qty, unit price, cif, rule id, priority, active).
3. Flag on: same command, dump `new.json`.
4. Compare with `compare_sion_planner` / `compare_all_sion_planners` (they exist) or a diff script; pass = identical lines, plus new run rows == number of (licence, SION) planned.
5. Compare consumer numbers: `plan_views`, planned report, item pivot, allotment availability per licence (tests `test_license_plan_views_api.py`, `test_e2e_allotment_to_item_report.py` already assert these).
6. Repeat per norm: E132 first (329 lines), then E126 (35), A3627 (99), E5 (684), E1 (1,470). Failed replans locally (6,711) must be triaged first, else diffs are noise (cause: unverified).
Gate to go on: 0 diffs, 0 duplicates, 0 lines with debits exceeding the new cap that were not in the old output.

## 6. Safety when allotments or BOE debits exist
- Replan never deletes a line while any `AllotmentItems` with the same (licence, import item, `planning_target_item`) is live: it supersedes and creates the new line; availability still uses the ledger (`plan_views.py`).
- Before commit, compute per line `used = ledger debits`; if `new cap < used`, save the plan, flag `over_consumed` in `result_summary` and provenance, show it in the overview, do not alter debits. This matches "plan is a cap, debits are facts".
- Keep the licence row lock (`plan_enforcement.py:255`) around run creation and supersede, so two workers cannot create two current runs (the unique index is the backstop).
- Manual lines (49 locally, empty provenance): mark `override=manual` in backfill. Replan treatment waits for OD-3; until then behaviour is unchanged.

## 7. Rollback
| Level | Action |
|---|---|
| Flag | set `SION_PLAN_VERSIONING` off: writes go back to delete-all; old inactive rows are invisible to readers |
| Index | drop the three indexes (down migration) |
| Schema | reverse migrations 1 to back: columns are nullable and unused by old code; `SET_NULL` on downstream FKs means dropping `SionPlanningRun` rows is safe |
| Data | `sion` backfill is recomputable; no existing column is rewritten. Take a `pg_dump` of `license_licenseitemplan`, `license_sionplanningrun` before steps 3 and 7 |

## 8. Risk list
| Risk | Level | Mitigation |
|---|---|---|
| Inactive superseded rows leak into a reader that lacks an `is_active` filter (reports, Excel export, pivot) | high | step 4 test per reader; grep `LicenseItemPlan.objects` callers via `.claude/index/dependents.tsv` before shipping |
| Unique index fails on prod duplicates | high | step 2 audit on a prod copy before step 7 |
| Growth: a full replan duplicates all lines as history (2,666 locally per cycle) | medium | retention job for superseded runs with no referencing debit; index `(license, is_active)` exists |
| `SionPlanningRun` reuse conflicts with the E5 profile code (`sion_planning_profile.py`, `e5_planner_seed.py`) | medium | nullable columns only; keep `clean()` for profile runs; test E5 |
| `item_pivot_service.py` has uncommitted owner edits | medium | step 9 waits (OD-8) |
| Multi-SION licence (OD-2) breaks the `(license, sion)` run key | low today (0) | decide before enabling flag in prod; flag refuses a multi-SION licence |
| `SPLIT_BY_PERCENT` spelling (OD-9) in snapshots | low | store the stored value, normalise on read |
| 6,711 failed replans hide a defect the flag would inherit | medium | triage first (unverified) |

## 9. API unification
Existing routes (from `urls.py`, `views/sion_planning_rule.py`, `views/pivot_category_rule.py`, `views/item_plan.py`):
| Existing endpoint | Problem | Canonical | Compat plan |
|---|---|---|---|
| `POST /licenses/{id}/auto-plan/` | sync planner, per-SION loop wipes other SIONs | `POST /sion-planning-rules/plan-license/` (queued, durable) | keep; make it call the same `request_license_replan` + gateway; return run id |
| `POST /sion-planning-rules/plan-license/`, `plan-sion/` | canonical async path | same | add `run_id` to responses (additive) |
| `POST /license-item-plans/bulk-upsert/` | full replace, drops provenance | same endpoint, writes a run with `override=manual` | keep payload; reject while OD-3 undecided only if stale (409 with `stale_reasons`) |
| `POST /sion-planning-rules/save-scoped/`, `preview-scoped/` | second engine, direct delete and create | `plan-license` (+ `preview-sion` for dry run) | keep route; delegate to gateway (step 8); mark deprecated in the response header |
| `POST /sion-planning-rules/preview-sion/`, `{id}/test/` | two previews, one SION-wide, one per rule | `preview-sion` for waterfall; `{id}/test/` stays rule-local | none |
| `GET/PATCH /sion-planning-rules/{id}/allocation-strategy/` | deprecated | rule PATCH | keep read; log use; remove after usage is 0 |
| `/sion-planning-rules/` CRUD vs `/pivot-category-rules/` CRUD | two stores; pivot edit not audited to replan | both stay (different questions); `GET /sion-rules/` and `POST /sion-rules/explain/` are the unified read | add `stale` flag; OD-7 decides auto-replan on rule save |
| `POST /pivot-category-rules/reorder/` | already replans moved licences | same | none |
| `GET /license-item-plans/?license=` | returns active lines only | same + `run_id`, `sion`, `superseded` filter | additive fields |
| `GET /licenses/{id}/plan-overview/`, `/license-item-plans/views/` | two plan readers | `plan-overview` | both call `plan_views`; add `stale`, `run` |
| new `GET /licenses/{id}/plan-runs/` and `/plan-runs/{run_uid}/` | none | list versions, rule snapshot, diff vs previous | new, read-only |
| new `POST /sion-rules/explain/` extension: `license_id`+`import_item_id` | explain cannot answer "why was this line planned" | returns the stored provenance v2 of the active line | additive |
| `GET /planned-report/` and `/reports/planned-report/` | duplicate routes | `/reports/planned-report/` | keep both; same view |
