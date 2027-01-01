
## Pivot rules (Agent B audit)

Scope: the Item Pivot "category rules" UI, API, engine, defaults, and how the pivot consumes planning. Evidence is from reading code (index-guided) and `grep`; no tests were run for this audit.

### Pieces and files
| Layer | File | Role |
|---|---|---|
| Model | `backend/apps/license/models/pivot_rules.py` | `PivotCategoryRule` (norm_scope, stage, priority, category, outcome CONFIRMED/AMBIGUOUS, resolution FIRST/UNIQUE, JSON `condition`, `multi_signals`, `sort_order`, `is_active`); `PivotNormColumns` (display order only). post_save/post_delete clear the engine cache. |
| Engine | `services/pivot_rule_engine.py` | `evaluate()` walks JSON tree (AND/OR/NOT + leaves); `classify_scope(scope, hsn, desc, norm)`; stage -> priority ordering; FIRST vs UNIQUE stage; `validate_condition` (MAX_NODES 128, MAX_DEPTH 12); process cache with DB fingerprint, falls back to code defaults when table empty or DB down; `pivot_category_sort_key` for column order. |
| Defaults | `services/pivot_rule_defaults.py` | Builds `RuleRow`s for scopes A3627, C969, and generic (E5-style) from legacy tables (`E5_PRODUCT_CONDITIONS` in `product_classification.py`). Seeded into DB by migrations 0058 / 0060. |
| Facade | `services/product_classification.py` `classify_product(hsn, desc, norm, rules)` | Order: C969 -> `classify_c969_category`; norm-scoped rules; else generic scope; then `guard_product_for_norm`. `a3627_classifier.py`, `c969_product_classifier.py` are thin wrappers over `classify_scope`. |
| Preview | `pivot_rule_preview.py`, `pivot_column_preview.py` | What-if impact (which DFIAs change column) without writing. |
| API | `views/pivot_category_rule.py`; routes in `license/urls.py` lines 34-35 | `pivot-category-rules/` CRUD + `preview/`, `reorder/`, `meta/`, `test/`; `pivot-column-orders/` CRUD + `preview/`. Permission `LicensePermission`; writes stamp created_by/modified_by. |
| Consumer | `services/item_pivot_service.py` (lines ~330, ~485: `classify_product(...)`) | Labels each planned/unplanned import line with a `product_category` column. Reads planning output (`planning_rule`, `planning_rule_priority`, strategy, cif_restriction_percentage from `SionPlanningRule`), so pivot is a projection over planning, not a planner. |
| Report view | `views/item_pivot_report.py` (`ItemPivotReportView`, cache key includes `rules_fingerprint()`), Excel export at ~line 2021 | Export mirrors `ItemPivotReport.tsx` layout. |
| UI | `frontend/src/pages/reports/ItemPivotReport.tsx` (1956 lines); `pages/reports/pivotRules/*` (PivotRulesPage, RuleSheet, ConditionEditor, ImpactPreview, ColumnOrderPanel, ...); `services/api/pivotRuleApi.ts`; route `/reports/item-pivot/rules` (AdminLayout) in `AppRoutes.tsx` | Editor for rules and column order. |
| Tests | `test_pivot_category_rules.py`, `test_pivot_category_rule_api.py`, `test_pivot_rule_preview.py`, `test_a3627_classifier.py`, `test_c969_pivot_categories.py`, `test_e132_display_sequence.py`, `test_e126_classification_sequence.py`, `test_e1_classification_sequence.py`, `test_product_classification_hsn_boundaries.py`, `test_pivot_def012_017.py` | |

### Matching semantics (pivot)
- Leaf ops: `always, hsn_prefix, hsn_equals, text_any, text_word, phrase_any, phrase_word, phrase_regex, name_regex, name_regex_start, name_equals, norm_equals`. Fields are fixed to HSN + description + norm; three description normalisations (`text`, `fold`, `name`) preserve legacy per-norm classifier behaviour.
- Purely numeric keyword in `text_any` = HSN-prefix-at-number-start (regex `(?<!\d)kw`).
- Empty AND/OR group = match nothing. AMBIGUOUS outcome returns category None (leave for review).
- Priority/fallback: stage asc, priority asc; norm scope first, then generic scope (`""`) with the line's norm; code defaults while table empty.

### Seed-data verification (E132 / Rule 80 / 69 / 81 / 40-60)
- Pivot defaults contain scopes A3627, C969 and generic E5-style only. No E132-specific `PivotCategoryRule` rows exist in code defaults; E132 only appears as a display sequence (`NORM_DISPLAY_SEQUENCES`, `test_e132_display_sequence.py`).
- "Rule 80 / 69 / 81": grep of `backend/apps` for these as rule numbers found nothing in seeds, models or tests. They are NOT real in repo data; do not assume them. Use a fixture to mirror them.
- The 40/60 split IS real but lives in `services/e132_plan.py` (`_split_veg_oil_record`, "Rule 7 - the 40/60 PKO/Cheese split", tests `tests/test_e132_plan.py` ~lines 310-425). It is a hard-coded third classifier, based on current `available_quantity`. Grep found no non-test importer of `e132_plan` (it self-documents as standalone and not replacing `e132_debit`).
- Generic percent split in planning: `SionPlanningRule.strategy = SPLIT_BY_PERCENTAGE` (tests `test_sion_planning_rules.py`, `test_split_by_percentage_*`). Note the spelling: the string is `SPLIT_BY_PERCENTAGE`, not `SPLIT_BY_PERCENT`.


---

## SION Planning Workbench (Agent A audit)

Scope: every frontend page, API, model, serializer, service, calculation, validation, export and test for SION planning. Method: index-guided code reading plus one test run (evidence section at the end). No source was edited. Statements marked "(read, not run)" come from code reading only.

### 1. What "planning" is

Planning turns a licence's imported entitlement (import items with `quantity` / `available_quantity`) and its live CIF balance into `LicenseItemPlan` rows ("plan lines"). Each line says: against import item X, plan quantity Q of output item name N at unit price P, so planned CIF = Q x P. Plan lines are disposable projections: allocation (allotment) later reads them as a cap, and reports read them for "planned / used / remaining".

The rules that drive the calculation are `SionPlanningRule` rows per SION (norm). They are different from `PivotCategoryRule` (report column classification, see Agent B section). They do share one vocabulary: HSN + description matching. They do not share code.

### 2. Files by layer

| Layer | File | Role |
|---|---|---|
| Model | `backend/apps/license/models/core.py` L1290-1420 `LicenseItemPlan`; L1423 `SionPlanningRule`; L1522 `SionPlanningUnitValueRow`; L1569 `SionPlanningPercentageRow`; L1607 `SionInputAliasConfig`; L1687 `SionPlanningProfile`; L1727 `SionPlanningAction`; L1770 `SionPlanningOutputMapping`; L1838 `SionPlanningRun`; L1221 `LicenseReplanRequest` | See section 3 |
| Serializer | `serializers/incentive.py` ~L480-650 `SionPlanningRuleSerializer`, `SionPlanningUnitValueRowSerializer`, `SionPlanningPercentageRowSerializer`, `LicenseIdOnlySerializer`, `BulkLicensePlanningSerializer` | Strategy validation, SION membership of items, total = 100, price-band overlap |
| Views | `views/sion_planning_rule.py` (`SionPlanningRuleViewSet`); `views/item_plan.py` (`LicenseItemPlanViewSet`); `views/license.py` L943 `auto_plan`; `views/replan_status.py` (`LicenseReplanStatusView`); `views/planned_report.py` (report + Excel) | Thin-ish; the rule viewset holds real logic (versioning, allocation-strategy projection) |
| Live engine | `services/sion_planning_execution.py` (`SionPlanningExecutionService`, 1741 lines) | The only engine the UI/worker/Auto Plan use to generate plans |
| Writer | `services/canonical_planning_service.py` (`CanonicalPlanningService`) -> `services/plan_enforcement.py::save_plan_lines_for_license` | All persistence, locks, qty/CIF quantisation |
| Rule matching | `services/sion_rule_engine.py` (`evaluate_expression`, `SionRulePriorityService`, `SionRulePlanningService`) | Bounded JSON expression evaluator; priority ordering; service facade |
| Solvers | `services/percentage_group_solver.py` (`solve_balancing_price_group` live; `reduce_high_rate_first` used on read side; `solve_percentage_group` unused outside tests), `sion_planning_execution.solve_unit_value_mix`, `services/planning_allocation.py::allocate_step` | Decimal math |
| Usage reconciliation | `services/planning_usage_reconciliation.py` (`aggregate_license_usage`, `reconcile_license_plans`), `services/planning_tolerances.py`, `services/plan_utilization.py`, `services/license_plan_presentation.py` | Actual BOE/allotment usage versus plan; presentation only |
| Async | `tasks.py` `replan_license_task`, `replan_sion_batch`; `services/replan_requests.py`; `signals.py` (enqueue on import item, allotment, BOE row, item-name M2M change) | Durable replan queue |
| Scoped planner | `services/scoped_sion_planning.py` (`ScopedSionPlanningService`) | Separate calculation for `/planning?license_number=&sion=` (see defects) |
| Legacy (not on live path) | `services/database_driven_sion_planner.py`, `sion_legacy_configurations.py`, `e126_plan.py`, `e132_plan.py`, `e5_plan.py`, `milk_planner.py`, `split_by_percentage_planner.py`, `sion_rule_resolver.py`, `sion_percentage_capacity.py`, `sion_shadow_comparison.py` | Reached only from tests, mgmt commands (`compare_*`, `migrate_sion_planners_to_db`), or `_compute_license_generic` (called only by `tests/planning_contract_support.py`) |
| Command | `management/commands/plan_norms.py` -> `SionPlanningExecutionService.plan_sion` | CLI planner |
| Frontend | `pages/planning/LicensePlanningWorkspace.tsx` (route `/planning`, LICENSE_MANAGER only); `AllocationStrategyEditor.tsx`, `ExpressionTreeEditor.tsx`, `ResidualPolicyEditor.tsx`, `SplitAllocationPreview.tsx`, `SionAsyncItemSelect.tsx`, `ruleFormValidation.ts`, `ruleConditionDisplay.ts`, `planningPath.ts`; `components/planning/PlanningEditor.tsx` (1267 lines, per-licence manual plan grid) inside `LicensePlanningPanel.tsx`; `services/api/planningRuleApi.ts`; `pages/license-overview/ReplanStatus.tsx`; `LicenseOverviewPage.tsx` / `LicensesTable.tsx` call `autoPlanLicense` | |

### 3. Data model (planning tables)

- `SionPlanningRule` (versioned). Fields: `sion`, `stable_key`, `version`, `name`, `expression` (JSON), `strategy` (STANDARD / SPLIT_BY_UNIT_VALUE / SPLIT_BY_PERCENT, null = legacy = STANDARD), `import_item` (target ItemName for STANDARD), `max_unit_price`, `unit`, `priority`, `is_active`, `execution_output`, `cif_restriction_percentage` (2/3/5/10/NULL, rule level), and legacy `percentage_constraint`, `rule_type`, `rule_group_id`. Constraints: unique (sion, priority) where active; unique (sion, stable_key, version); unique (sion, name, version).
- `SionPlanningUnitValueRow` (rule, import_item, min/max/preferred unit price, cif_restriction_percentage, priority). Unique (rule, import_item); max >= min.
- `SionPlanningPercentageRow` (rule, import_item, percentage, unit_price, max_quantity [ignored by engine], cif_restriction_percentage, priority). Unique (rule, import_item).
- `LicenseItemPlan` (import_item, item_name, license, planned_quantity 15,3, unit_price 15,2, planned_cif_fc 15,2, baseline_used_quantity/cif, planning_rule FK + version + priority, `allocation_provenance` JSON, lifecycle flags is_active/is_deleted/is_cancelled).
- `LicenseReplanRequest`: durable queue with source/applied revision counters on the licence (`planning_source_revision`, `planning_applied_revision`).
- `SionPlanningProfile` / `Action` / `OutputMapping` / `Run`: the older action-pipeline configuration. Live use is limited to `resolve_configuration` reading `action.config["rule_outputs"]` to map a rule to an output label. `SionPlanningRun` is never written anywhere in `backend/apps` (grep: only its class definition, migrations and tests).

### 4. API surface (all under `/api/`)

| Route | Method | Handler | Behaviour |
|---|---|---|---|
| `sion-planning-rules/` | GET/POST | `SionPlanningRuleViewSet` | List (filter `sion`, `is_active`); create (version 1, priority = active count + 1, ActivityLog `SION_PLANNING`) |
| `sion-planning-rules/{id}/` | PATCH/PUT | `update` | Version-append: old row deactivated, new row created with `version+1`, same priority and stable_key, rows copied/replaced |
| `sion-planning-rules/{id}/` | DELETE | `destroy` | Soft retire (is_active False), renormalise priorities |
| `.../import-items/` | GET | `import_items` | ItemNames of one SION, with alias/acronym search, paginated, `no-store` |
| `.../reorder/` | POST | `reorder` | `SionRulePriorityService.reorder` (two-phase bulk_update through 1,000,000+ temporary priorities to respect the unique index) |
| `.../{id}/test/` | POST | `test_rule` -> `SionRulePlanningService.preview` | Single-rule what-if, NOT the waterfall (see defects) |
| `.../preview-sion/` | POST | `SionRulePlanningService.preview_sion` -> `plan_sion(persist=False)` | Full priority waterfall in memory, grouped per licence with change status |
| `.../plan-sion/` | POST | queues one `LicenseReplanRequest` per licence, `replan_sion_batch.delay` on commit; 202 | Accepts only ids (rejects inline `rules`/`expression`) |
| `.../plan-license/` | POST | queue one licence replan; 202 | |
| `.../preview-scoped/`, `.../save-scoped/` | POST | `ScopedSionPlanningService` | Exact licence_number + SION; save requires `preview_version` hash; 409 if stale |
| `.../{id}/allocation-strategy/` | GET/PATCH | projection onto `SionPlanningAction` (type SPLIT) config | FE marks as deprecated |
| `licenses/{id}/auto-plan/` | POST | `LicenseDetailsViewSet.auto_plan` | Synchronous, row-locked, `plan_sion(mode="ALL", force_plan=True)` for every SION in the export manifest |
| `licenses/{id}/replan-status/` | GET/POST | `LicenseReplanStatusView` | planning_state CURRENT / REPLAN_PENDING / REPLAN_RUNNING / REPLAN_FAILED; POST = manual retry |
| `license-item-plans/` | GET, DELETE | `LicenseItemPlanViewSet` | POST/PATCH intentionally 403; DELETE supersedes a line that has allotment links |
| `license-item-plans/bulk-upsert/` | POST | `CanonicalPlanningService.build_canonical_plan(force_replan=True)` | Manual full replace of one licence's plan (PlanningEditor save) |
| `license-item-plans/planning-norms/` | GET | `planning_sion_snapshot` / `applicable_planning_sions` | Read-only SION feasibility snapshot (status FEASIBLE/SHORT/CONFLICT/UNPLANNED/PARTIALLY_PLANNED) |
| `planned-report/`, `reports/planned-report/` | GET | `PlannedReportView` (+ `_format=excel`) | Export of plan lines with live CIF balance; only planning export found |

Permissions: all planning routes use `LicensePermission` (writes need LICENSE_MANAGER per the replan-status comment); the report uses `ReportPermission`; FE route `/planning` requires role LICENSE_MANAGER. Company isolation code paths exist (`CompanyIsolationError`) but every caller passes `company_id=None` (single-org tenancy decision stands).

### 5. Input -> result flow (live path)

```mermaid
flowchart TD
  UI["Workspace: Plan new / Plan all / Auto Plan"] -->|plan-sion, plan-license| Q["LicenseReplanRequest (coalesced per licence)"]
  SIG["signals: import item, allotment, BOE row, item-name mapping changes"] --> Q
  Q --> W["replan_license_task (row lock)"]
  AP["POST licenses/id/auto-plan (sync)"] --> PS
  W --> RS["SionRulePlanningService.plan_sion"]
  RS --> PS["SionPlanningExecutionService.plan_sion"]
  CLI["plan_norms command"] --> PS
  PV["preview-sion (persist=False)"] --> PS
  PS --> CFG["resolve_configuration: newest active rule per stable_key, priority order, output labels"]
  CFG --> CEIL["per licence ceiling = min(live balance with 500 tolerance, export CIF - actual debits)"]
  CEIL --> CMP["_compute_license_new_architecture: waterfall over rules"]
  CMP -->|strategy STANDARD| STD["one line per physical source group"]
  CMP -->|SPLIT_BY_UNIT_VALUE| UV["solve_unit_value_mix per source item"]
  CMP -->|SPLIT_BY_PERCENT| PC["solve_balancing_price_group"]
  STD --> ADD["add_line: cap by remaining qty, remaining CIF, optional per-item CIF"]
  UV --> ADD
  PC --> ADD
  ADD --> WR["CanonicalPlanningService.build_theoretical_strategy_plan"]
  WR --> SAVE["save_plan_lines_for_license: delete all old rows, create new with baselines"]
```

Step by step for `plan_sion(sion, license_ids, persist, mode, force_plan)`:

1. Lock the SION row; `resolve_configuration`: active rules ordered by priority; if a `stable_key` has several active versions only the newest is used; every rule needs an execution output (`execution_output`, else profile `rule_outputs`, else the rule name with a leading number stripped); no rules -> `PlannerConfigurationError` -> API `NO_ACTIVE_PLANNING_RULES`.
2. Eligible licences: have an export row for this SION AND (`flags.is_active` OR already expired). Expiry never blocks planning (comment in code). `force_plan` is accepted but not used by `_eligible_licenses`.
3. Live financial balance per licence (`LicenseBalanceCalculator.calculate_financial_balance_for_licenses`), then `effective_planning_balance_cif`: a non-negative balance strictly below 500.00 counts as 0 (`planning_tolerances.py`). Overdrawn licences offer 0 (DEF-007).
4. `new_plan_cif_ceiling = min(effective_balance, max(sum(export cif_fc for this SION) - actual debited CIF, 0))`. Actual debited CIF = BOE rows + unlinked allotments from `aggregate_license_usage`.
5. Quantity pool `remaining_waterfall_qty = max(sum(import quantity) - actual used quantity, 0)` floored to 3 dp; CIF pool = the ceiling above. Both are shared by all rules of the run (single licence-wide waterfall).
6. For each rule in priority order:
   - If either pool is exhausted, the rule is only diagnosed (`WATERFALL_QTY_EXHAUSTED` / `WATERFALL_CIF_EXHAUSTED`), never planned.
   - `source_group(rule)`: evaluate the rule's JSON expression against each import item (fields: hs_code, description, item_key = joined item names, total/available qty, unit, serial_number, and others); items already claimed by an earlier rule are skipped (one owner per source item). A rule with an empty expression falls back to the import item's ItemName M2M link.
   - STANDARD: quantity = `available_quantity` (fallback `quantity`) floored to 3 dp, one line per physical group (`plan_group_key` = HSN + normalised description + unit; in individual-CIF mode one per source row); target name = `rule.import_item`, or `OutputItemResolver.resolve_or_create` at execution time (preview never creates masters); price = `rule.max_unit_price`.
   - SPLIT_BY_UNIT_VALUE: per source item, `solve_unit_value_mix(rows, available qty, remaining CIF)`: rows sorted by price; if CIF <= qty x lowest price all qty goes to the lowest row; if CIF >= qty x highest price all to the highest; otherwise a linear two-extreme mix `high_qty = (CIF - qty x low) / (high - low)`. Row price = `preferred_unit_price` if > 0 else `max_unit_price`.
   - SPLIT_BY_PERCENT: base = sum of original quantity of matched source; history (BOE + allotments mapped to each target item) is deducted; future source balance = min(original - actual, available). `solve_balancing_price_group` computes each member's target quantity (base x pct), transfers over-utilised members' excess to the highest-priced eligible member, caps total by the source balance, then makes the highest-priced member the "balancing" member whose effective price absorbs any CIF shortage (others keep their configured price). Last row gets the rounding remainder. If rule percentages do not sum to 100 but all percent rules together do, a global split is used.
   - Optional CIF restriction: skip a source item when already-planned + historical CIF >= restriction% x item total CIF (row-level value overrides rule-level).
   - `add_line` (the single place where caps apply): qty = min(requested, remaining qty pool); if price > 0, also min(remaining CIF / price) floored to 3 dp; optional per-item CIF ceiling; CIF = round(qty x price, 2, half up). Provenance JSON records theoretical vs operational qty/CIF.
7. `plan_sion` converts lines to canonical dicts. If no lines: status `SKIPPED_NO_MATCH` and the existing plan is left untouched. Otherwise, because `_compute_license` always returns the strategy architecture (or raises), persistence always goes through `build_theoretical_strategy_plan`: it re-consumes the same ceiling, keeps fully-used SPLIT_BY_PERCENT children as zero rows, sets `review_status = MANUAL_PLANNING_REQUIRED` if consumed CIF exceeds the ceiling, then `save_plan_lines_for_license(delete_existing=True)` which deletes every plan row of the licence (including inactive), consolidates duplicate (item, name, price, rule) keys keeping the first, and stamps `baseline_used_*`.
8. Preview (`persist=False`): `_group_preview` attaches existing vs proposed plan, per matched item deltas, `change_status` NEW / CHANGE / NO_CHANGE / SHORTAGE / SKIPPED (compares a canonical signature of qty, price, CIF, note, rule ids).

Manual path (PlanningEditor -> `bulk-upsert`): `build_canonical_plan` validates (license exists, items belong to license, item names exist, quantities >= 0, strict decimals), locks licence + import items, opens with the LIVE balance (`get_balance_cif`, floor 0), orders by priority then import item id, caps each line to group capacity (`live_allotted_qty + sum(available_quantity)` over the plan group), runs the CIF waterfall (`allocate_step`; constrained branch rounds the derived price DOWN so qty x price never exceeds balance), drops zero-quantity lines, then `save_plan_lines_for_license`. `plan_id` is a content hash.

```mermaid
sequenceDiagram
  participant U as Planner (UI)
  participant API as SionPlanningRuleViewSet
  participant DB as LicenseReplanRequest
  participant T as Celery replan task
  participant E as SionPlanningExecutionService
  participant C as CanonicalPlanningService
  U->>API: POST plan-sion {sion_id, mode}
  API->>DB: coalesce one request per licence
  API-->>U: 202 REPLAN_PENDING
  U->>API: POST preview-sion (immediately)
  API->>E: plan_sion(persist=False)
  API-->>U: simulation (may pre-date the worker)
  T->>DB: lock request, RUNNING
  T->>E: plan_sion(mode=ALL, force_plan=True)
  E->>C: build_theoretical_strategy_plan
  C-->>T: rows replaced
  T->>DB: SUCCEEDED or SUPERSEDED if source revision moved
```

### 6. Business rules extracted (planning)

- Rules are data: matched with a bounded JSON evaluator (depth <= 12, nodes <= 128, no eval); an empty root means match-nothing, never match-all. Duplicate or contradictory leaves are rejected on save.
- One active rule per (SION, priority); edits create a new version, old rows stay for audit; retire = deactivate. Priorities renormalised to 1..n.
- One source import item belongs to the highest-priority rule that actually allocates quantity from it.
- Quantity: 3 dp, floor (ROUND_DOWN) in the live engine; CIF: 2 dp half-up. Never plan above remaining quantity or remaining CIF.
- Theoretical percent targets are caps; actual BOE/allotment usage is deducted once; `available_quantity` is a hard cap (legacy `max_quantity` on percent rows is ignored).
- Live balance (never the cached `balance_cif` column) is the absolute CIF limit; residual below 500.00 is treated as zero; overdrawn offers zero.
- Manual planning path: zero-quantity lines are reported but not stored (they would pin the allotment cap to 0).
- Tolerances used elsewhere (presentation only): available qty < 200 and remaining plan qty < 100 are zeroed.
- Replans are triggered by changes to import items, allotments, BOE rows and item-name mappings; the queue coalesces per licence and marks a run SUPERSEDED if the source revision moved while it ran.

### 7. Validation rules

Rule save: `unit` must be in UNIT_CHOICES (lower-cased); `expression` normalised and validated (allowed fields: available_qty, total_qty, available_value, cif_fc, license_balance_cif, hs_code, description, condition_type, is_restricted, unit, serial_number, item_key; aliases HSN, HSN_DIGITS, PRODUCT_DESCRIPTION, ITEM_KEY); STANDARD needs `import_item` belonging to the SION and no rows; UNIT_VALUE needs >= 1 row, items in SION, each once, non-overlapping bands; PERCENT needs >= 1 row, sum exactly 100.00, items in SION, each once; `output_item` key rejected; cif restriction in {2,3,5,10,NULL}. Engine re-validates (`validate_declarative_rules`) before touching data, including supported strategy set and total = 100. FE mirrors these in `ruleFormValidation.ts` with string-based decimal comparison.

### 8. Permissions and tenancy

`LicensePermission` on rule/plan/replan views; `/planning` FE route requires LICENSE_MANAGER; manual retry POST is manager-only. `CompanyIsolationError` is raised when `company_id` is passed and the licence exporter differs, but no view passes it.

### 9. Frontend behaviour

- `/planning` workspace: SION picker, rules list with drag/arrow reorder (POST `reorder`), rule drawer with expression tree editor and strategy editor (STANDARD / unit-value rows / percentage rows), tabs Rules / Simulation / Version History / Audit Log, actions Save, Test (`/test/`), Preview impact (`preview-sion`), Plan new / Plan all (`plan-sion`, with a confirm dialog for "all"), expiry-scope plan buttons. Unsaved changes disable Plan/Preview and trigger a `beforeunload` guard. URL params `sion`, `rule`, `view`/`tab`, `license_id`, `origin`; with `license_number` + `sion` it loads the scoped preview instead.
- Per-licence `PlanningEditor` (license overview and Masters table): loads `fetchLicense` + `fetchItemPlans`, groups splits per import item, edits quantities/prices/notes, saves all lines through `bulk-upsert`, deletes via `license-item-plans/{id}`, and has an Auto Plan button calling `licenses/{id}/auto-plan/`.
- `ReplanStatus` polls `replan-status` and can POST a retry.
- Unit tests: `AllocationStrategyEditor.test.tsx`, `LicensePlanningWorkspace(.regression).test.tsx`, `SionAsyncItemSelect.test.tsx`, `ruleConditionDisplay.test.ts`, `ruleFormValidation.test.ts`, `planningRuleApi.test.ts`, `PlanningEditor.reconciliation.test.tsx`; Playwright specs touching planning in `frontend/e2e` (role-ui, data-bearing, workflows-remaining*, a11y-*).

### 10. Defects and risks found (ranked)

1. Rule edits silently drop fields (read, not run). `SionPlanningRuleViewSet.update` copies only `name, expression, max_unit_price, unit, is_active, execution_output, import_item, strategy` into the new version. It omits rule-level `cif_restriction_percentage` (the workspace UI exposes it, L372), `percentage_constraint`, `rule_type`, `rule_group_id`. Copy of unchanged child rows omits `cif_restriction_percentage`. In addition the workspace `save()` builds `percentageRows` without `cif_restriction_percentage` although `AllocationStrategyEditor` edits it (L358). Effect: a CIF restriction set on a rule or percentage row is lost on the next save, and the engine then stops enforcing it. No backend test mentions `cif_restriction_percentage` (grep of `apps/license/tests`: zero hits).
2. Four calculation paths, not one. (a) `SionPlanningExecutionService` (live waterfall, used by preview-sion, worker, auto-plan, CLI). (b) `SionRulePlanningService.preview/plan` (per-rule, used by `/test/`): filters by unit, prices from HS code or UnitPriceModel, plans full `available_quantity`, conflict logic, ignores strategies and rows; its result can disagree with the real plan. (c) `ScopedSionPlanningService` (scoped page): percentage rows x original qty minus actual, own CIF waterfall, ignores expressions and unit-value rows, writes `LicenseItemPlan` directly with a queryset `.delete()` and no `baseline_used_*` stamps, bypasses `CanonicalPlanningService`. Its response labels `balance_cif_source` as "LicenseBalance.balance_cif" while the code uses live `get_balance_cif`. (d) `build_canonical_plan` waterfall for manual saves. Any unification must pick (a)+(CanonicalPlanningService) as the engine and turn (b)/(c) into thin views or delegates.
3. E132-style "REBALANCE" is not in the live engine. Legacy `e132_plan.py` and the seeded profile (`sion_legacy_configurations.E132`, action `VALUE_GAIN_SHIFT` PKO -> Cheese) shift quantity from PKO to Cheese to absorb surplus CIF. The live percent strategy never moves quantity: quantities stay at the configured percent of the balance and only the highest-priced member's effective price drops on a CIF shortage; surplus CIF stays unallocated (`unallocated_cif`). Results differ for the same data (legacy test: 100 kg at CIF 452 gives PKO < 40, Cheese > 60; live gives 40/60 and leaves CIF unspent).
4. `mode` NEW/ALL has no effect on persisted plans. `_compute_license` always returns the strategy architecture, so persistence always calls `build_theoretical_strategy_plan`, which has no "already planned" skip; the `force_replan=(mode==ALL)` branch and `already_planned` counters can never trigger. The worker forces `mode="ALL", force_plan=True` anyway, and `plan-sion`/`plan-license` only echo `mode`. `force_plan` is also unused inside `_eligible_licenses`.
5. `REDUCE_EFFECTIVE_RATE` is listed in `SUPPORTED_GENERIC_STRATEGIES` but no branch handles it, so such a rule would validate and then produce nothing silently. The model/serializer do not allow it, so it is unreachable through the API today; the TS `PlanningStrategy` type also omits it.
6. Preview's split-allocation block is dead. `_group_preview` looks for `allocation_provenance["allocation_strategy"] == "SPLIT_BY_UNIT_VALUE"`, `original_quantity`, `original_balance_cif`, `bucket`. Only the legacy `database_driven_sion_planner` writes `allocation_strategy`; the live engine writes `strategy`, so `child["allocation"]` is never filled for live unit-value splits and `SplitAllocationPreview.tsx` gets nothing (read, not run).
7. Two strategy configuration stores. `rule.strategy` + child rows drive the engine. `allocation-strategy` PATCH writes a `SionPlanningAction` (type SPLIT) config using the spelling `SPLIT_BY_PERCENTAGE` (rule strategy spelling is `SPLIT_BY_PERCENT`), with bucket/row config the live engine never reads (`split_action_for_category` has no caller; grep for `buckets` in the engine: none). The FE marks both calls `@deprecated`. `SionPlanningRun` is never written. Agent B's note about the spelling is therefore correct for the action store only.
8. UI plan action does not show its own result. `planSion()` queues the work (202), then immediately calls `preview-sion` and shows it with a "planned" toast; the worker may not have run, so the table can show the old state. Replan-status polling exists only on the licence overview page.
9. Manual plans are not durable. `bulk-upsert` writes rows without `planning_rule_id` or provenance, ignores the UI's `planned_cif_fc` (recomputes qty x price, and can lower the unit price when the CIF pool is short), and the next signal-triggered replan (any BOE, allotment or import item change) does a full delete-and-replace of the licence's plan. Edits made in PlanningEditor survive only until the next trigger (read, not run).
10. `save_plan_lines_for_license` keeps the first of duplicate (item, name, price, rule) lines rather than summing; comment says this is intentional for repeated projections, but the manual path could lose a line if two rows share item, name and price.
11. Minor: FE `AutoPlanResponse` declares a nested `result` while the API returns flat `write_results` / `rules_executed` (only `message` is used, so no visible failure). `plan_license` view contains unused imports and unused `_resolve_sion_for_license`.
12. Percentage rows keep a `max_quantity` column that the engine explicitly ignores ("legacy_max_quantity_ignored" provenance) but the UI still sends it.

### 11. Edge cases worth acceptance tests

- Zero live balance or balance < 500 => no CIF planned, quantities still owned? (engine plans qty only while CIF > 0 for priced rules; zero-price rules can still plan).
- Import item with `available_quantity` NULL (falls back to `quantity`), or available below original because of usage (history deducted once).
- Two rules matching the same import item (first owner wins); rule with empty expression and no linked item (matches nothing).
- Percent rule whose child target is already over-used by BOE/allotments (excess transferred to highest-priced sibling).
- Rule edited while a replan runs (worker returns SUPERSEDED, creates a follow-up request).
- Licence with several SIONs: `auto-plan` and the LICENSE-scope worker loop over every SION, and each `plan_sion` call REPLACES the whole licence plan (`delete_existing=True` deletes all rows of the licence, not only that SION's rows). The second SION's run would erase the first SION's lines (read, not run; verify before relying on multi-SION licences).

### 12. The 40/60 example: what is real

- Repo seeds and tests do contain a 40/60 PKO/Cheese split: legacy `services/e132_plan.py` (40% PKO at 1.80, 60% Cheese at 5.50, tests in `tests/test_e132_plan.py`, e.g. CIF 402 for 100 kg), the seeded profile `E132:ACTION:002:SPLIT targets {PKO 0.4, CHEESE 0.6}` in `sion_legacy_configurations.py`, and a live-engine fixture in `tests/test_split_by_percent_strategy.py::test_theoretical_excess_persists_real_names_and_requires_manual_review` (PKO 40% at 1.80, OLIVE 60% at 5.00, E126-style names).
- "Rule 80 / 69 / 81": not found in repo seeds, models or tests (grep for rule-number literals and the seeded E132 stable keys, which run `E132:RULE:001..008`; the only numbers near are prices like `1.80`). Docs 02/03 by other agents also report rule 58 as the real 40/60 row in the dev data. Any test for those numbers must use a fixture; the existing 40/60 live-engine test is the closest template.

### 13. Tests inventory (planning)

Backend, `backend/apps/license/tests/`: `test_canonical_planning.py` (golden single/multi item, priority, boundaries, zero/negative qty, decimal drift, company/licence isolation, live balance, force replan, transactional rollback, baseline stamps, input validation, no legacy planner imports), `test_sion_planning_execution*.py`, `test_sion_planning_rules.py`, `test_sion_planning_rule_redesign.py` (PATCH version-append, percent row validation), `test_split_by_percent_strategy.py`, `test_percentage_group_solver_quantity_cap.py`, `test_planning_single_entry_point.py`, `test_replan_requests.py`, `test_auto_plan_*`, `test_item_plan_bulk_upsert.py`, `test_item_plan_crud_validation.py`, `test_planning_usage_reconciliation.py`, `test_planning_tolerances.py`, `test_def007_planning_overdraft.py`, `test_unit_value_solver_regression.py`, `test_sion_rule_isolation_audit.py`, `test_planning_security.py`, legacy suites (`test_e1/e5/e126/e132_*`, `test_sion_legacy_configurations.py`, `test_database_driven_sion_planner.py`, shortage and split-by-percentage suites). Gaps: nothing covers `cif_restriction_percentage`; nothing asserts multi-SION licence behaviour; nothing asserts `mode` semantics.

### 14. Evidence (commands actually run)

- `git branch --show-current` -> `feature/fix-to-production`.
- `cd backend && TEST_DB_NAME=test_lm_agent_a_planning python -m pytest apps/license/tests/test_canonical_planning.py test_split_by_percent_strategy.py test_sion_planning_execution.py test_sion_planning_execution_caps.py test_percentage_group_solver_quantity_cap.py test_planning_single_entry_point.py --no-cov -q` -> `86 passed in 21.61s`. Nothing else was executed; the dev database `lmanagement` was not touched; claims marked "(read, not run)" are unverified by execution.
