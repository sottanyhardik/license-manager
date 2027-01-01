# Dynamic Pivot - Phase 2 Query Engine Design (Option B)

Status: DESIGN ONLY. No source, migration or DB write. Owner approved Option B (02 s4): registry-driven layer over the protected services, new `apps/reporting`, code registries, 4 new tables, existing pivot endpoints untouched.
Cites read 2026-12-31 on `feature/fix-to-production`: `license/views/item_pivot_report.py` (view:568 permission, :580 `get`, :618-635 cache, :638 `generate_report`, :792 `return ItemPivotService.build(valid_licenses)`), `license/services/item_pivot_service.py` (svc:144 `build`, :589 balance, :706-713 report dict), `accounts/permissions.py:5,115`, `accounts/models.py:114`, `core/cache_utils.py:45,276`, `core/cache_signals.py:322`, `core/pagination.py:22`, `core/throttling.py:175` (scope `export`), `core/exporters/base.py:18`, `core/reports/envelope.py`, `lmanagement/settings.py:270-320`.
Conventions: **OPEN DECISION (OD-n)** marks every place that depends on an unresolved owner decision; the design is parameterised there and ships with the decision UNDECIDED (see s14). "Alternative" blocks are the compared options per major decision.

---------------------------------------------------------------------------
## 1. Scope and the one hard constraint

The Item Pivot is not a query (02 s1.1): classification, merge keys, percentage pools, provenance fallbacks and priorities are Python in protected services. So the engine does NOT compute money. It (a) calls protected services, (b) **projects** their dict into a flat/pivoted tabular model, (c) applies user config in a pure post-projection layer. Anything the config cannot reach is "protected" (s6).

```mermaid
flowchart LR
  C[Config JSON vN] --> V[Serializer validation + registry check]
  V --> A[Engine adapter\nitem_pivot / flat sources]
  A -->|unchanged call| P[(Protected services\nItemPivotService.build\nitem_usage, balance_calculator)]
  P --> R[Raw envelope dict]
  R --> PR[Projection: dict -> rows x registry fields]
  PR --> F[Filter -> Calc -> Group -> Sort -> Paginate -> Format]
  F --> O[JSON | Excel via core/exporters]
  F --> L[(ReportExecutionLog)]
```

---------------------------------------------------------------------------
## 2. Config JSON schema (`ReportVersion.config`, `schema_version: 1`)

Extends 02 s6. All keys optional unless marked R. Unknown top-level keys -> 400.

```jsonc
{
  "schema_version": 1,                                  // R, int, <= server max (SCHEMA_VERSION_MAX)
  "engine": "item_pivot",                               // R, registry key
  "source": "licence_plan_line",                        // R, registry key; (engine, source) must be a registered pair
  "params": {                                           // PRE-FILTERS: only keys the engine adapter whitelists
    "license_status": "active", "min_balance": 200, "sion_norm": null,
    "company_ids": [], "exclude_company_ids": [], "purchase_status": [],
    "expiry_date_from": null, "expiry_date_to": null     // names == ItemPivotReportView.get params (view:581-590)
  },
  "rows":    [ {"field": "licence.number"}, {"field": "licence.expiry"} ],        // dimensions down the side
  "columns": [ {"field": "cell.key"} ],                              // dimensions across (pivot), [] = flat table
  "values":  [                                                                     // measures
    {"field": "cell.plan_qty", "agg": "sum",  "label": "Plan Qty", "format": {"type": "decimal", "dp": 3}},
    {"field": "calc.plan_cif_per_qty", "agg": "none"}                                   // calc.* = calculated field (s8)
  ],
  "filters": {"op": "and", "items": [                                             // post-projection; nested and/or depth <= 3
    {"field": "cell.plan_qty", "op": "gt", "value": "0"},
    {"field": "licence.expiry",   "op": "between", "value": ["2027-01-01", "2027-12-31"]}
  ]},
  "having":  {"op": "and", "items": []},                                           // GATE-F7: filter on calc.* / group aggregates AFTER aggregation; removes rows/groups only, never recomputes totals (s5.3 step 3b, OD-18)
  "sorting": [ {"field": "licence.expiry", "dir": "asc", "nulls": "last"} ],
  "grouping": {"by": ["licence.notification"], "subtotals": true, "grand_total": true, "collapse_default": false},
  "calculations": [ {"key": "plan_cif_per_qty", "label": "Planned CIF per qty", "expr": "round(cell.planned_cif / cell.plan_qty, 2)",
                     "result": "decimal", "dp": 2, "result_unit": "price",
                     "tests": [{"inputs": {"cell.planned_cif": "200", "cell.plan_qty": "4"}, "expect": "50.00"},
                               {"inputs": {"cell.planned_cif": "0", "cell.plan_qty": "0"}, "expect": {"error": "div_zero"}}]} ],   // user formulas (s8); `tests` <= 10 per formula (s8.4); `result_unit` = as_unit() over the whole expression (s8.1); OD-11 whether in v1
  "layout": {"orientation": "licence_rows", "pin": ["licence.number"], "totals": {"row": true, "column": true},
             "hidden_columns": [], "column_order": [], "column_widths": {}},
  "pagination": {"page_size": 50, "mode": "rows"},                                // rows|groups; server caps (s11)
  "export": {"xlsx": {"sheet_name": "Item Pivot", "include_summary": true}},
  "semantics": {"policy_ref": "default"}                                          // pointer to SemanticsPolicy name, never values (s14)
}
```

Field-reference grammar: `<namespace>.<name>`; namespaces `licence`, `cell`, `item`, `boe`, `allotment`, `trade`, `calc`. Operators per type: `string`: eq,ne,in,not_in,contains,startswith; `decimal`/`int`: eq,ne,gt,gte,lt,lte,between,in; `date`: eq,lt,lte,gt,gte,between; `bool`: eq; all: `is_null`, `not_null`. Aggregations (only when `columns`/grouping collapse rows, and only where the field's `grain`/`summable_over`/unit/currency permit it, s3.2): `sum,min,max,count,none`; `first` is REMOVED (gate F-1); `avg` is forbidden on money/qty/pct/ratio (derive with a formula over sums so div-by-zero rules apply). `unit_price`, `pct` and `ratio` fields allow only `none` (never summed, min/max-ed or counted-distinct). `min`/`max`/`count` on floored (`max0`) or derived cell fields are allowed only where the registry lists them in `allowed_aggs`. Config blocks: `params` = PRE-FILTERS (protected call), `filters` = ROW filters (registry fields, before calculations), `having` = post-calculation/post-group filter (s5.3).

### 2.1 DRF serializer validation (jsonschema not available)
`jsonschema` is absent from all three requirements files (00 #8c). Use nested DRF serializers + one `validate()` that takes the registry as context (`ReportConfigSerializer(context={"user":..., "registry":...})`).

| Rule | Check | Error (HTTP) |
|---|---|---|
| V1 shape | each block a `Serializer`/`ListField(child=...)`, `allow_null=False`; unknown keys rejected by `to_internal_value` override | 400 `config.<path>` |
| V2 size | config <= 64 KB serialised; values <= 50; filters <= 50 leaves, depth <= 3; calculations <= 25; expression <= 500 chars | 400 |
| V3 engine/source | `(engine, source)` in `ENGINE_SOURCES` | 400 |
| V4 field exists | every `field` in registry for that source; unknown key -> 400; a retired field (registry status `retired`, kept as a tombstone) -> ONE code in every context (save, validate, run, preview, export, V13): 422 `field_retired` (restore uses `retired_fields_on_restore`) | 400 / 422 |
| V5 field permission | caller passes `FieldSpec.required_roles` (s9) | 400 (`field_forbidden`); never 403 so field existence is not probed twice |
| V6 op/type | op allowed for registry type; value coerced with `Decimal(str(v))` / `date`; floats in JSON rejected for decimal fields (must be string or int) | 400 |
| V7 aggregation | `agg` in `allowed_aggs`; grain / `summable_over` / unit / currency rule of s3.2 (GATE-F1/F2) | 400 (agg not allowed) / 422 `grain_violation`, `unit_mismatch`, `currency_mismatch` |
| V8 params | only adapter-whitelisted keys; each validated like `get()` does (dates `%Y-%m-%d`, int ids) - mirrors view:593-601 so error semantics match | 400 |
| V9 uniqueness | no duplicate output keys/labels; `calc` keys `[a-z][a-z0-9_]{0,31}` and not colliding with registry | 400 |
| V10 formulas | parse + type-check + dependency graph + reserved-name rule (s8); runs on EVERY save including drafts (one rule; 09 s3.3 conforms) | 422 `formula_invalid` / `formula_cycle` / `reserved_name` |
| V11 semantics | any referenced field with `status="blocked_open_decision"` -> reject at PUBLISH only (draft may save) | 422 `field_blocked_open_decision` |
| V12 version | `schema_version` > max -> 400; < min supported -> auto-migrated by `migrate_config()` | 400 |
| V13 run-time re-validation (GATE-S1) | run / preview / export / restore / unarchive / inspect re-run V3-V12 against the STORED version config with the CURRENT registry and the CURRENT caller roles, every time (registry change, retired field or role change cannot bypass save-time checks); result feeds the single per-caller effective config (s9) | 400/422 as the rule; `field_retired`, `field_blocked_open_decision` |
| V14 limits (GATE-S9) | raw request body <= 64 KB enforced by a custom bounded-read parser (reads at most 64 KB + 1 byte of the stream and answers 413; `DATA_UPLOAD_MAX_MEMORY_SIZE` is unset and only fires on `request.body`, DRF reads the stream, and chunked bodies carry no Content-Length), run AFTER authentication, BEFORE JSON parsing, backed by an nginx `location /api/reports/dynamic/ { client_max_body_size 64k; }` (the repo nginx confs set 100M globally); filter `in` list <= `REPORTING_MAX_IN_LIST` (proposed 500); projected cells (rows x columns) <= `REPORTING_MAX_CELLS` (proposed 2,000,000); formula text <= 500 chars checked BEFORE tokenising; parser depth counted while descending (s8.1) | 413 `request_too_large` / 400 / 422 `result_too_large` |

400 = structurally wrong; 422 = syntactically valid but semantically unsatisfiable (formula cycle, blocked field, test-before-publish failure). Rationale: matches existing precedent of 400 for bad filters (view:593-601) and 409 for domain conflicts (`sion_planning_rule.py:657`).

**Alternative (config validation):** (a) hand-rolled dict walker - rejected, error paths poor, drift; (b) add `jsonschema`/`pydantic` - rejected for now: new dependency in a protected prod stack, owner must approve; revisit if serializers prove too verbose; (c) DRF serializers (chosen) - zero dependency, same error shape as the rest of the API, reuses `drf-spectacular` for OpenAPI.

---------------------------------------------------------------------------
## 3. Registries (code-defined, `apps/reporting/registry/`)

### 3.1 Data-source registry (`sources.py`)
```python
@dataclass(frozen=True)
class DataSource:
    key: str                      # "licence_plan_line"
    engine: str                   # adapter that can serve it
    root_model: str               # "license.LicenseItemPlan"  (informational + inspector)
    grain: str                    # human + machine: "1 row / licence x category:SION cell"
    driver_key: str               # id column independent subqueries group by
    mandatory_predicates: tuple[Predicate, ...]   # NOT user-removable
    fan_out_hazards: tuple[str, ...]              # ids of 02 s2.1 hazards the source must respect
    allowed_joins: tuple[JoinRule, ...]           # whitelist, each with cardinality
    required_roles_read: tuple[str, ...]
```
Mandatory predicates (code, immutable, unit-tested with a "predicate present" assertion per source):
`boe_line`: hidden-BOE exclusion via `annotate_and_exclude_hidden` (`bill_of_entry/models.py:58`), DEBIT-only unless OD-06 decides credit netting; `allotment_line`: allotment with `bill_of_entry` null (item_usage ~140); `trade_line`: not soft-deleted, billed = SALE lines whose trade has no `boes` (item_usage 157-197) - treatment OD-05; `licence_plan_line`: `is_active, not is_deleted, not is_cancelled` (svc:148-153); all: not-deleted where the model has the flag. Because Option B reuses the protected services, these predicates are already applied inside them; the registry copy is (1) documentation, (2) enforced for the future flat-source adapters (Option C), (3) shown in the inspector.

### 3.2 Field registry (`fields.py`)
```python
@dataclass(frozen=True)
class FieldSpec:
    key: str                       # "cell.balance_qty"
    label: str; type: Literal["string","int","decimal","date","bool"]
    kind: Literal["dimension","measure","flag"]
    source: str                    # DataSource.key
    path: str                      # projection path into engine dict, e.g. "items[{col}].balance_qty"
    grain: Literal["cell","licence","item_bucket","global","none"]  # what one value means (GATE-F1)
    summable_over: tuple[str,...]  # dimension keys whose rows may be ADDED; () = never summable (unit_price, pct, ratio, any floored/derived-per-row value)
    currency: Literal["FC","INR","none"]   # GATE-F2; no INR measure is registered until a rate rule is owner-approved
    unit: Literal["qty","cif","price","pct","ratio","count","none"]  # semantic CLASS only. The service emits a physical unit only on the C969 entitlement row (svc:802), never on cells, so NO physical unit tag (KG...) is carried in v1: qty is "norm unit, unverified" (OD-19). price = currency per qty (cell.unit_price)
    allowed_aggs: tuple[str,...]; dp: int | None      # default dp by unit, HALF_UP: qty 3, cif 2, price 2, pct 3, ratio 4, count 0 (owner D-F: qty 3 dp)
    floored: bool = False                              # value is per-cell max0-floored by the service: negatives never offset
    depends_on: tuple[str,...] = ()                    # service-output atoms (below); the ONLY input to blocking, not the field name
    filterable: bool; sortable: bool; groupable: bool
    required_roles: tuple[str,...] = ()               # empty = any role that may run the report
    export_roles: tuple[str,...] = ()                 # extra gate for xlsx/pdf (s9)
    protected: bool = True                            # True = value produced by protected service
    status: Literal["active","blocked_open_decision","deprecated","retired"] = "active"   # retired = tombstone so V4/V13 answer 422 field_retired, not unknown-field
    blocked_by: tuple[str,...] = ()                   # OD ids
    known_issues: tuple[str,...] = ()                 # "R-01","F-05","F-01" ... shown in UI/inspector
    since_registry_version: str
```
Aggregation predicate (ONE rule, checked at save time by V7; replaces the former boolean `additive`; GATE-F1/F2). Let `G` = the effective group-by dimensions (`rows` + `columns` + `grouping.by`) and `D(F)` = the grain dimensions of field `F`: grain `cell` -> {`licence.number`, `cell.key`}; `item_bucket` -> {`cell.key`}; `licence` -> {`licence.number`}; `global` -> {}. `SUM/MIN/MAX(F)` is accepted iff **(1)** every dimension of `D(F)` that is NOT in `G` (i.e. is collapsed by the aggregation) is listed in `F.summable_over` (a dimension may be collapsed only if the field says so); **(2)** for grain `licence`, `G` contains no finer dimension (`cell.*`, `item.*`), because a licence value repeated on cell rows would be multiplied: `licence.*` fields therefore allow only agg `none`, shown at licence level (there is no `first`; there is no run-time "exactly one distinct value" assertion, the check is static, and a run-time mismatch is a bug that returns 500 `internal_error`, never a user-facing 422); **(3)** all summed rows share one `unit` class and one `currency` (mixed -> 422 `unit_mismatch` / `currency_mismatch`); **(4)** no row filter on `cell.*`/`item.*` is combined with a licence-grain measure (s5.3); **(5)** `count(F)` counts non-null values of `F` per group, i.e. ROWS, not distinct licences/items, so it is accepted only when `G` contains `cell.key` (each row is then one licence for that key, so the per-key count equals the number of distinct licences; F10: 2) and is otherwise 422 `grain_violation`; `count_distinct` is not in v1 (DEFERRED, 17.4). **Hierarchy-blind:** the predicate does not know that `cell.product_category`/`cell.sion`/`item.name` roll up `cell.key`, so `SUM(cell.plan_qty)` by category, SION or item name is rejected (`cell.key` collapsed, not in its `summable_over [licence.number]`): a category-level plan total is NOT available in v1. The supported way to get the F9 hand value (N1 300 + N2 200 = 500, same category merged into ONE cell, F-10) is `cell.plan_qty` grouped by `cell.key` (optionally with `licence.number`), which yields the merged cell's 500; no cross-key rollup is offered. Worked consequences: `SUM(cell.balance_cif)` (`summable_over [licence.number]`) is accepted grouped by `cell.key` or by `licence.number` + `cell.key`, and is 422 `grain_violation` grouped by `licence.number` alone or by `item.name`/`cell.sion` alone (`cell.key` collapsed but not listed); the licence-level balance comes from `licence.customs_balance_cif`, not from summing cells. `cell.total_qty`, `cell.restriction_value` and `cell.billed_*` are `summable_over [licence.number]` only: split targets sharing a source each carry the full source qty/CIF (F-05b), so collapsing `cell.key` double counts. Floored values: `cell.*` quantities are per-cell floored (`floored=True`) and negatives never offset; licence `debited_cif`/`allotted_cif` are NOT floored (svc:259-260) while licence `balance_cif` is (svc:589) and its group total is a sum of floored values: every field states `floored`. Cross-licence totals of licence-grain fields are not offered in v1 (DEFERRED, 17.4) although the classic service emits them in group totals. Grouping by `item.name`/`cell.sion` alone is rejected by the same predicate, so grouped totals reconcile to `totals.items` and the item summary.

Types: `decimal` always carried as `Decimal` internally and serialised as string (the pivot already emits Decimal strings, 01 s6.1; `core/utils/decimal_utils.py` conventions). Registry `registry_hash = sha256(sorted(asdict(spec)))`; joins the cache key (s10) exactly like `registry_version()` does for the classifier (view:621).

Initial field families (non-exhaustive; all `protected=True` unless noted): `licence.{number,expiry,exporter,purchase_status,notification,total_cif,debited_cif,allotted_cif,planned_cif,customs_balance_cif}` (`customs_balance_cif` was `balance_cif`: renamed so it cannot be confused with the Financial balance used by the `min_balance` pre-filter, OD-08); `cell.{key,product_category,sion,total_qty,allotted_qty,debited_qty,billed_qty,balance_qty,boe_used_cif,billed_cif,balance_cif,restriction_value,plan_qty,planned_cif,unit_price}`; `item.{name,priority,sequence}`; `group.{totals...}`. Default-deny by DEPENDENCY GRAPH (GATE-F4; replaces the earlier name-prefix list, which missed derived fields). Every field declares `depends_on` over named atoms of the SERVICE OUTPUT: `svc.usage.boe`, `svc.usage.allot`, `svc.usage.billed`, `svc.balance` (svc:589), `svc.provenance` (svc:323-329 fallbacks), `svc.stored_item` (STORED import-item columns `allotted_quantity`/`debited_quantity`/`available_quantity`, svc:386-393: a fifth usage source that does not come from the usage atoms), `svc.plan` (plan rows only). `build_registry(policy)` blocks a field iff its transitive closure (through other fields and `calc.*`) reaches an atom whose OD is UNDECIDED (atom -> OD: `usage.billed` -> OD-05/OD-01; `usage.boe`/`usage.allot` -> OD-01/OD-06/OD-07; `balance` -> OD-01/OD-08; `provenance` -> OD-01; `stored_item` -> OD-01/OD-06/OD-07, same as `usage.boe`/`usage.allot`; safe default = blocked, mapping is not an owner decision); `blocked_by` is the union and the field is `status="blocked_open_decision"`. A field whose closure holds only `svc.plan` stays active. A registry test asserts that these fields come out blocked (the list is a test fixture, not the mechanism): `cell.{allotted,debited,billed}_*`, `cell.balance_*`, `cell.boe_used_cif`, `cell.unit_price` (balance_cif/balance_qty, 2dp HALF_UP, None if qty<=0, svc:46-50), `cell.total_qty`/`adjusted_total_qty` (percentage plans: own_excess is derived from usage, svc:340-343; blocked as a whole field), `cell.source_items[].{allotted,debited,available}_quantity` (`svc.stored_item`, svc:386-393), `cell.own_excess_qty` and `cell.excess_other_item_qty` (usage-derived, svc:340-343), `cell.is_within_planning_tolerance` (from `available_qty`, svc:565), `cell.item_cif_cap`/`has_item_cif_cap`/`has_explicit_item_cif_cap` (`svc.provenance`, OD-01), `cell.canonical_item_cif_capacity` (svc:373), `cell.available_cif`, `cell.item_available_cif_before_plan`, `cell.item_balance_cif_after_plan`, `cell.available_qty`, `cell.balance_qty_after_plan`, `cell.remaining_qty`, `cell.actual_used_{qty,cif}`, `cell.over_utilized_*`, `cell.over_planned_*`, `cell.is_over_*`, `cell.status` (svc:540-560), `licence.{debited,allotted,customs_balance}_cif`, `licence.financial_balance_cif`, `licence.issues`/`issue_count`/`highest_issue`, every `group.*`/`summary.*` field (`actual_balance_cif`, `final_balance_cif`, `overdrawn_cif`, `planning_coverage_percent`) and the top-level `items[]` projection. These stay active (plan-only closure; `cell.percentage_target_qty` is plan x percentage at svc:330, closure `svc.plan` only, but `adjusted_total_qty` that adds `own_excess_qty` stays blocked; `cell.restriction_percent` is a rule/plan lookup, svc:219-232/407, plan-only): `cell.percentage_target_qty`, `cell.restriction_percent`, `licence.total_cif`, `licence.planned_cif`, `cell.plan_qty`, `cell.planned_cif`, `cell.effective_planned_*`, `cell.restriction_value` (source CIF x pct), `item.*` identity (F-10 still applies). Registry typing of unquantized derived values: `summary.planning_coverage_percent` is `pct`, `item.average_planned_unit_price` (planned_cif/planned_qty) is `price`, both agg `none` only, with dp. Projection path mapping must distinguish `cell.balance_cif` (via `_add_balance_fields`) from licence `customs_balance_cif` (svc:589): the service uses the same raw key for both. The service output holds four different "used" definitions (top-level `items[].actual_used_qty` INCLUDES billed while `project_item_summary` omits it): recorded here; 05 s3 now carries the fourth row (third pass). Only the verbatim `item_pivot_legacy` passthrough is exempt.

### 3.3 Calculated-field registry
Built-ins (`calc.*`, code, `protected=False`, formula text stored in code, parsed by the same engine as user formulas): `unit_price_check`; system calcs `calc.used_*` (e.g. `calc.used_total_qty` = debited+allotted+billed) ship ONLY with owner-approved definitions and are `blocked_by` OD-05/OD-01 until then. `utilisation_pct` is removed: any "(total - balance)/total" formula re-derives used from the floored balance and hides over-use (GATE-F3). The names `used`, `balance`, `available` (and prefixes `used_`, `balance_`, `available_`) are RESERVED to system calcs/registry fields; a user `calc.*` key using them is rejected (422 `reserved_name`). Blocking propagates: a `calc.*` that depends (transitively) on a blocked field is itself `blocked_open_decision` with the union of `blocked_by`. User formulas live in `config.calculations` (s8), versioned with the report (02 s3 decision).

**Alternative (registry storage):** DB-editable registry (rejected: lets a UI/DB edit remove mandatory predicates, 02 s3), YAML/JSON files loaded at boot (rejected: no type checking, import-time errors), Python dataclasses (chosen: reviewed, tested, hashable, IDE-navigable).

---------------------------------------------------------------------------
## 4. Safe join / independent-subquery strategy

Reaffirms 02 s2.2 and binds it to Option B:
1. **Option B never joins.** The protected services already batch one query per measure group keyed by import item / licence (`get_item_usage_for_items`, `billed_no_boe_*_bulk_map`). The engine receives dicts; there is no join to get wrong.
2. **Cross-source enrichment** (e.g. add `trade.last_invoice_date` to a licence row) is done by a registry `Enricher`: one batched query `WHERE licence_id IN (...)` grouped by the driver key, result attached by dict lookup. Never `JOIN ... SUM`.
3. **Static checks at registry load** (test-enforced): (i) a measure's source and the driver differ => measure declares `enricher` and its `grain`/`summable_over`; (ii) two enrichers on one-to-many children may not share a query; (iii) any M2M (`items`, `boes`, `allotment`) appears only as `EXISTS`/`Subquery`, never `join`; (iv) every `broadcast` header measure (licence `total_cif` on a line grain) has `grain="licence"` and an empty `summable_over` at cell level (never summed across cells).
4. **Query budget:** O(#enrichers) + the protected service's own budget (existing `test_item_pivot_query_budget`); asserted with `assertNumQueries`/`CaptureQueriesContext` in the new tests.
5. `license_balance_mv` and `ItemPivotAggregationService` are NOT registrable sources (02 s1.2, s1.4); registry test asserts no source references them. Whether to fix them: OD-09.

**Alternative (join strategy):** (a) single wide join + GROUP BY: rejected (the `license_balance_mv` fan-out bug); (b) ORM `Subquery` correlated per measure: viable for Option C flat sources, one query, but opaque for Python-computed measures; (c) batched IN-queries attached in Python (chosen for B; same pattern as the protected code, easy to prove row-count invariants).

---------------------------------------------------------------------------
## 5. How Option B calls the protected service, then applies config

### 5.1 Adapter contract
```python
class EngineAdapter(Protocol):
    key: str
    def fetch(self, params: ValidatedParams, user) -> RawResult: ...        # calls protected code only
    def project(self, raw: RawResult, sources: list[DataSource]) -> TabularModel: ...
```
`item_pivot` adapter: builds the same normalised arguments as `ItemPivotReportView.get` (view:581-601) and calls `ItemPivotReportView().generate_report(days=30, sion_norm=..., company_ids=",".join(...), ..., min_balance=..., license_numbers=...)` (view:638), which selects licences (including the Financial-balance `min_balance` filter, view:724-735) and ends at `ItemPivotService.build(valid_licenses)` (view:792). This is the existing public-by-usage seam, used today by `get` and by tests, so the adapter reproduces filtering with zero re-implementation. Params are passed as strings exactly as the view builds them.

**Alternative (seam):** (a) extract licence selection into a service (edits protected file: forbidden in Phase 2-4); (b) call `ItemPivotService.build` directly with an own licence query (duplicates the `min_balance`/status/purchase-status logic -> drift; rejected); (c) instantiate the view and call `generate_report` (chosen; cost: a view object outside a request, acceptable because the method uses no `self.request` - verified by reading view:638-792; the parity test fails loudly if that ever changes). OD-12 (branch/dead-code removal) may later make (a) possible.

### 5.2 Projection
`project()` walks `groups[].licenses[].items{key:cell}` and emits a `TabularModel` = list of flat `Row` dicts at the **finest grain** (licence x column-key), each carrying every registered field value as `Decimal`/`date`/`str`, plus `group` metadata. Dimension fields repeat; `licence.*` measures are tagged `grain="licence"` (broadcast) and are never summed across cells (prevents the 02 s2.1-8 trap; the engine raises `grain_violation` -> 422 if configured, s3.2). The raw envelope is never mutated (deep-copied only when a calc needs it; projection reads).

### 5.3 Post-projection pipeline (pure functions, no DB)
Order is fixed and documented because it determines semantics:
0. **pre_filters** = `params`: the only narrowing that reaches the protected service, including the Financial-balance `min_balance` (F-01). They are NOT row filters and the UI labels them separately (GATE-F7). A user row filter `licence.customs_balance_cif >= X` is a different filter (Customs-style balance) from `params.min_balance` and is labelled accordingly;
1. **row filters** (`filters`) on projected rows, registry fields only (filtering on `calc.*` here is rejected 400 `filter_on_calc`; use `having`). Config combining row filters on `cell.*`/`item.*` with licence-grain measures is rejected 422 `grain_violation` (otherwise a licence row would no longer equal the sum of its cells);
2. **calculations** (per-row formulas, then group-level formulas);
3. **grouping / pivot** (`rows`/`columns`/`values`, subtotals, grand total) - aggregation per the grain rules of s3.2 with Decimal; totals and subtotals are computed from UNROUNDED values, `quantize` only at presentation (step 6);
3b. **having** (defined once): a filter on `calc.*` and group aggregates evaluated AFTER step 3. Scope: with grouping/pivot it tests each GROUP row (after aggregation, on aggregates and group-scope calcs); on a flat table it tests each row after row-scope calcs. Effect: it only removes rows/groups from the result, from `count`/`total_pages` and from the page set. It recomputes NOTHING: surviving groups keep their subtotals and the grand total / `totals` stay over the filtered set BEFORE having, labelled `totals.scope = "pre_having"`, `meta.having_applied = true`, `meta.rows_before_having = N`, so visible rows may not add up to the shown total. An error value inside `having` is falsey and counted in `meta.calc_errors`. **OPEN DECISION OD-18** (recompute totals after having?): safe default = pre-having totals, labelled. The label is MANDATORY wherever totals are shown (UI 04 s6H item 4b, Excel 09 s3.14): "Total of all N groups before HAVING (M shown)" whenever `meta.having_applied`; if the owner prefers, flipping OD-18 to post-having recompute removes the label;
4. **sorting** (stable; `nulls` policy; ties broken by registry natural key for deterministic exports);
5. **pagination** (post-sort, rows or groups; totals computed over the FULL filtered set, never over the page);
6. **formatting** (dp, thousands, date format `DATE_FORMAT` - presentation only; the ONLY place rounding happens; JSON keeps raw Decimal strings alongside `display` when requested). Note: the classic item summary rounds per bucket then sums rounded rows (F11); dynrep totals are exact sums of unrounded values, so a documented sub-cent difference vs classic is possible, shown in the parity report rather than hidden. Export numbers (one rule, 09 s3.14): the numeric cell holds the value QUANTIZED at the field's dp (HALF_UP) written as a number with a matching `number_format`; totals are computed from unrounded values and quantized once; Excel stores IEEE doubles (about 15 significant digits), so a sum of the displayed cells may differ from the displayed total by a sub-unit, which the parity report shows; a Decimal is never written as text in a numeric column.
Filter-on-computed means no cost pushdown (02 s12); `params` are the only narrowing that reduces service work, so the UI must show them as "pre-filters".

**Alternative (pipeline location):** (a) in SQL - not possible for computed fields; (b) in the protected service - forbidden; (c) post-projection in Python (chosen). Memory ceiling is handled by limits (s11).

---------------------------------------------------------------------------
## 6. Config-controllable vs protected

| Config controls | Protected (never config-controllable) |
|---|---|
| column/value selection, order, label, width, pin, hidden | category classification, A3627/C969 registries, `product_classification.py` |
| row/column pivot dimensions among registered dimensions | cell merge key `category:SION`, `_merge_plan_cell` |
| post-filters on registered fields; pre-filter `params` (whitelisted) | percentage-pool excess, CIF capacity, `audit_remaining_quantity` provenance fallbacks |
| sort, grouping, subtotals, totals display | usage attribution (mapped usage, fallback F-05, billed whole-source F-05b), hidden-BOE, allotment-vs-BOE rules |
| number/date formatting, dp **display** (never rounding of stored values) | `balance_cif` flooring (svc:589), licence-level used/balance definitions |
| user formulas over registered fields (s8) | any value in the raw envelope: formulas read them, never rewrite them |
| export layout/sheet name | Financial balance calculation (`balance_calculator.py`), `min_balance` filter semantics |
| semantics POLICY selection only via registry-owned named policies (s14) | the policy definitions themselves |

Principle: **a config can hide, reorder, filter, aggregate, relabel and derive; it cannot change what a protected number means.** Derived numbers are visibly namespaced `calc.*`.

---------------------------------------------------------------------------
## 7. (reserved - engine for flat sources, Option C)
Out of scope for Phase 2-4. If approved later: single driver, additive measures only, subquery per measure group, same registry/predicates, golden tests against the SQL of the legacy list endpoints. Not designed further here.

---------------------------------------------------------------------------
## 8. Formula engine

### 8.1 Grammar (restricted, parsed to AST by a hand-written Pratt/recursive-descent parser; NO `eval`, NO `ast.parse`, NO `Decimal(str)` from arbitrary text outside number literals)
```
expr     := or_expr
or_expr  := and_expr ("or" and_expr)*
and_expr := not_expr ("and" not_expr)*
not_expr := "not" not_expr | cmp
cmp      := sum (("<"|"<="|">"|">="|"=="|"!=") sum)?
sum      := term (("+"|"-") term)*
term     := unary (("*"|"/"|"%") unary)*
unary    := ("-"|"+") unary | atom
atom     := NUMBER | STRING | "null" | "true" | "false" | REF | CALL | "(" expr ")"
CALL     := FUNC "(" [expr ("," expr)*] ")"
FUNC     := abs | round | floor | ceil | min | max | coalesce | nullif | safe_div | pct | is_null
          | if | as_unit | sum | count                    // sum/min/max/count double as group-scope aggregates (8.3)
NUMBER   := [0-9]+ ("." [0-9]+)?                          // ASCII digits only, parsed straight to Decimal, no float/exponent path
STRING   := "'" ( [^'] | "''" ){0,64} "'"                  // '' = one literal quote; the 64 counts DECODED characters; comparison only
IDENT    := [a-z_][a-z0-9_]*                              // ASCII only
REF      := IDENT ("." IDENT)*
```
Identifier rules (GATE-B6): (1) A REF is resolved by EXACT match against registry keys, which contain dots (`cell.balance_qty`, `licence.expiry`), or calc keys of the same config (`calc.x`, or bare `x`). Bare registry names without namespace (`balance_qty`) are NOT resolved: unknown name, no suffix guessing. (2) An IDENT immediately followed by `(` is a CALL and must be in FUNC; otherwise it is a REF. (3) Reserved words: `and or not null true false if` and every FUNC name; a bare REF equal to a reserved word is a parse error; V9 additionally forbids a `calc` key equal to a reserved word or FUNC name, and a registry test asserts no registry key segment is reserved. (4) `if(c, a, b)` is a normal CALL with lazy branches (only the chosen branch is evaluated, so `if(cell.plan_qty != 0, cell.planned_cif / cell.plan_qty, null)` never raises). A null condition selects `b`. (5) The tokenizer is linear, ASCII-only (unicode digits and `1e3` rejected) and runs only after the char-count check (<= 500). The parser increments a depth counter while descending and aborts at depth 12 (not after the AST is built).

Function argument rules: `abs/floor/ceil(x)` one arg, unit and currency kept; `round(x[, n])` with `n` an integer LITERAL 0..6 (default 0), unit and currency kept; `min/max` with >= 2 args is the ROW-scope scalar form and needs identical unit+currency; `min/max` with exactly ONE registry-field argument is the group-scope AGGREGATE (8.3, group scope only; a 1-arg call at row scope is 422 `formula_invalid`); at row scope ANY null/error argument gives null/error (same as arithmetic), at group scope aggregates skip nulls (8.2); `coalesce(a, b, ...)` >= 2 args of identical unit+currency (a bare number literal AND a `null` literal adopt the others' unit/currency; an all-`null` call is untyped `null`, unit `none`), result that unit; caution: `coalesce(cell.unit_price, 0)` returns `0` of unit `price`, so a missing price (None, qty <= 0) becomes indistinguishable from a real `"0.00"` (F6b vs F7): do not use a numeric default to mask None; `nullif(a, b)` result unit of `a`, `b` same unit or a literal; `if(c, a, b)` with `c` boolean, `a`/`b` identical unit+currency (a number or `null` literal adopts the other branch's unit/currency), result that unit; `safe_div(a, b[, default])` unit as `/` (8.2), `default` a literal adopting the result unit; `pct(a, b)` `a`/`b` identical unit+currency, value `safe_div(100*a, b, null)` but result unit explicitly `pct` (this overrides the `/` -> `ratio` rule), currency `none`, `null` (not an error) when `b == 0`; `is_null(x)`; `as_unit(expr, 'unit')` re-tags the unit of a `*`/`/` (ratio) result to a registry UNITS value, same currency, never changes the value, and cannot cast across currency or to a reserved-name semantic; config `result_unit` is `as_unit` applied to the whole expression. `%` is Decimal remainder (`Decimal.remainder`: truncating, result takes the sign of the dividend), NOT percent; `a % 0` -> `div_zero`; both operands must have the same unit+currency (a number literal adopts) and the result keeps that unit and currency. **Comparison rule (`cmp`):** both operands need identical unit class and currency (a number or `null` literal adopts the other operand's, so `cell.plan_qty != 0` type-checks as qty vs qty); `==`/`!=` also allow string/bool/date of the same type; result type `bool`, unit `none`; a class mismatch is 422 `unit_mismatch`, a currency mismatch 422 `currency_mismatch` (V10 every save).
No attribute access, indexing, lambdas, string ops, loops, user function definitions, `**`, or names outside registry/calc keys. Limits: <= 500 chars, AST nodes <= 200, depth <= 12, function-call count <= 20 (V2/V14).

### 8.2 Typing and Decimal rules
- Types: `decimal`, `int` (promoted to decimal on mixed math), `bool`, `date` (only comparable / `coalesce`), `string` (only comparable). Mixed-type op -> 422 `formula_invalid` on EVERY save including drafts and on `formulas/validate` (V10); never first at publish and never at run time.
- All arithmetic on `decimal.Decimal` in a local context: `prec=28`, `rounding=ROUND_HALF_UP`, traps on `InvalidOperation`/`DivisionByZero`/`Overflow` (`DivisionByZero` MUST be an explicit trap, else `x/0` silently yields Infinity), exponent limits `Emax=40`, `Emin=-40` set explicitly so magnitude growth cannot occur (no `**` in grammar; breach -> `overflow`), **never** float (`float` literals impossible by grammar; JSON floats in `value` rejected V6). `Decimal.__truediv__` runs in that context.
- **Rounding:** intermediate results are NOT rounded (full precision); only `round(x, n)` or the final `result`/`dp` quantizes (`quantize(Decimal(1).scaleb(-dp), ROUND_HALF_UP)`). Defaults when `dp` omitted, by the result's unit (HALF_UP): qty 3, cif 2, price 2, pct 3, ratio 4, count 0 (owner D-F: qty 3 dp; price 2 matches the service's 2dp `unit_price`, so `safe_div(sum(cell.balance_cif), sum(cell.balance_qty))` reproduces `totals.items.unit_price` only at dp 2). **Unit algebra** (semantic classes; physical units are not tracked, OD-19). Scalars = number literal, `ratio`, `pct`, `count`. `+ - % min max sum coalesce if nullif` and comparisons need identical class AND currency (a bare number literal or `null` adopts the other operand's); a mismatch is 422 `unit_mismatch` / `currency_mismatch`. `*`: scalar x X -> unit and currency of X; `qty * price` -> `cif`; any other non-scalar product -> 422 `unit_mismatch`. `/`: X / scalar -> X; same class and currency -> `ratio` (currency `none`); `cif / qty` -> `price`; `cif / price` -> `qty`; scalar / non-scalar or any other pair of different CLASS -> 422 `unit_mismatch`; a pair of the same class that differs ONLY in currency (e.g. FC cif / INR cif) -> 422 `currency_mismatch` (one code per case, as `+ -`). `abs floor ceil round` keep the unit; `safe_div` as `/`; `pct(a, b)` -> `pct` (explicit exception to `/` -> `ratio`); `%` keeps the operand unit; `as_unit(expr, 'u')` (config `result_unit`) overrides the inferred class, never the currency; INR results stay rejected until a rate rule is approved.
- **Division by zero (explicit):** `a / b` with `b == 0` (including `0 / 0`, which Decimal raises as `DivisionUndefined`, an `InvalidOperation` subclass; both are caught BEFORE the generic overflow mapping) -> **error cell** (value `null`, `error: "div_zero"`; the UI may show a localised label, exports write the cell EMPTY with a status column, never text), NOT 0 and NOT silent skip, so a business user never reads a wrong 0. `safe_div(a, b, default)` returns `default` (literal, default `null`) when `b == 0` or `b is null`. `pct(a, b)` = `safe_div(100*a, b, null)`.
- **Null rules:** any arithmetic with `null` -> `null` (SQL-like); comparisons with `null` -> `null` (falsey in filters, shown as blank); `and`/`or` use three-valued logic; `coalesce(x, y, ...)` first non-null; `nullif(a,b)`; `is_null(x)`. A null in an aggregate is skipped for `sum/min/max/count(field)`; an all-null group sums to `null` not 0 (UI distinguishes blank from 0). Empty string is not null.
- **Row errors never abort the run:** the cell carries `error`; the response `meta.calc_errors` counts per formula; export writes the cell EMPTY plus a status column/comment (`div_zero`), never text (09 s3.14). A formula whose error rate is 100 percent fails test-before-publish.
- `Overflow` / exponent-cap breach -> `error: "overflow"`; any other `InvalidOperation` -> `error: "invalid"`. `DivisionByZero`/`DivisionUndefined` -> `div_zero` only.
- **Error propagation (GATE-B6):** an error is a value distinct from null. Any arithmetic, comparison or function (except lazy `if` branches not taken) with an error argument yields that error (first in left-to-right order). `and`/`or` use three-valued logic with short-circuit: `false and error` = false, `true or error` = true, otherwise the error propagates. `coalesce` returns an error if it is reached before a non-null. An error in a group aggregate makes the aggregate an error (never skipped, so totals are never silently short). Filters/`having` treat error as falsey and count it in `meta.calc_errors`.
- **Min/max/null:** row scope null-propagating (above); group scope `sum/min/max/count(field)` skip nulls (all-null group -> null).
- **Unit and currency tags:** each FieldSpec carries `unit` and `currency`; `+ - min max sum` require equal tags; `*`/`/` follow the unit algebra above (or `as_unit`); `calc` results inherit tags; a calc result with currency INR is rejected until a rate rule is approved (GATE-F2).
- **Group-level ratios** are always recomputed from group sums (`sum(a)/sum(b)`), never averaged across rows; `avg_of` is not in the grammar (removed).
- Determinism: pure function of (row values, AST). Same input -> same output; no time, random, locale.

### 8.3 Dependency graph
Nodes = calc keys; edges = references to other calc keys. Built at validation; cycle -> 422 `formula_cycle` naming the cycle. Evaluation order = topological; evaluated per row (row-scope) or per group (group-scope: `sum(field)`/`min(field)`/`max(field)`/`count(field)` with ONE registry-field argument are *aggregate functions* allowed only at group scope and subject to the s3.2 grain/unit/currency rules; `avg_of` is not provided). Row-scope formulas cannot reference group-scope formulas (type error). A formula referencing a retired/blocked field fails V4/V11.

### 8.4 Validation and test-before-publish
1. Parse, type-check, cycle-check (V10) on every save (also draft).
2. **Publish gate** (`POST .../publish`): server runs the draft against (a) a **fixture sample** (up to 200 projected rows chosen deterministically from the caller's real run at limit `sample_rows`, or the seeded golden fixture when none) and (b) per-formula **author-supplied test cases** in `calculations[i].tests: [{"inputs": {...}, "expect": "12.50"}]` (<= 10/formula; `expect` is a Decimal string compared exactly, `null`, or an error object `{"error": "div_zero"|"overflow"|"invalid"}` using the error ids of 8.2, never the display text `#DIV/0`; `inputs` are Decimal strings/ints typed by the registry field they name). Publish succeeds only if all tests pass, no formula has 100 percent errors, and no referenced field is blocked (including transitively through `calc.*`, and including fields of undecided P0/P1 defects F-05/F-05b/R-01, s14). The gate result is bound to the `config_sha256` of the tested draft; publish refuses if the draft being published has a different hash (TOCTOU, GATE-S11). Gate result stored in `ReportVersion.config_sha256` metadata + `ReportAuditLog.detail`.
3. `POST .../formulas/validate` (read-only, no save) returns AST, inferred types/units, dependency order, sample results, warnings (`unit_mismatch`, `possible_div_zero` when a divisor is a measure that is 0 in the sample).
4. Property tests (s16): evaluator equals a reference `Decimal` computation on random inputs; no input escapes the grammar (fuzz with Python-injection strings: `__import__`, `().__class__`, `1e999`, unicode digits - all rejected).

**OPEN DECISION OD-11:** whether user formulas ship in v1 (02 checklist proposed no). Design: `calculations` is accepted by the schema but the serializer rejects non-empty arrays unless setting `REPORTING_USER_FORMULAS=True` (default False); built-in `calc.*` ship regardless. Nothing else changes if flipped.

**Alternative (formula engine):** (a) Python `eval` with restricted globals - rejected, known sandbox escapes; (b) `ast.parse` + node whitelist - viable, smaller code, but Python semantics leak (`**`, float literals, `1_0`, chained comparisons, `and` returns operands) and the error messages are Python's; rejected for a money engine; (c) third-party (`simpleeval`, `asteval`, `pyparsing`) - new dependency, float-default math; rejected; (d) own grammar + Pratt parser + Decimal evaluator (chosen): ~300 lines, total control of null/div-zero/rounding, trivially fuzzable. Cost: we own it; mitigated by s16 tests.

---------------------------------------------------------------------------
## 9. Permissions

Existing: roles are Django Groups; `has_any_role` (`accounts/models.py:114`); `BaseRolePermission` (`accounts/permissions.py:5`), `ReportPermission` read roles `REPORT_VIEWER, LICENSE_MANAGER, TRADE_MANAGER, ALLOTMENT_MANAGER, BOE_MANAGER, INCENTIVE_LICENSE_MANAGER`, no write (`permissions.py:115-118`). Superuser bypass is built into the base class.

New (in `apps/reporting/permissions.py`, subclassing `BaseRolePermission`, no edit to `ReportPermission`):
| Class (09 s1.3 code) | read | write | 09 catalogue rows |
|---|---|---|---|
| `DynamicReportRunPermission` (RUN) | same list as `ReportPermission` PLUS `REPORT_BUILDER` and `REPORT_ADMIN` (so a builder/admin-only user can load the registry and run; a user holding only those groups would otherwise get 403 on rows 1-3, 5, 8, 9) | - (run/preview/export are POST but read-intent: every method treated as read, the `LicenseReadOnlyPermission` pattern, `permissions.py:36-49`) | 1-3, 5, 8, 9, 15, 17, 18, 23, 26 |
| `DynamicReportBuilderPermission` (BUILD) | RUN roles (incl. `REPORT_BUILDER`/`REPORT_ADMIN`) | `REPORT_BUILDER` or `REPORT_ADMIN` (new Groups; owner creates them) | 4, 6, 7, 10-14, 16, 22, 25 |
| `DynamicReportBuilderOnlyPermission` (BUILDER) | `REPORT_BUILDER` or `REPORT_ADMIN` for EVERY method including GET | same | 19, 20 |
| `DynamicReportAdminPermission` (ADMIN) | `REPORT_ADMIN` only | `REPORT_ADMIN` | 21, 24 |

Second-pass correction: the first draft gave ADMIN a `REPORT_BUILDER` read set. `BaseRolePermission` grants GET to the read roles (`permissions.py:19-23`), so every builder would have passed `has_permission` on the audit log and admin list. Rows 21/24 now use a class whose read set is `REPORT_ADMIN`; row 20 (executions) uses BUILDER and relies on `get_queryset` returning OWN rows unless the caller holds `REPORT_ADMIN`, with a test using a plain builder token. All classes live in `apps/reporting/permissions.py` (no edit to `accounts/permissions.py`). Superuser passes ROLE checks only; it is bound by the approver rule (s13) and by field/visibility rules.

**OPEN DECISION OD-13:** exact roles (`REPORT_BUILDER`/`REPORT_ADMIN` names, who may publish). Parameterised: role names are module constants in `reporting/permissions.py`; tests use the constants.

Layers (all must pass):
1. **Endpoint role** (table above). Never widens access implicitly: a user who can view `/reports/item-pivot/` can run the classic definition only.
2. **Definition visibility** `PRIVATE | ROLE:<group> | ALL_REPORT_VIEWERS` (02 s3). Queryset is filtered by visibility in `get_queryset`; others get 404 (not 403) to avoid existence leaks. Non-owners/non-admins only ever see a definition that HAS a published version (`published_version_id IS NOT NULL`) and only its PUBLISHED version; drafts and history are owner/`REPORT_ADMIN` only (s13). Slug lookups (`?slug=`) and slug-conflict checks use this same queryset and are per owner (s13), so a slug is never an existence oracle for another user's PRIVATE report. `ReportShare` optional (OD from 02 checklist).
3. **Per-field**: `FieldSpec.required_roles`. ONE rule (GATE-S2): the **effective config** is computed once per caller by `effective_config(stored_version, user)` = (V13 re-validation) + strip + reject. STRIP: output columns/values and calculations (with their dependents) the caller lacks, when the definition was authored by someone else (listed in `meta.omitted_fields`, so a shared report degrades instead of failing). REJECT (400 `field_forbidden`, never silently ignored, prevents inference): any filter, `having`, sort, group-by or runtime filter/sort on a field the caller lacks. At author/save time every forbidden reference is a hard 400 (V5). Preview, run, export, inspector and the cache scope ALL consume this same effective config object; no code path reads the stored config directly for execution.
4. **Export**: separate gate `export_roles` per field plus the endpoint role; throttled by existing `ExportRateThrottle` scope `export` (`throttling.py:175`, 100/hour). **OPEN DECISION OD-14:** which fields (e.g. purchase price/party) are export-restricted; default registry tags none, so export == screen.
5. **Row scope:** single-org tenancy (owner decision Dec 2026) => no tenant filter; the protected services return all licences the existing pivot returns. If per-company row scoping is ever added it must live in the adapter, not the config.

**Alternative (field ACL):** (a) per-field ACL table (rejected: duplicates RBAC, 02 s3); (b) Django `Permission` objects per field (rejected: hundreds of perms, migrations on change); (c) registry tags + Groups (chosen).

---------------------------------------------------------------------------
## 10. Caching

Key (immutable versions make this safe):
`view:dynrep:{registry_version()}:{registry_hash}:{version_id}:{scope}:{data_version}:{sha256(canonical(runtime_params, page, sort_override))}` (`data_version` added: S1 below, GATE-B1)
- `registry_version()` (classifier) and `registry_hash` both included: a rule or field change misses at once (view:621 precedent).
- `scope` = the caller's **effective field-permission class**: `sha256(sorted(omitted_field_keys))[:12]` + `fmt`. Users with identical visible fields share entries; users with different field access never do. Because Option B has no row scope, user id itself is NOT in the key (it would defeat sharing); if OD-row-scope arrives, add it.
- Cached object = the post-projection **unpaginated** table (so paging/sorting hits cache) up to `CACHE_MAX_ROWS` (default 20,000; larger results are not cached). TTL 300 s, same as the classic pivot (view:635). Also cached separately: the raw protected-service envelope keyed by `view:dynrep:raw:{registry_version()}:{data_version}:{params_hash}` (GATE-B1: without `data_version` raw envelopes stay stale up to 300 s and silently re-open R-03) so many definitions over the same params share one ~seconds-long build. The raw envelope holds every field for every role: it is NEVER returned directly, only through the per-caller projection of the effective config (s9); a test asserts a user with fewer fields never receives a cached full payload (GATE-S13). A single-flight lock `dynrep:lock:{raw_params_hash}` (`cache.add`, TTL 120 s, released in `finally`) stops a cache stampede; waiters poll the cache briefly then return 429 `busy`.
- Generated with `generate_cache_key`-style hashing (`core/cache_utils.py:45`) and a `view:dynrep:` prefix so `invalidate_cache('view:dynrep:*')` (`cache_utils.py:276`) works with django-redis `delete_pattern`.

### 10.1 Invalidation and the R-03 gap
R-03 (01): the classic pivot cache `view:item_pivot*` is invalidated only by import-item, export-item, import-item M2M and ItemName signals (`core/cache_signals.py:82,105,120,277`); BOE `RowDetails`, `AllotmentItems`, `LicenseItemPlan`, trade lines, `SionPlanningRule` do not invalidate it, so the classic pivot can be stale up to 300 s after the most frequent writes. The dynamic layer must not inherit this silently. Design (all parameterised by **OD-02 "R-03 fix"**):

| Strategy | What | Pros | Cons |
|---|---|---|---|
| S0 inherit | invalidate `view:dynrep:*` wherever `view:item_pivot*` is invalidated | zero extra signals | inherits the staleness; dynamic results can be older than truth |
| S1 data-version counter (**recommended default for dynrep**) | cache key includes `data_version` = the current value of the `dynrep:dv` token (seeded with `cache.add` if missing); ONE new signal handler module (no edit to existing handlers) on post_save/post_delete (and m2m_changed) for `RowDetails, AllotmentItems, BillOfEntryModel, LicenseItemPlan, SionPlanningRule, LicenseTradeLine, LicenseTrade, LicenseDetailsModel, LicenseImportItemsModel, LicenseExportItemModel, ItemNameModel, core.PurchaseStatus` and the classification/mapping tables (the `SionPlanning*` family: `SionPlanningUnitValueRow, SionPlanningPercentageRow, SionInputAliasConfig, SionPlanningProfile, SionPlanningAction, SionPlanningOutputMapping`, plus the HSN/SION mapping models; exact list fixed by the inventory test below) bumps `dynrep:dv`. The counter is a random TOKEN, not an integer: seed with `cache.add('dynrep:dv', uuid4().hex)`, bump with `cache.set('dynrep:dv', uuid4().hex)` inside `transaction.on_commit` (never in post_save directly, else a concurrent run caches pre-commit data under the new version). `cache.incr` is NOT used (raises on a missing key; an evicted/restarted counter reset to 0 would resurrect old entries; a fresh random token cannot) | covers every R-03 writer; O(1) per write; no pattern scan; stale keys expire by TTL | extra signal module (new file in `apps/reporting`, registered in `AppConfig.ready`, **not** editing `core/cache_signals.py`); bulk `update()`/`bulk_create` bypass signals. Known bulk writers: `license/signals.py:220-328` (`condition_pool` refresh writes `LicenseImportItemsModel`, `LicenseFlags`, `LicenseBalance` via `.filter().update()`) and `:597` (`LicenseDetailsModel.filter(exporter=...).update`). A **bulk-writer inventory test** (grep-based over `backend/apps/**` for `.update(`/`bulk_create`/`bulk_update` on registered models) fails when a writer is neither covered by a signal nor calls `bump_data_version()` explicitly |
| S2 pattern-delete | add `view:dynrep:*` to `patterns_map` entries in `core/cache_signals.py:327` | consistent with repo | edits a shared file; patterns scan; still misses non-signal writes |
| S3 short TTL only (e.g. 30 s) | no invalidation | trivial | stale window, heavier load |

Decision made: S1 for dynrep (self-contained, no edit to shared files), plus `bulk` writers (management commands such as replan/`recompute`) call `bump_data_version()` explicitly - listed in the follow-ups. The classic pivot's own R-03 gap is **not** fixed by this work (that is an edit to `core/cache_signals.py`, a shared module, owner call): **OPEN DECISION OD-02** (fix classic R-03 too: yes/no; if yes S2 additions on the classic keys are a separate small PR). The parity test (s15) disables both caches or runs on a fresh cache to avoid comparing a stale classic payload to a fresh dynamic one, and has a dedicated test "BOE debit created -> dynamic result changes immediately; classic may not" documenting the difference.
Also bypass: `?refresh=true` (admin/builder only) skips and refills the cache; `disable_cache_invalidation` (`cache_signals.py:387` context) respected by the S1 handler so bulk imports do not thrash.

---------------------------------------------------------------------------
## 11. Limits, timeouts, pagination

| Limit | Default | Setting | Behaviour on breach |
|---|---|---|---|
| raw licences per run | 5,000 | `REPORTING_MAX_LICENCES` | 422 `result_too_large` (tell user to narrow `params`) |
| projected rows | 100,000 | `REPORTING_MAX_ROWS` | 422 |
| output columns | 200 | | 400 (V2) |
| page size | 50, max 200 | reuse `StandardPagination.max_page_size=200` (`core/pagination.py:22-30`) | clamp |
| sync run wall time | 30 s soft, 120 s hard | `REPORTING_RUN_TIMEOUT_S`=30; gunicorn `--timeout 120` (no gunicorn timeout was found in the repo: set and verify against the real unit file in Phase 3); nginx `location /api/reports/dynamic/` `proxy_read_timeout 130s` (repo confs set 300s globally) | soft limit checked between pipeline stages (cooperative; the protected build is not interruptible); breach -> 422 `timeout`, logged. GATE-S4: the adapter runs in `transaction.atomic()` with `SET TRANSACTION READ ONLY` and `SET LOCAL statement_timeout` = `REPORTING_STATEMENT_TIMEOUT_MS` 15,000. That is PER STATEMENT and `ItemPivotService.build` issues many statements, so the TOTAL is bounded only by the 120 s gunicorn kill, and the (read-only) transaction is held that long: accepted, stated. Single-flight lock per raw-params hash (s10). Licence bounds: `REPORTING_SYNC_MAX_LICENCES` = 1,000 for a sync run, hard `REPORTING_MAX_LICENCES` = 5,000 (see first row); above 1,000 the result is 422 `result_too_large` ("narrow `params`"); running 1,000-5,000 licences asynchronously is OPEN DECISION OD-20, default NOT in v1. A run with NO narrowing `params` is refused unless the last known licence count for those params (stored beside the raw envelope, else `ReportExecutionLog.row_count`) is <= 1,000, and an UNKNOWN count is refused (fail closed); to avoid a chicken-and-egg first run the adapter first issues a cheap `COUNT` pre-query over the licence set selected by `params` (same filters the service applies, read-only, inside the statement timeout) and stores it, so a first run with a modest result is not refused and only a count above 1,000 is. **Redis fail closed:** the single-flight lock (`cache.add`), the `dynrep:run:{user}` counter and the `data_version` token live in Redis (`settings.py:390`); if the cache backend raises, run/preview/export return 503 `service_unavailable` and execute nothing (never unlocked or uncounted). DRF throttles also use the cache and would raise BEFORE the view, so the dynrep exception handler maps the cache `ConnectionError` to 503 (never a 500) ahead of the throttle classes (`settings.py:389-395` sets no `IGNORE_EXCEPTIONS`) |
| sync export | 5,000 rows (was 20,000; xlsx memory, GATE-S10) | `REPORTING_SYNC_EXPORT_ROWS` | above this: 202 + Celery task tracked in `CeleryTaskTracker` (`core/models.py:775`); the async task uses the streaming exporter |
| concurrency | 2 running per user | counter/lock `dynrep:run:{user}` with TTL (>= hard timeout), acquired before the run and released in `finally`; a crashed worker is bounded by the TTL | 429 `too_many_running` |
| cells / in-list / body | 2,000,000 cells; `in` list 500; body 64 KB | `REPORTING_MAX_CELLS`, `REPORTING_MAX_IN_LIST` | 422 `result_too_large` / 400 / 413 (V14) |
| rate | `report_run` 300/hour (saved-report runs, dashboard viewers); `report_preview` 1,800/hour (builder preview, `formulas/validate` row 14, `POST inspect/` row 25 and `?explain` dry runs; client debounce 1,500 ms plus skip-if-unchanged = at most 40 requests/min while typing, about 45 minutes of continuous editing per hour; at the first draft's 600 ms debounce the worst case is 100/min = 6,000/h and aborted requests still count server-side); `report_publish` 30/hour (publish, unarchive and restore = 09 rows 10, 11, 12-unarchive; archive stays on `user`; same figure as `strict`, own scope so it does not share a budget with runs); exports reuse `export` 100/hour (`settings.py:317`); burst 180/min and user 3,000/h stay in force (preview, `formulas/validate` and `POST inspect/` also spend the shared `user` 3,000/h budget; raising `user` or excluding dynrep preview from it is a Phase 3 tuning item, no default changed here) | ADD all new scopes to `DEFAULT_THROTTLE_RATES` (`settings.py:299-318`; DRF raises ImproperlyConfigured for a scope with no rate). A view-level `throttle_classes` REPLACES `DEFAULT_THROTTLE_CLASSES`, so every dynrep view lists `[BurstRateThrottle, UserRateThrottle, <scope throttle>]` | 429 + `Retry-After` (body also carries `retry_after_s`, 09 s4) |

Pagination: response envelope identical to `StandardPagination.get_paginated_response` (`count, next, previous, page_size, total_pages, current_page, results`) so existing frontend list helpers work; plus `meta` (s12). Totals/subtotals always cover the full filtered set; each page repeats `totals`. Pivot mode paginates by `rows` (row-dimension groups), never splits a group.
**Alternative (pagination):** (a) cursor pagination - rejected, sorts are on computed fields and the table is cached whole; (b) `LimitOffset` - fine but the repo standard for lists is page-number; (c) page-number over the cached table (chosen). Timeouts: (a) Celery for everything - rejected, adds latency to the common small run; (b) sync with caps + async above export threshold (chosen).

---------------------------------------------------------------------------
## 12. Execution log, audit, query inspector

**ReportExecutionLog** (append-only, one row per run/preview/export, written in the request's own `try/finally` via a short `transaction.on_commit`-independent insert so a failed run still logs): `version_id` (null for ad-hoc preview, with `config_sha256`), `user`, `task_id` (nullable, indexed: owner key of an async export, below), `status` (`ok|error|timeout|too_large|cache_hit_ok`), `fmt`, `duration_ms`, `engine_ms`, `projection_ms`, `row_count`, `cache_hit`, `filters_sha256` (hash only, not raw filter values, privacy), `registry_hash`, `data_version`, `error` (exception CLASS NAME + sanitized, length-capped message; never raw service exception text, which can contain ids/party names; the response carries a correlation id, never `str(e)`, GATE-S3c). Retention 90 days via Celery prune command (02 s9). A DB failure writing the log is swallowed with `logger.exception` (never breaks the report).

**ReportAuditLog** (definition lifecycle; append-only at application level and tamper-EVIDENT at DB level, GATE-S6: model `save()` raises on an existing pk and `delete()`/queryset `update`/`delete` raise; Postgres `BEFORE UPDATE OR DELETE` row trigger PLUS a statement-level `BEFORE TRUNCATE` trigger (a row trigger does not fire on TRUNCATE), both created by `RunSQL` in the migration with a `reverse_sql` that drops them (precedent `license/migrations/0006`). There is NO `REVOKE`: the deployment has ONE DB user that runs the app, runs migrations and owns the tables (`settings.py:201-210`), so a REVOKE is a self-defeating no-op. The `actor`/`approver` FKs use `on_delete=DO_NOTHING` (never SET_NULL/CASCADE, whose UPDATE/DELETE on user removal the trigger would block; users are soft-deleted) and the row snapshots `actor_username`/`approver_username`. Test DB `flush` issues TRUNCATE, so the TRUNCATE trigger passes only when `current_setting('dynrep.allow_truncate', true) = 'on'`, set by the test runner; audit tests use `TestCase` (rollback). Honest claim: tamper-EVIDENT against application-level actors and ordinary SQL sessions, NOT tamper-proof against the DB owner, who can drop the triggers; an optional `prev_hash`/`row_hash` chain column would make removal detectable (follow-up, off by default); written in the SAME `transaction.atomic()` as the change so no change exists without its audit row; retention pruning applies to `ReportExecutionLog` only, never to the audit table; PUBLISH/RESTORE/UNARCHIVE rows record `actor` AND `approver` (s13)): `action` in `CREATE, UPDATE_DRAFT, PUBLISH, ARCHIVE, UNARCHIVE, RESTORE, SHARE, DELETE, FORMULA_TEST`, `from_version`, `to_version`, `detail` JSON diff (structural diff of config keys, not values of filters containing party names beyond the config itself), `actor`. View/download events keep going to `ActivityLog` via the existing middleware (`core/middleware.py:59-76`) - `GET` => `VIEW`, export URL => `DOWNLOAD`; dynamic run is POST so add `reports/dynamic` to the middleware's module classification **only if** owner wants run events in ActivityLog; otherwise ExecutionLog is the run record (OD-15, default: ExecutionLog only).

**Query inspector** (`GET .../definitions/{id}/inspect/?version=` and `POST .../inspect/`): read-only, `DynamicReportBuilderOnlyPermission` (`REPORT_BUILDER`/`REPORT_ADMIN`, row 19); `POST inspect/` (row 25) uses BUILD and scope `report_preview`, as does `?explain` (both do a dry run). Returns: resolved engine+source, mandatory predicates, params passed to the protected call (as the adapter would pass them), field list with `protected`/`known_issues`/`status`, enrichers and their query shape (model + filter keys + group key, **no literal values, no SQL text with parameters**), pipeline stages in order, `registry_hash`, cache key components (not the key itself), estimated cost class (`light|heavy` from source/engine), and, when `explain=true` and `settings.DEBUG`/superuser only, the query COUNT from a dry run (`CaptureQueriesContext`) not the SQL. `license_numbers` is NOT in the adapter whitelist (it "overrides all other filters", view:591): exposing it is an OPEN DECISION (OD-16), default not exposed, enforced by a test that the adapter rejects any param outside the whitelist. Redaction (GATE-S8) is applied in the response SERIALIZER, not the permission class (superuser bypasses `BaseRolePermission`): for EVERY role including superuser there is no raw SQL, no EXPLAIN output, no params values, no cache keys, no stack traces, no settings; party names/emails/literal ids (including `company_ids`) are masked unless the caller is the definition's owner or `REPORT_ADMIN` (superuser is treated as REPORT_ADMIN for that masking only); the SAME masking rule applies to `config.params` in `GET definitions/{id}/` (09 row 5). For a caller who is not `REPORT_ADMIN` the inspector also omits ORM model names, enricher filter keys, the `generate_report` callable name, `registry_hash`, `estimated_cost` and `limits`. `explain=true` returns a query COUNT only. Inspector, versions, executions, audit and export-tasks all resolve through the definition visibility queryset (`get_queryset`, 404 on miss, `?version=N` on a non-visible definition is 404); execution rows for BUILD are filtered to own rows in `get_queryset`, not in the serializer (GATE-S5). Never executes writes.

**Export files and download (owner-bound, second pass).** `CeleryTaskTracker` has no user column (`core/models.py:775-806`) and adding one would ALTER an existing table (02 s9 forbids that), so the owner is stored in dynrep's own `ReportExecutionLog` (`task_id`, `user`). The async task writes the file to private storage at `dynrep_exports/<uuid4>/<random>.xlsx` (128-bit random directory; never derived from names or ids; NOT under `exports/`, because `ProtectedMediaView` gates `exports/` by licence roles, so a REPORT_VIEWER-only caller could not fetch their own file while any licence-role user could fetch another's if the name were guessable, and an unknown prefix is open to any authenticated user, `core/views/media.py` ~100-108). The file is served ONLY by `GET export-tasks/{task_id}/download/` (09 row 26), which checks `ReportExecutionLog.user == request.user` (404 otherwise), re-checks RUN and the export gate, and streams the file; `download_url` is that same-origin relative path. Files are deleted after `REPORTING_EXPORT_TTL_HOURS` (24) by the prune task; a missing file is 404. Defence in depth: exports are stored OUTSIDE `MEDIA_ROOT` (a private `REPORTING_EXPORT_ROOT`), or, if kept under it, `core/views/media.py` `_required_read_roles` gets a `dynrep_exports/` deny entry returning `[]` (non-superusers 404) and nginx `/protected-media/` is confirmed internal-only. The status endpoint (09 row 18) reads only `status`/`progress` from `CeleryTaskTracker`, never `args`/`kwargs`/`result`/`traceback`. Both export-task endpoints use the header-only JWT class: `core/authentication.py` accepts a query-param token on GET paths containing `export`, so without this a token could sit in a URL.

---------------------------------------------------------------------------
## 13. Versioning, optimistic locking, lifecycle

Builds on 02 s7. State machine on `ReportDefinition.status` (new column vs 02's ER; add `status` to `ReportDefinition`) and `ReportVersion.state`:

```mermaid
stateDiagram-v2
  [*] --> draft: create
  draft --> draft: save (row_version+1, new immutable version row)
  draft --> published: publish (test gate passes)
  published --> draft: save creates a NEW draft head (version_no max+1); published pointer unchanged until publish
  published --> archived: archive
  archived --> published: unarchive (re-runs test gate)
  archived --> [*]: soft delete
```
- Versions are immutable rows (`config`, `config_sha256`, `registry_hash`, `schema_version`, `state` set once at insert: `draft` or `published`; "archived" is a property of the **definition**, not rewritten on versions). Publishing (stated once, 09 s3.8 conforms) = inside one `transaction.atomic()` with CAS on `row_version`: insert a NEW version row `state=published`, `version_no = max+1` (draft v5 tested -> published row v6), whose `config_sha256` equals the tested draft's (enforced, request carries the tested hash), then move `ReportDefinition.published_version_id`. Publish, restore and unarchive each use the same CAS and one-transaction rule. **Approver rule (ONE definition, GATE-S7, second pass).** It applies to (a) publish and unarchive of a definition whose visibility is wider than `PRIVATE` (`ROLE:*`, `ALL_REPORT_VIEWERS`) and (b) any `PATCH` that WIDENS `visibility` (PRIVATE < `ROLE:*` < `ALL_REPORT_VIEWERS`, or a switch to a different ROLE) on a definition that has a published version; on an unpublished definition a widening is stored but nobody else can see it until publish, where (a) applies; narrowing is free. Without (b) a builder could publish PRIVATE and then PATCH it to `ALL_REPORT_VIEWERS` with no approval. A qualified approver holds `REPORT_ADMIN`, is NOT the `owner`, and is NOT `created_by` of ANY version created since the last published version (all versions if never published); the earlier "not the author" test (owner only) let an admin who edited someone else's draft approve their own edit. For case (b) there is NO pending state (09 s8.2 stays DEFERRED): the widening PATCH is accepted and stored ONLY when the CALLER is itself a qualified approver (an earlier wording also excluded "the author of the pending change", which in a single PATCH is the caller and made widening impossible). An owner/editor PATCH that widens a published definition is 403 `approval_required` and nothing is saved; a qualified admin changes the visibility with a normal PATCH. Required tests: owner PATCH widen = 403; qualified admin PATCH widen = 200; admin who edited the draft = 403; superuser who edited = 403. The rule is checked in the service layer BEFORE the CAS and BINDS SUPERUSERS (the superuser bypass covers role checks only). Failure -> 403 `approval_required`. `actor` and `approver` are recorded in `ReportAuditLog` (the visibility PATCH logs `SHARE`). Residual risk, accepted and documented: one person holding two accounts cannot be detected by design; only the audit trail (usernames, timestamps) and account-provisioning controls mitigate it. Whether a sole REPORT_ADMIN may self-approve is OPEN DECISION OD-17 (default NO). `slug` is unique PER OWNER (`unique(owner, slug)`; a `?slug=` lookup by ADMIN/RUN callers may match several owners, so results are ordered `(owner_id, id)` and `owner=` may be added; 09 s3.4), so a 409 `state_conflict` on create reveals only the caller's own definitions. Runs by non-authors always use `published_version_id`; the author's preview may use the draft head.
- **Optimistic lock:** `If-Match: "<row_version>"` header or `row_version` body field; compare-and-swap UPDATE (`filter(id, row_version).update(row_version=F+1)`) in `transaction.atomic()`; 0 rows -> **409** `{"error":"conflict","current_row_version":N,"current_version_no":M}` (reuses the repo's 409 + `{"error": ...}` shape, `sion_planning_rule.py:657`). Missing `If-Match`/`row_version` on update -> **400** `row_version_required` (repo has no 428 precedent). Authorization (visibility 404, author/ADMIN 403, approver rule 403) is evaluated BEFORE the CAS, so a caller who may not write never receives `current_row_version`/`current_version_no`; DELETE also accepts `?row_version=<n>` (09 s4).
- **Restore** = `POST .../versions/{n}/restore` creates a NEW draft version copying the target config (never mutates history), audit `RESTORE`, requires `row_version` too. Registry drift on restore: fields since retired -> 422 `retired_fields_on_restore` listing them, version created only if the request BODY has `allow_retired: true` (a body field, not a query param; 09 s3.7 is the authority) and then flagged `needs_migration`.
- **Read/copy rules (second pass).** RUN callers (non-owner, non-`REPORT_ADMIN`) see PUBLISHED versions only: `GET versions/`, `GET versions/{n}/` and `versions/compare/` (09 rows 8, 9, 23) return `state=published` rows for them, while draft heads and the full history go to the owner and `REPORT_ADMIN`. `compare` diffs the caller's EFFECTIVE configs (fields the caller lacks are stripped before diffing and never named). `clone` (row 22) re-runs V5 against the CLONER (a field the cloner lacks is 400 `field_forbidden`), sets `owner` = caller and `visibility` = `PRIVATE`, and copies neither `needs_migration`, `is_system`, approval/audit state nor `published_version_id` (the clone starts at draft v1).
- `version_no` assigned under `select_for_update()` on the definition row; unique `(definition, version_no)` is the DB backstop.
- Delete = soft (`is_deleted`) only; versions/logs retained; classic seeded definition cannot be deleted/archived (flag `is_system`).

**Alternative (locking):** (a) pessimistic edit lock/lease - rejected (abandoned locks, needs heartbeat); (b) last-write-wins - rejected (silent loss); (c) ETag/row_version CAS (chosen); (d) `django-concurrency` - new dependency, rejected. **Alternative (history):** mutable config + audit diffs (rejected: cannot reproduce an old export) vs immutable versions (chosen, mirrors `AllocationVersion`).

---------------------------------------------------------------------------
## 14. Open-decision parameterisation (nothing assumed)

One code object, never user config: `reporting/registry/policy.py`
```python
UNDECIDED = "UNDECIDED"
@dataclass(frozen=True)
class SemanticsPolicy:
    name: str = "default"
    p0_p1_fixes: str = UNDECIDED          # OD-01  R-01 / F-05(+F-05b) / F-01 fix status: 'baseline' | 'fixed'
    billed_handling: str = UNDECIDED      # OD-05  'as_is' | 'whole_source_only_if_unmapped' | 'exclude' (F-02/F-03/F-05b)
    credit_reversal: str = UNDECIDED      # OD-06  F-11: 'ignore_credit' | 'net_credit'
    cancelled_boe: str = UNDECIDED        # OD-06b F-11: 'include' | 'exclude' (no cancel flag exists today)
    aro_treatment: str = UNDECIDED        # OD-07  F-04: 'allotted' | 'debited'
    authoritative_balance: str = UNDECIDED  # OD-08  F-01: 'customs' | 'financial'
```
Mechanics:
1. Each `FieldSpec` lists `blocked_by=("OD-05",...)`. At registry load, a field whose blocking OD is `UNDECIDED` gets `status="blocked_open_decision"`: it appears in the registry endpoint (greyed, with the OD id), can be used in a **draft**, **cannot be published**, cannot be exported, and any formula referencing it fails publish (V11).
2. (GATE-F4, replaces "known_issues stays active") Fields that inherit a known P0/P1 defect (R-01 stale key, F-05/F-05b shared-source/billed, F-01 balance) are NOT `active` while `p0_p1_fixes` is UNDECIDED: they get `blocked_by=("OD-01",)` and cannot be published or exported, exactly like OD-05 fields (this honours 05 s0: no new calculation published until P0/P1 resolved). `p0_p1_fixes="baseline"` (reproduce known-wrong numbers) is an explicit owner choice that must still show the `known_issues` tag and `UNVERIFIED` flag; it does not auto-unblock. blocked_by lists also include the balance/summary/totals fields that depend on OD-06/06b/07 (they depend on the `boe_line` predicate and split columns), not only `boe_line` columns. Drafts and previews of blocked fields carry a non-removable `meta.unverified: true` and `meta.blocked_fields` (UI banner, also stamped into any export of a draft), so a screenshot is never mistaken for a verified number. The only exemption is the verbatim classic passthrough. Once fixed in the protected service the adapter picks the fix up automatically because it calls the service.
   **Test seam (GATE-B7):** the frozen policy is read at registry load, so tests call `build_registry(policy: SemanticsPolicy) -> Registry` (the module-level registry is `build_registry(load_policy())`); blocking is computed by this one function, including transitive blocking into `calc.*`. **Export precedence:** 403 `export_forbidden` (role/`export_roles`) is evaluated first; only a caller who may export gets 422 `field_blocked_open_decision`.
3. **Where a decision changes dynrep-owned code** (only derived `calc.*`/enrichers; never protected numbers): e.g. `calc.financial_balance_cif` exists in two variants registered under OD-08 and activated by the policy value; `calc.used_total_qty` depends on OD-05. Policy value is part of `registry_hash` => flipping a decision invalidates caches and flags saved versions `needs_migration`, never silently changing a published number.
4. Policy changes are code + deploy, audited by git; a version records `registry_hash`, so an old export states which policy produced it.

| OD | Decision pending | Parameter | Effect if X | Effect if Y |
|---|---|---|---|---|
| OD-01 | P0/P1 pivot fixes R-01 (stale `key`), F-05/F-05b (shared-source, billed), F-01 (displayed vs Financial balance) | `p0_p1_fixes`; golden fixtures tagged per defect | fix lands in protected service: parity test compares to fixed classic; defect-tagged tests flip from `xfail(strict)` to pass | not fixed: dynrep reproduces baseline; fields keep `known_issues` |
| OD-02 | fix classic cache R-03 | s10 | S2 additions to `cache_signals.py` | classic keeps 300 s staleness, dynrep S1 unaffected |
| OD-03 | feature-flag default, branch for landing | `REPORTING_ENABLED` | | |
| OD-05 | billed handling (F-02/F-03/F-05b/F-07/F-09) | `billed_handling` | `used` definitions unified | three "used" definitions stay documented |
| OD-06 | reversals / CREDIT and cancelled BOEs (F-11) | `credit_reversal`, `cancelled_boe` | `boe_line` predicate changes from DEBIT-only to net | unchanged |
| OD-07 | ARO allotted vs debited (F-04) | `aro_treatment` | split columns change | unchanged |
| OD-08 | authoritative licence balance (customs vs financial) | `authoritative_balance` | `licence.customs_balance_cif` relabelled / alt calc | as now, labelled "customs-style" |
| OD-09 | `license_balance_mv` fan-out, dead `ItemPivotAggregationService` | none (never a source) | | |
| OD-10 | dead-code removal view:794-1845 | none to dynrep; parity binds to live path only | | |
| OD-11 | user formulas in v1 | `REPORTING_USER_FORMULAS` | | |
| OD-12 | branch/integration (memory: feature/v5 only branch; current checkout is `feature/fix-to-production`) | none in design | - | - |
| OD-13..15 | roles, export-restricted fields, ActivityLog run events | s9, s12 | | |
| OD-16 | expose `license_numbers` as a dynrep param | adapter whitelist | exposed | not exposed (default) |
| OD-17 | self-approval by a sole REPORT_ADMIN; admin read of others' PRIVATE configs | approver rule s13 | allowed | not allowed (default) |
| OD-18 | totals after `having` | s5.3 step 3b | recompute over the filtered set | pre-having totals, labelled (default) |
| OD-19 | physical unit (KG...) tag per cell from `item.unit` | FieldSpec `unit` | carried and enforced | not carried; qty is "norm unit, unverified" (default) |
| OD-20 | async run for 1,000-5,000 licences | s11 | 202 + task | 422 `result_too_large` (default) |

**OD numbering (ONE scheme across 03, 04, 09).** `OD-nn` always means a row of this table. `OD-04` is RESERVED and UNUSED: no decision carries that number; numbers are never reused, so references to OD-05 and above stay stable. The frontend spec's own local decisions are renamed `04-OD-n` (04 s16) and do not share this namespace; where 04 needs a 03 decision it cites `OD-nn` from here.

---------------------------------------------------------------------------
## 15. Classic-definition golden-parity plan and feature flag

- Seed `ReportDefinition(slug="item-pivot-classic", engine="item_pivot_legacy", is_system=True)` + v1 (02 s8). `item_pivot_legacy` adapter = `generate_report(...)` passthrough, returns the envelope **verbatim** (no projection) - the classic definition is a pure passthrough, so parity is structural, then test-enforced.
- `compare_dynamic_pivot` management command (read-only) + pytest: for a matrix of param sets (default; `sion_norm` per live norm; `license_status` all/expired/expiring_soon; `min_balance` 0/200; company include/exclude; `purchase_status`; `license_numbers`), run classic view (cache cleared, `RequestFactory`/APIClient) and dynamic runner, assert `json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)`; differences printed as JSON-pointer paths. Run also against the existing fixtures of `test_a3627_item_pivot_e2e.py` and the e2e allotment->pivot flow (`allotment/tests/test_e2e_allotment_to_item_report.py`).
- **Projection parity** (non-classic definitions): "identity config" (all registry fields, no filter/sort) must reproduce, per licence x column, every cell field of the raw envelope (Decimal-equal) and per-licence/group totals; sum of projected `cell.*` additive fields by group equals the envelope `totals.items` (guards fan-out in the projection).
- **Classic parity validates projection fidelity only** (the classic definition is a verbatim passthrough; proving it equal to itself proves nothing about the engine). Engine correctness is proven by the hand-worked F1-F11 expectations from 05 as engine tests covering pivot JSON, grouped aggregates, item summary and Excel, with invariants (a)-(c), the F8 INR-leak check and the F11 rounding check, plus "grouped total == classic `totals.items`" (GATE-F5). Identity-config parity is extended to grouped/pivoted aggregates, the item-summary projection, Excel export and licence rows, not only per-cell fields and `totals.items`.
- Reconciliation anchors from 05 s4 are encoded as tests tagged by OD/defect (a)(b)(c); they are expected to fail pre-fix; mark `xfail(strict=True, reason="R-01/F-01 OD-01")` so a fix flips them visibly. They test the protected service, not the new code.
- **Feature flag:** `REPORTING_ENABLED` (settings bool, default False; env-driven like other flags). Off => `apps.reporting.urls` not included (one line in root `urls.py` is conditional) or all views return 404 via `_api_404`-style; no existing route changes. Flip order: flag on in staging -> parity command green on production copy (owner-run) -> flag on. UI switch (classic page -> dynamic) is a separate owner-approved frontend step.

---------------------------------------------------------------------------
## 16. Test coverage plan (to be written in Phase 3-4; none written now)

| Area | Tests |
|---|---|
| Serializer | every V1-V12 rule: accepts valid, rejects each violation with the exact error path; fuzz sizes |
| Registry | static checks (s4.3); every field has path resolving on a real envelope fixture; no source references `license_balance_mv` / `ItemPivotAggregationService`; `registry_hash` stable and changes on edit; mandatory predicates present |
| Formula | parser golden (each grammar production), precedence, unary, Decimal exactness (`0.1+0.2==0.3`), round half-up, div-zero cell, `safe_div`, null propagation/3VL, cycle detection, topo order, unit mismatch, injection fuzz (`__import__`, attribute access, `1e3`, unicode digits, 10k-char input, deep nesting) -> all rejected; hypothesis-style property: evaluator == reference Decimal |
| Projection/pipeline | identity config parity; filter ops per type; sort stability and null policy; pivot totals == sum of cells; page totals cover the full set; non-additive sum rejected |
| Parity | s15 matrix, classic passthrough byte-equal, flag-off 404 |
| Versioning | CAS success/409, concurrent saves (two threads/`TransactionTestCase`), version_no uniqueness, immutability (update raises), restore creates new version, publish test-gate failure, archived cannot run for non-admin |
| Permissions | endpoint x role matrix (all `ReportPermission` roles, no role, superuser), visibility 404 not 403, forbidden field at save 400 vs at run omitted + meta, export gate, throttle 429 |
| Cache | key components change with version/registry/params/omitted fields; two scopes never share; S1: BOE/Allotment/Plan/Trade/Rule/Mapping write bumps data_version and next run recomputes; `disable_cache_invalidation` respected; classic stale documented |
| Limits | licence/row caps 422, page-size clamp, concurrency 429, export > threshold -> 202 task |
| Logging/audit | log written on ok/error/timeout, hash-only filters, DB-failure swallowed, retention command; audit rows transactional with the change; inspector redaction and read-only (no writes asserted via `CaptureQueriesContext`) |
| Gate additions | V13 re-validation on run/preview/export/restore after a registry change, retired field and role change; effective-config used identically by preview/export/inspector/cache; adapter rejects params outside whitelist (`license_numbers`); adapter exceptions -> correlation id, never `str(e)`; endpoint enforces RUN itself; every mutating endpoint with a REPORT_VIEWER token -> 403; IDOR (versions/executions/audit/export-tasks/inspect/`?version=N` -> 404); audit save/delete raise, trigger present, same-transaction, sanitized error; inspector redaction for superuser; cell/in-list/body/depth/Emax caps; Excel `=+-@` prefixing and sheet_name sanitizing; raw-cache never served unprojected; data_version in raw key, token bump on_commit, evicted counter cannot resurrect; bulk-writer inventory; grammar (identifier/dotted keys/reserved words, `if`, `as_unit`, `%`, 0/0 -> div_zero, error propagation, min/max null); grain/unit/currency violations; reserved names; `build_registry(policy)` transitive blocking; 403-before-422 export precedence; p0_p1 UNDECIDED blocks publish of F-05/R-01 fields; publish CAS + sha256 TOCTOU; wider-than-PRIVATE publish needs second REPORT_ADMIN |
| Query budget | `assertNumQueries` upper bound independent of row count (2 fixture sizes) |
| Second-pass additions | aggregation predicate table (accept/reject per field x group-by, incl. `SUM(cell.balance_cif)` by licence alone = `grain_violation`); unit algebra table (`qty*2`, `cif/qty`=price, `qty*qty` rejected, `abs/floor/ceil/coalesce/if/pct`); `''` string escape; `x/0` -> `div_zero` (DivisionByZero trap); test `expect` error object; default dp per unit; `having` scope and pre-having totals; approver rule (visibility-widening PATCH, editor differs, superuser bound, 403 before CAS); owner-bound export download (other user's `task_id` -> 404, header-only JWT on `export-tasks/`); builder token on rows 19/20 (own rows) and 21/24 (403); versions/compare published-only for RUN; clone re-V5 + PRIVATE; slug oracle; Redis down -> 503; throttle scopes present in settings and default classes re-listed; bounded-read 413 with a chunked body; text cells via `write_string` (no literal apostrophe); numeric cells quantized at dp; audit trigger + TRUNCATE guard + user-removal does not raise |
| Migration | `makemigrations --check --dry-run`, `sqlmigrate reporting 0001` contains only CREATE TABLE/INDEX plus the audit-table trigger function/triggers (owner-run apply; flagged DDL) |

### 16.1 F1-F11 mapping (05 s4 fixtures) and fixture gaps
| Fixture | Disposition | Defect / OD |
|---|---|---|
| F1, F2, F4, F4b, F6a, F6b, F10 | engine tests that PASS on the baseline service (hand value == service) | none |
| F3 | `xfail(strict)` | F-04 (ARO in allotted) |
| F3b | `xfail(strict)` | F-04 (no `BOEAllotmentAllocation` partial netting: A2 30/120 vs pivot 50/200; NOT F-03/F-02, which 05 s4 defines as billed rules) |
| F5 | `xfail(strict)` | F-03/F-02 (billed 60+40) |
| F6d | `xfail(strict)` | F-01 (licence balance ignores previous-owner use) |
| F9 | `xfail(strict)` | F-05/F-10 (fallback usage, same-category merge) |
| F6c | pending (skip with reason) | OD-06 |
| F7 | pass; expected `unit_price` is `"0.00"` (qty > 0, balance 0), None only when qty <= 0 | svc:46-50 |
| F8 | pass, trivially true: the service never reads `cif_inr` (05 row 2); kept as a leak guard | - |
| F9b | pass-baseline guard ("no double count"); becomes `xfail` if a double count is found | - |
| F11 | compares the exact sum to the rounded-bucket sum; sub-cent difference documented | - |
Strict-xfail rule: an `xfail(strict)` test asserts ONLY the diverging figures, else it XPASSes and fails the suite: F3 = the Allotted/Debited split (hand 150/600 allotted + 20/80 debited vs pivot 170/680); the balance qty 830 equals the pivot (1000-170) and is NOT asserted; F6d = the licence balance only (hand 8,800.00 vs pivot 10,000.00); the item-level debit equals the pivot and is NOT asserted. Hand values for the added fixtures are in 05 s6.
Missing fixtures to add: a percentage-plan (`SPLIT_BY_PERCENT`) fixture; a merge fixture for F-07 (`_merge_plan_cell` drops billed/cap); per-item totals vs grouped sums (`totals.items` vs group-by `cell.key` across licences; F10 covers licence totals only); `having`/filter ordering; Excel rounding (quantized cell, total vs sum of cells); top-level `items[]` (includes billed) vs `project_item_summary` (omits billed). Hand-worked values run through the engine test the protected service, so engine-owned behaviour (aggregation predicate, formula Decimal math, `having`, unit algebra) needs ENGINE-ONLY fixtures independent of the service. The three traced configs are encoded as tests: `SUM(cell.balance_cif)` by licence alone -> `grain_violation` (F1: cell sum 2,800.00 vs licence balance 8,800.00); AVG of unit price -> 400 (F2: naive 8.00 vs weighted 6.88); `pct(cell.debited_qty, cell.allotted_qty)` is engine-valid but blocked while its inputs are blocked.

Risks: post-compute filtering gives no cost pushdown; `generate_report` is invoked off-request (guarded by parity test); S1 bulk-write blind spot; row_version header contract new to the frontend; user formulas expand attack surface (flag-gated, fuzz-tested); all OD-gated fields unusable in published reports until decided.

---------------------------------------------------------------------------
## 17. Gate conditions applied (Phase 2 gate reviews: security, financial, backend)

Status: DOCS ONLY. Each Phase-2 gate review (`gate-review-security.md` S1-S13, `gate-review-financial.md` F1-F7, `gate-review-backend.md` B1-B8) was checked against the cited source lines before editing (verified: `generate_report` takes plain args, view:638-792; classic 500s return `str(e)`, view:610,632; `license_numbers` "overrides all other filters", view:591; bulk `.update()` in `license/signals.py:220-328,597`; throttle rates `settings.py:310-317`; `DATA_UPLOAD_MAX_MEMORY_SIZE` is not set in settings, so the 64 KB body check must be explicit in the view). In-place edits are tagged `GATE-<id>` above; where an in-place edit and this section ever differ, THIS section and 09 win. Nothing below resolves an owner decision; new OPEN DECISIONS are OD-16 and OD-17.

### 17.1 Security conditions
| # | Applied where |
|---|---|
| S1 re-validate stored config every run/preview/export/restore | V13 (s2.1) |
| S2 one effective per-caller config; delete 02 scope-less cache key | s9 layer 3; s10 scope; 02 s7 key line replaced by a pointer to s10 |
| S3 adapter enforces RUN itself; correlation id; `license_numbers` | s12 + s9: the endpoint checks `DynamicReportRunPermission` itself before calling `generate_report` (view object runs outside DRF dispatch, so the view-level permission never fires); adapter wraps exceptions (500 `internal_error` + correlation id, log stack server-side, never `str(e)`); param whitelist test; `license_numbers` exposure = OPEN DECISION OD-16 (default off) |
| S4 statement_timeout, single-flight, TTL'd lock in finally | s11, s10 |
| S5 IDOR via `get_queryset` 404 | s12; 09 s1.3 |
| S6 append-only audit | s12 (model overrides, row + TRUNCATE triggers, no REVOKE, same transaction, sanitized error text); 02 s14 |
| S7 publish/restore/unarchive approver | s13 (REPORT_ADMIN + actor != approver for visibility wider than PRIVATE; OD-17 self-publish) |
| S8 inspector redaction in serializer | s12 |
| S9 caps | V14, s8.1 (depth while descending, char count before tokenising), s8.2 (Emax/Emin), s11 |
| S10 throttles / export threshold | s11 (`report_preview` 1,800/h with 1,500 ms debounce; sync export 5,000 or streaming) |
| S11 CAS on publish/restore; sha256 = tested draft | s8.4, s13; 09 s3.8 |
| S12 Excel injection, sheet_name | Export rule below; 09 s3.14 |
| S13 raw cache only via projection | s10 + test |

Export rule (S12): every exported TEXT cell (labels, renamed headers, string values) is written with the xlsx writer's `write_string` (never `write()`, which interprets a leading `=` as a formula), so an `=`/`+`/`-`/`@`-leading text is stored as a string and NO `'` prefix is added (a prefix would show as a literal apostrophe); a prefix is only needed if a CSV export is ever added; `sheet_name` is stripped of `[]:*?/\`, truncated to 31 chars, de-duplicated, never empty. Labels/rename/sheet_name are rendered as text in the UI (no `dangerouslySetInnerHTML`). UI role hiding is convenience only: each mutating endpoint has a server test with a REPORT_VIEWER token (403).

### 17.2 Financial conditions
| # | Applied where |
|---|---|
| F1 `grain` + `summable_over` replace `additive`; remove `first` | s3.2 FieldSpec + aggregation rule, s2 aggregation sentence, s4.3(iv), s5.2, V7 |
| F2 `currency` + `unit`; forbid mixing; no INR measure | s3.2, s8.2 |
| F3 reserved `used`/`balance`/`available`; util_pct example removed | s3.3, s2 example (`plan_cif_per_qty`), 09 examples; group ratios from sums (s8.2) |
| F4 default-deny + UNVERIFIED + blocked_by incl. OD-06/07 summary fields | s3.2, s14 item 2 |
| F5 F1-F11 hand-worked engine tests; classic parity = projection only | s15, s16 |
| F6 export rounding at presentation only; numeric Excel cells; no `#DIV/0` text in numeric columns | s5.3 step 6 + export rule: numeric columns write Decimal as numeric cells with `number_format`; an error cell is written EMPTY with a cell comment/adjacent status column (`div_zero`), never text in a numeric column, and is NOT skipped in totals: an aggregate containing an error is itself an error cell (empty + status, s8.2); numeric precision rules in s5.3 step 6; 09 s3.14 |
| F7 pre_filters vs row filters; `having` scope/totals (s5.3 3b, OD-18); rename Customs-style field | s2, s5.3; `licence.customs_balance_cif` (this doc, 09) |

### 17.3 Backend conditions
| # | Applied where |
|---|---|
| B1 data_version in raw key | s10 |
| B2 counter token + on_commit | s10 S1 |
| B3 model list + bulk-writer inventory | s10 S1 |
| B4 03/09/04 mismatches: 09 is the authority | 09 s8; 04 to be rewritten by its owner against 09 s8 (not edited here) |
| B5 contradictions: V10 timing, `allow_retired`, publish numbering | V10 (every save: 422), s13 (body field; publish stated once) |
| B6 grammar | s8.1-8.3 |
| B7 `build_registry(policy)`, transitive blocking, 403 vs 422, p0_p1 blocks publish | s14 |
| B8 governance gaps | 17.4 |

### 17.4 Governance coverage (superuser directive items A-E and reviewer gaps)
The directive text A-E was not located by the reviewers nor in `docs/dynamic-pivot/` or the repo docs. The rows below use the five labels given with the gate task (A field management, B report management, C query management, D calculation management, E governance). CONFIRM the mapping to the owner's wording before Phase 3.

| Item | Capability | Status | Where / reason |
|---|---|---|---|
| A field mgmt | field registry (code), status `active/blocked_open_decision/deprecated`, registry endpoints | DESIGNED | 03 s3.2, 09 s3.1-3.2 |
| A | field deprecation lifecycle: `deprecated` + `sunset_registry_version` + `replaced_by` in FieldSpec; runs of versions using it return `meta.deprecations`; saving a NEW version with it warns; after sunset the field becomes retired (400 `field_retired`, `needs_migration`) | DESIGNED (code-side) | registry is code, changes are PRs |
| A | admin endpoint / UI to deprecate or migrate fields, "which reports use field X" (needs config GIN index, 02 s5) | DEFERRED | reason: registry is code by design (02 s3) so there is no runtime edit path; usage lookup needs a GIN index and a migration tool: owner decision |
| B report mgmt | CRUD, versions, restore, publish, archive, clone, compare, soft delete | DESIGNED | 03 s13, 09 s2 (+ clone, compare added) |
| B | admin list of all definitions (`admin/definitions/`) | DESIGNED, REPORT_ADMIN/superuser only, metadata only | OD-17b: may admins read others' PRIVATE config? default no |
| B | approval workflow (`draft -> pending_approval -> published`, submit/approve/reject endpoints) | DEFERRED | reason: extra state + UI + notifications; v1 closes the self-approval hole with the second-user publish rule (s13) and actor/approver audit. Owner to decide if the full workflow is wanted |
| B | per-definition export grants | DEFERRED | reason: field-level `export_roles` (OD-14) exist; a per-report grant needs the optional `ReportShare` table (02 s3), not approved |
| C query mgmt | query inspector (live, redacted), execution log, limits, throttles | DESIGNED | s11, s12 |
| C | saved execution-plan artefact (immutable plan stored per version/run) | DEFERRED | reason: inspector is live-only by design; a stored plan would need a new table/column; the execution log already stores `registry_hash`, `data_version`, `filters_sha256` |
| D calculation mgmt | built-in `calc.*`, user formulas behind OD-11, publish test gate, validate endpoint | DESIGNED | s8, 09 s3.11 |
| D | cross-licence totals for licence-grain fields | DEFERRED | reason: needs a distinct-per-licence aggregate not defined in v1 (s3.2) |
| E governance | RBAC roles, visibility, audit, approver recording, retention | DESIGNED | s9, s12, s13 |
| E | superuser override of other users' definitions (edit/unarchive) | DESIGNED as REPORT_ADMIN/superuser with the same approver rule and audit | s13 |
| A-E | anything in the owner directive not listed above | NOT VERIFIED | directive text not found: owner to confirm |

---------------------------------------------------------------------------
## 18. Second-pass conditions applied (gate-review-2: backend, security, financial)

DOCS ONLY. Each claim was checked against the body text and cited source lines before editing (`settings.py:201-210, 299-318, 390, 450-482, 570`; `accounts/permissions.py:19-23, 36-49`; `core/models.py:775-806`; `core/views/media.py` ~100-108; `item_pivot_service.py` svc:32-50, 259-260, 323-375, 540-560, 589, 802). No OPEN DECISION is resolved; new ones are OD-18 (totals after `having`), OD-19 (physical unit tag), OD-20 (async run above the sync licence cap), each with a safe default (s14). Where an in-place edit and this section differ, this section and 09 win.

| Gate item | Applied where |
|---|---|
| Backend C1/C2: samples show blocked fields as active, qty currency FC | 09 s3.2 (balance field `blocked_open_decision`, currency `none`), s3.3/3.12 use `cell.plan_qty`; s2 example here uses `cell.plan_qty` + `cell.key` column |
| C3/C-fin 6: `#DIV/0` text in export | s8.2 (two lines), 17.2 F6; error cell EMPTY + status column everywhere |
| C4: formula validate scope | s11 rate row: `report_preview` (09 rows 14/16/25) |
| C5/Sec B2: permission classes per route | s9 table (RUN, BUILD, BUILDER, ADMIN with read set REPORT_ADMIN), 09 s1.3 and catalogue |
| C6: grammar gaps | s8.1 (STRING `''`, function unit rules), s8.2 (DivisionByZero trap, unit algebra, default dp, save-time timing), s8.4 (`expect` error object), s2 (`tests`, `result_unit`) |
| C7: data_version token | 09 s3.17 sample is a uuid hex string |
| C8: stale text | s4.3(i) `additive` removed, s10 "additive" wording, 02 s11/ER/permission names |
| C9: one OD scheme, OD-04 | s14 note; 04 s16 renamed `04-OD-n` |
| C10: slug filter, FieldType, retired | 09 s3.4 `slug`; 04 types follow 03 (`int`/`bool`, `retired`); V4: 422 `field_retired` everywhere |
| Sec P1-1 visibility widening / editors / superuser | s13 approver rule |
| P1-2 admin classes | s9 |
| P1-3 export ownership | s12 "Export files and download" |
| P1-4 audit | s12 (triggers, TRUNCATE, FK handling, honest claim) |
| P2 5 sync bounds, Redis | s11 sync row |
| P2 6 version/compare/clone leaks | s13 read/copy rules |
| P2 7 slug oracle | s9 layer 2, s13 |
| P2 8 throttles | s11 rate row |
| P2 9 CORS / ETag | 09 s4 (allow/expose lists AND body/query `row_version`) |
| P3 | 413 bounded read + nginx (V14); inspector residue (s12); `write_string` (17.1); `status_url`/`download_url` same-origin (09 s3.14/3.15); query-token JWT (s12); author check before 409 (s13); two-accounts residual (s13) |
| Financial 1 aggregation predicate | s3.2 |
| 2 unit enforcement, dp | s3.2 `unit`/`dp`, s8.2 unit algebra, OD-19 |
| 3 depends_on graph | s3.2 default-deny paragraph |
| 4 samples | 09 s3.2/3.12 |
| 5 F1-F11 mapping and fixtures | s16.1 |
| 6 export numeric/precision | s5.3 step 6, 17.1, 09 s3.14 |
| 7 `having` | s5.3 step 3b, OD-18 |

Not applied here: 05 s3 needs a fourth "used" definition row (`items[].actual_used_qty` includes billed) and the 17.4 directive-label confirmation stays with the owner (05 is outside this pass).


---------------------------------------------------------------------------
## 19. Third-pass conditions applied (gate-review-3: backend, security, financial)

DOCS ONLY. Each claim was checked against body text and cited source (`item_pivot_service.py` svc:330, 340-343, 386-393, 550-565, 673-693; `accounts/permissions.py:5-49`; `core/views/media.py`; `settings.py:389-395`) before editing. No OPEN DECISION resolved (OD-18 default kept, now with a mandatory label).
- **RUN read set (N1, P3-5):** s9 table: RUN and BUILD read include `REPORT_BUILDER`/`REPORT_ADMIN`; same wording in 02 and 09 s1.3.
- **Throttle (N2):** s11: publish, unarchive, restore -> `report_publish` (09 rows 10, 11, 12-unarchive); archive stays `user`.
- **Grammar closure (N3-N5):** s8.1/8.2: `cmp` unit+currency rule; `null` literal adopts unit/currency in `if`/`coalesce`/comparison; `min`/`max` 1-arg = group aggregate, >= 2 args = row scalar; `pct` result unit `pct` (explicit exception to `/` -> `ratio`) and `null` on zero; `%` keeps operand unit; one code per case (`currency_mismatch` for currency-only differences in `/`); `coalesce(unit_price, 0)` warning.
- **Approver contradiction (P2-1):** s13: widening a published definition by PATCH is accepted only from a qualified approver (REPORT_ADMIN, not owner, not an editor since last publish, superuser bound); no pending state; "author of the pending change" removed; tests listed. 09 rows 6/3.5 and 04 s6K match.
- **Security P3:** export outside `MEDIA_ROOT` or `dynrep_exports/` deny entry; status endpoint reads status/progress only; licence COUNT pre-query; Redis `ConnectionError` -> 503 ahead of DRF throttles; preview spends the shared `user` budget; deterministic `?slug=`.
- **Financial:** `svc.stored_item` atom and classification of the stored/excess/tolerance/cap/percentage fields; `count` rule (clause 5) and plan_qty-by-category unavailable (supported route: group by `cell.key`); F3b -> F-04; strict-xfail asserts only diverging figures; mandatory having label.
- **Naming (N6):** `ReportAuditLog` is the single table name (02 s3).
- **Phase 3 acceptance checks (P3-8):** conftest sets `dynrep.allow_truncate`; new throttle scopes present in `settings.py`; CORS allow/expose lists updated; nginx 64k body + 130 s location; builder-token tests on rows 19-21, 24; widening-PATCH tests (s13); COUNT pre-query first-run test; Redis-down 503 test with a throttle; export deny-list/outside-MEDIA_ROOT test.
- **Not applied:** none outstanding in this document.
