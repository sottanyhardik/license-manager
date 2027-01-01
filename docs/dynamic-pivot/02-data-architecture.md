# Dynamic Pivot / Config-Driven Reporting Engine - Phase 1 Data Architecture

Status: PROPOSAL for owner approval. Nothing here is implemented. No source, migration or DB was touched.
Paths are relative to `backend/apps/` unless stated. `file:line` cites were read on 2026-12-31 on branch `feature/fix-to-production`.

---------------------------------------------------------------------------
## 1. Current-state findings (what the code really is)

### 1.1 The Item Pivot is a Python projection, not a query
- Entry: `ItemPivotReportView.get` (`license/views/item_pivot_report.py:580`), routes `license/urls.py:37` (`item-pivot` ViewSet) and `license/urls.py:58` (`reports/item-pivot/`). Both use `ReportPermission` (`license/views/item_pivot_report.py:568`, `:2334`).
- JSON path caches the whole payload 300 s under `view:item_pivot:{registry_version()}:{sha256(query-string)}` (`item_pivot_report.py:618-635`); Excel path is a separate streaming exporter (`:1846`).
- The engine is `ItemPivotService.build` (`license/services/item_pivot_service.py:144`). Per licence it: loads active `LicenseItemPlan` rows (`:146-158`), batches BOE/allotment usage (`get_item_usage_for_items`, `license/services/item_usage.py:109`), batches "billed no BOE" from trade lines (`item_usage.py:157,199`), loads SION planning rules to derive CIF-restriction %, then per plan computes
  - classification via `classify_product(hsn, description, sion)` (`item_pivot_service.py:~262`, defined `license/services/product_classification.py:341`),
  - cell merge key `"{category}:{sion}"` (`:~285`),
  - percentage-pool arithmetic (own excess / excess-to-other, `:~330-345`),
  - balance fallbacks (`audit_remaining_quantity` from `LicenseItemPlan.allocation_provenance` JSON, else `total - boe - allot - billed`),
  - priority/sort (`pivot_category_sort_key`, `product_classification.py:495`),
  - C969 flat entitlement table (`:733-833`).
- Honest conclusion: roughly 60 percent of the pivot's values (category, merged cell, adjusted qty, restriction value, availability caps, sort) are produced by branching Python reading JSON provenance, ordered rule priority and mapping state. They are NOT expressible as `GROUP BY` / `SUM`. A SQL-ish generic engine cannot reproduce them without re-implementing (and diverging from) the protected services. Owner memory already fixes "Item Pivot canonical engine + ItemNameModel identity" as a decision; this proposal respects that.

### 1.2 `ItemPivotAggregationService` is not the live engine
`license/services/item_pivot_aggregation.py:24` has no importer anywhere (grep of `backend/` and `frontend/`; confirmed by independent review). It has a latent fan-out: available qty is added once per M2M `items` name (`:~100-115` and `:~170-180`), so an import item linked to two ItemNames counts twice; it also uses the lookup `importitems_items__license_import_item_id` which does not match the M2M declared at `license/models/core.py:~910`. Do not reuse it as a source; flag for cleanup separately.

### 1.3 Reusable infra that exists (grep-verified)
| Need | Existing | Cite |
|---|---|---|
| Created/modified audit columns | `AuditModel` (thread-local user) | `core/models.py:96-138` |
| Request-level audit log | `ActivityLog` (user, action, module, endpoint, status, `extra` JSON, indexed) written by `ActivityLogMiddleware`; GET -> `VIEW`, download keywords -> `DOWNLOAD` | `core/models.py:832-885`, `core/middleware.py:59-76,138` |
| Domain audit trails (pattern) | `AuditEvent` (allotment, FK PROTECT to AllotmentItems), `AllocationVersion` (immutable snapshots), `LicensePackageAuditEvent`, `InvoiceDocumentAuditEvent` | `allotment/models/audit_event.py:8`, `allotment/models/allocation_version.py:5`, `license/models/core.py:2577`, `trade/models.py:751` |
| Async job tracking | `CeleryTaskTracker` (status, progress, args/kwargs/result JSON) | `core/models.py:775-830` |
| Versioned config (pattern) | `version = PositiveIntegerField(default=1)` on SION planning rule/profile/mapping | `license/models/core.py:1421,1672,1712,1771` |
| Role permission | `BaseRolePermission` + `ReportPermission` (roles = Django Groups; `has_any_role`) | `accounts/permissions.py:5,115`, `accounts/models.py:110-118` |
| Cache + invalidation | `cache_utils.py` (`generate_cache_key`, `cache_view`, `invalidate_cache`), `cache_signals.py` model->pattern map (`view:item_pivot*` etc.), `disable_cache_invalidation` | `core/cache_utils.py:45,109,276`, `core/cache_signals.py:327,387` |
| Materialized views | `license_balance_mv`, `item_balance_mv`, `dashboard_stats_mv` + refresh/freshness helpers | `core/materialized_views.py:36,114,193,290-368` |
| Excel/PDF exporters | `BaseExporter`, `BaseExcelExporter`, `ExcelWorkbookBuilder`, PDF `table_builder` | `core/exporters/base.py:18`, `core/exporters/excel/base_excel.py:27`, `workbook_builder.py:43`, `core/exporters/pdf/` |
| Report envelope + export naming | `validate_envelope`, `export_naming` | `core/reports/envelope.py`, `core/reports/export_naming.py` |
| Saved views / saved filters / report definitions / user preferences | **NONE.** `grep -i "saved.?view\|saved.?filter\|user.?preference\|ReportDefinition\|DynamicReport\|ReportTemplate"` over `backend/apps` (excl. migrations/tests) returns nothing. Filters live in query strings and (frontend) component state. | - |

### 1.4 Trap: `license_balance_mv` is not a safe reporting source
`core/materialized_views.py:36-100` LEFT JOINs `rowdetails` and `allotmentitems` both through the same import item row, then SUMs both. Each debit row is multiplied by the number of allotment rows on that import item (and vice versa). It also sums `rd.cif_inr` for "utilized" while the rest of the app works in `cif_fc`, and does not apply the hidden-BOE filter (`annotate_and_exclude_hidden`, `bill_of_entry/models.py:58`). Treat as dashboard-only; never a pivot source. (Whether to fix it is a separate owner decision.)

---------------------------------------------------------------------------
### Shared definitions of "used" and "balance" (identical table in 01, 02, 05; verified against source 2026-12-31, read only)

| Level | "Used" | "Balance" | Billed (SALE, no BOE)? | Source |
|---|---|---|---|---|
| Cell (per licence x column key) | qty = debited + allotted + billed; CIF = boe_cif + allot_cif + billed_cif | qty = see 01 s5.2 (percentage / `audit_remaining_quantity` / `total - boe - allot - billed`); CIF = `max0(canonical_item_cif_capacity - used CIF)` | included | svc:548, svc:32-43 |
| Licence total (row columns) | `debited_cif` (all BOE debit rows) + `allotted_cif` (open allotments) | `balance_cif = max0(total_cif - debited_cif - allotted_cif)`; group total = sum of these floored values | **omitted** | svc:259-260, 589, 623 |
| Item summary projection | `actual = boe + allot` only | `available` is taken from the cell (already net of billed), so `total - actual != available` when billed exists | **omitted** | item_pivot_item_summary.py:85-87 |
| Financial (authoritative; min-balance filter) | opening + purchase credit - sale debit - BOE debit - allotments | `max0(...)`, 2 dp | n/a (uses trades directly) | balance_calculator.py:1690-1700; view:731-735; models/core.py:330 |

The pivot therefore shows three different "used" figures and a non-authoritative licence balance next to the Financial balance used for filtering. Not reconciled by any test.


## 2. Data sources, grain and join safety

Grain = what one row of the source means. "Safe" = a join that cannot multiply rows of the grain.

| Source key | Root model (file:line) | Grain | Natural id |
|---|---|---|---|
| `licence` | `LicenseDetailsModel` (`license/models/core.py:91`, unique `license_number` `:~120`) | 1 row / licence | `id` |
| `licence_import_item` | `LicenseImportItemsModel` (`:902`, unique `(license, serial_number)` `:~950`) | 1 row / import line | `id` |
| `licence_export_item` | `LicenseExportItemModel` (`:860`) | 1 row / export line | `id` |
| `licence_plan_line` | `LicenseItemPlan` (`:1269`; **no uniqueness** on `import_item`; filter `is_active,not is_deleted,not is_cancelled`) | 1 row / plan split | `id` |
| `allotment` | `AllotmentModel` (`allotment/models/core.py:46`) | 1 row / allotment header | `id` |
| `allotment_line` | `AllotmentItems` (`:212`; FK `item`->import item `:~214`, FK `allotment` `:~221`) | 1 row / allotment x import item | `id` |
| `boe` | `BillOfEntryModel` (`bill_of_entry/models.py:185`, unique `(number,date)`) | 1 row / BOE header | `id` |
| `boe_line` | `RowDetails` (`:380`, unique `(bill_of_entry, sr_number, transaction_type)` `:~430`) | 1 row / BOE x import item x DEBIT/CREDIT | `id` |
| `trade_line` | `LicenseTradeLine` (`trade/models.py:495`, FK `sr_number` PROTECT `:525`) via `LicenseTrade` (`:138`, M2M `boes` `:183`) | 1 row / invoice line | `id` |
| `item_name` (dimension only) | `ItemNameModel` (`core/models.py:359`) | master | `id` |

### 2.1 One-to-many double-count hazards (all verified in code)
1. **Import item -> `items` M2M** (`LicenseImportItemsModel.items`, `license/models/core.py:~910`): joining to ItemName and summing `quantity` repeats the line once per name. Rule: ItemName may be a *grouping dimension on a plan-line/BOE-target source*, never joined under a licence/import-line measure.
2. **Import item -> BOE lines x allotment lines**: two independent children of the same parent. Joining both then SUMming multiplies (exactly the `license_balance_mv` bug, 1.4). Rule: aggregate each child in its own subquery keyed by `import_item_id`.
3. **Import item -> plan lines** (no uniqueness): `quantity` of the import item repeats per plan split. Rule: plan measures and import-item measures come from different subqueries or from the same grain explicitly.
4. **BOE header M2M `allotment`** (`bill_of_entry/models.py:~212`) and **trade M2M `boes`** (`trade/models.py:183`): header-level filters through an M2M duplicate parent rows. Rule: express as `EXISTS`/`Subquery`, not `JOIN`.
5. **Hidden BOE (OTH marker)**: every BOE-line aggregate must go through `annotate_and_exclude_hidden` (`bill_of_entry/models.py:58`), as the pivot does (`item_usage.py:27-48,125-135`). A generic engine that forgets it silently inflates debits. This filter is a *mandatory predicate attached to the source*, not a user option.
6. **Allotment line counting**: pivot counts only allotment lines whose `allotment.bill_of_entry` is null (`item_usage.py:~140-143`), to avoid double counting an allotment already converted to BOE. Same mandatory-predicate rule.
7. **"Billed no BOE"**: SALE trade lines whose trade has no `boes` (`item_usage.py:157-197`).
8. **Header-level measures on line grain** (e.g. licence `total_cif` repeated on every import row): allowed only as a declared `broadcast` measure, flagged non-additive in the registry.

### 2.2 Independent-subquery strategy (the one safe pattern)
1. Choose the **driver grain** (e.g. `licence`, or `licence_import_item`). Driver query returns ids + dimension columns only.
2. Each measure group is a **separate aggregate query** `GROUP BY <driver key>` over its own source with its own mandatory predicates (hidden-BOE, not-deleted, DEBIT-only ...). Attach by id in Python (`dict` lookup) or as correlated `Subquery(... .values(key).annotate(s=Sum()).values('s'))`. This is the same shape `get_item_usage_for_items` and the `billed_no_boe_*_bulk_map` already use (batched, one query per measure group, never per cell).
3. Cross-group arithmetic (balance = total - debit - allot - billed) is done in a **declared calculated field**, never in SQL across joins.
4. Registry declares per measure: `source`, `driver_key`, `grain` + `summable_over` + `currency` + `unit` (replace the former boolean `additive`; 03 s3.2, gate financial F1/F2), `mandatory_predicates`, `decimal_places`. The compiler refuses a request that mixes two measures whose sources are both one-to-many from the driver unless each resolves through its own subquery (static check at registry load; test-enforced).
5. Query-count budget per report run is O(number of measure groups), independent of row count. A test asserts it with `assertNumQueries`.

---------------------------------------------------------------------------
## 3. Logical entities: reuse vs new

Guiding rule: code-defined registry for anything that ships with the product (versioned by git, reviewed, tested); tables only for user-owned, mutable, auditable state.

| Entity | Decision | Justification |
|---|---|---|
| **ReportDataSource** | **Code registry** (`apps/core/reporting/sources.py`, plain dataclasses). No table. | Sources encode safe joins and mandatory predicates (2.1). These are correctness rules; they must be code-reviewed and unit-tested, not editable via UI/DB. Stored rows would let someone remove the hidden-BOE predicate. |
| **ReportFieldRegistry** | **Code registry** (`fields.py`): key, label, source, type, grain/summable_over, currency, unit, aggregations allowed, formatter, permission tag, `computed_by` (callable path or SQL expr). No table. | Same reasoning; also lets frontend fetch via a read-only `/api/reports/registry/` endpoint. Registry version string (hash of definitions) joins the cache key, exactly as `registry_version()` does for classification (`a3627_classifier.py:164`, used `item_pivot_report.py:621`). |
| **ReportCalculatedField** | **Code registry** for built-ins (balance_qty, unit_price, restriction_value call the existing services). **Optional later** user formulas stored inside `ReportVersion.config` JSON (whitelisted expression grammar over registry field keys, no eval/SQL). No separate table in v1. | A table adds nothing: formulas are part of a report version and must be versioned with it. v1 ships built-ins only (lowest risk). |
| **ReportDefinition** | **NEW table** (mutable header). | No equivalent exists (1.3). Owns name, slug, owner, base source/engine, visibility, `head_version_id` + `published_version_id` pointers (there is no `current_version`), `status`, `row_version` for optimistic lock, soft-delete; `slug` is unique per owner. |
| **ReportVersion** | **NEW table** (immutable rows). | Mirrors the existing immutable-snapshot pattern (`AllocationVersion`, `allotment/models/allocation_version.py:5`) and numeric `version` pattern (`license/models/core.py:1421`). Holds the JSON config. Needed for audit, rollback, and so exports can cite the exact config used. |
| **ReportPermission** | **Do not create a role table.** Reuse Django Groups/roles + `BaseRolePermission` (`accounts/permissions.py:5`). Add ONE small table `ReportShare` (definition, grantee group-code or user, can_edit) only if per-report sharing is approved; v1 = visibility enum on the definition (`PRIVATE`, `ROLE:<code>`, `ALL_REPORT_VIEWERS`). | Roles already are Groups (`accounts/models.py:110`). A parallel ACL duplicates the RBAC surface. Field-level restriction is a registry attribute (`required_roles`), not data. |
| **ReportExecutionLog** | **NEW table, thin.** Do not extend `ActivityLog`; do not use `CeleryTaskTracker` as the log. Rows: definition, version, user, started/finished, duration_ms, row_count, status, cache_hit, filter hash, error text, export format. | `ActivityLog` is per HTTP request, has no version/row_count/duration, and is written on a background thread (`core/middleware.py:99-114`) - wrong for per-execution metrics and for keeping 90-day retention separate. `CeleryTaskTracker` is Celery-only and holds raw args. Execution logs also drive slow-report detection. Append-only; retention job prunes. |
| **ReportAuditLog** | **Reuse `ActivityLog`** for who-viewed/downloaded (middleware already does it), plus **one NEW append-only table `ReportAuditLog`** (the name used everywhere in 02/03/04/09; first drafted as `ReportDefinitionEvent`, same entity) for definition lifecycle (CREATE/PUBLISH/ROLLBACK/SHARE/DELETE with before/after version ids and diff JSON). | Config changes need structured before/after, which `ActivityLog.extra` can hold but is not guaranteed (best-effort thread write, can fail silently). Same split the repo already uses: `AuditEvent` for domain mutations next to `ActivityLog` for requests. |

Net: **4 new tables** (`ReportDefinition`, `ReportVersion`, `ReportExecutionLog`, `ReportAuditLog`), 1 optional (`ReportShare`), 3 code registries. Everything else reused.

### 3.1 ER diagram

```mermaid
erDiagram
    USER ||--o{ REPORT_DEFINITION : owns
    REPORT_DEFINITION ||--|{ REPORT_VERSION : "has immutable"
    REPORT_DEFINITION }o--o| REPORT_VERSION : "published_version / head_version"
    REPORT_DEFINITION ||--o{ REPORT_AUDIT_LOG : "lifecycle events"
    REPORT_VERSION ||--o{ REPORT_EXECUTION_LOG : "executed as"
    USER ||--o{ REPORT_EXECUTION_LOG : runs
    REPORT_DEFINITION ||--o{ REPORT_SHARE : "optional ACL"
    GROUP ||--o{ REPORT_SHARE : grantee
    USER ||--o{ ACTIVITY_LOG : "existing request audit"

    REPORT_DEFINITION {
        bigint id PK
        varchar slug "unique with owner_id"
        varchar name
        varchar engine "registry | item_pivot_legacy"
        varchar visibility
        bigint owner_id FK
        bigint head_version_id FK "latest draft or published"
        bigint published_version_id FK "nullable, moved only by publish"
        varchar status "draft|published|archived"
        int row_version "optimistic lock"
        bool is_deleted
        timestamp created_on
        timestamp modified_on
    }
    REPORT_VERSION {
        bigint id PK
        bigint definition_id FK
        int version_no
        jsonb config
        int schema_version
        varchar registry_hash
        varchar config_sha256
        varchar change_note
        bigint created_by_id FK
        timestamp created_on
    }
    REPORT_EXECUTION_LOG {
        bigint id PK
        bigint version_id FK
        bigint user_id FK
        varchar status
        varchar fmt "json|xlsx|pdf"
        int duration_ms
        int row_count
        bool cache_hit
        varchar filters_sha256
        varchar task_id "async export owner key, indexed"
        varchar export_file "random private path, 03 s12"
        timestamp download_expires_at
        text error
        timestamp started_at
    }
    REPORT_AUDIT_LOG {
        bigint id PK
        bigint definition_id FK
        varchar action
        bigint from_version_id
        bigint to_version_id
        jsonb detail
        bigint actor_id FK "DO_NOTHING, never SET_NULL"
        bigint approver_id FK "nullable, DO_NOTHING"
        varchar actor_username "snapshot"
        varchar approver_username "snapshot"
        timestamp at
    }
    REPORT_SHARE {
        bigint id PK
        bigint definition_id FK
        varchar grantee_kind
        varchar grantee_ref
        bool can_edit
    }
```
Code-side (not in DB): `ReportDataSource`, `ReportFieldRegistry`, `ReportCalculatedField` registries, `registry_hash`.

---------------------------------------------------------------------------
## 4. Architecture options

### Option A - Generic SQL-ish query engine over the registry
Config -> compiler -> ORM/SQL (`GROUP BY` / pivot via `FILTER (WHERE ...)`), all fields expressed as registry SQL expressions.
- Pros: one engine, real pagination/sort pushdown, user can build arbitrary slices; fast for simple licence/BOE/allotment rollups.
- Cons: **cannot** express the Item Pivot (1.1): classification, merge keys, percentage-pool excess transfer, provenance-JSON fallbacks, priority ordering. Re-implementing duplicates protected business logic -> two truths that drift (the exact failure the repo's dual-run/shadow tooling exists to catch: `ledger_dual_run.py`, `sion_shadow_comparison.py`). Large blast radius and a SQL-injection/field-permission surface. Hazards 2.1 become the compiler's problem for every user query. Highest risk of silently wrong money numbers.

### Option B - Registry-driven layer over existing protected Python services (recommended)
Config selects an **engine adapter** (`item_pivot`, plus simple ORM adapters for flat sources) and declares columns, layout, filters, sorting, grouping, totals, formats. Adapters call the existing services unchanged (`ItemPivotService.build`, `item_usage`, ledger builders) and return the existing plain-dict envelope; a thin, pure **presentation layer** applies column visibility/order/labels, row filters on *already-computed* fields, sort, grouping, totals, number formats, and renders through the existing exporters.
- Pros: zero change to protected calculation paths; numbers identical to today by construction; additive; each adapter independently testable against the legacy endpoint (golden/shadow comparison); small blast radius; mid-level engineers can add a field by registering it.
- Cons: not ad-hoc: new *measures* need a developer to register an adapter/field; filters on computed fields happen after computation (no pushdown, so heavy filters do not make the engine cheaper; mitigated by pre-filter params that map to the existing query-string filters); two code paths (adapters) to maintain.

### Option C (hybrid, optional later) - B for computed domains, A-lite for flat sources
Use B for item_pivot/ledger; allow a small compiler (single driver, independent subqueries only, additive measures only, 2.2) for flat listings (licence list, BOE list, allotment list) where SQL is exact.

### Recommendation
**Adopt B now; keep C as a gated Phase 4+ extension.** Rationale: the money-critical report is not SQL-expressible (1.1), owner decisions D1-D4 / D-A..D-F and mapping rules live in Python, and the repo's own pattern (services own logic, views thin, `.claude` principles) favors B. A is rejected for the pivot; its engine is only worth building for flat sources, and only after B's registry exists.

---------------------------------------------------------------------------
## 5. Indexing strategy

Existing useful indexes (no action): `LicenseDetails` `license_date`, `license_expiry_date`, `(exporter, license_date)`, `(port, license_date)` (`license/models/core.py:~158-165`); `LicenseBalance.balance_cif` (`:2381`); `LicenseFlags(is_active,is_expired)` (`:~2410`); import item `license`, `hs_code`, `available_quantity` (`:~945`); `LicenseItemPlan.license`, `.import_item` (`:1379`); BOE `(company,date)`, `bill_of_entry_number` (`bill_of_entry/models.py:~240`); allotment `estimated_arrival_date`, `(is_boe,is_allotted)` (`allotment/models/core.py:~118`); trade `(direction,invoice_date)` (`trade/models.py:298`); `ActivityLog(user|action|module, timestamp)` (`core/models.py:~878`).

New (only on the new tables; no index added to existing tables in Phase 2-3):
- `ReportDefinition`: unique `(owner, slug)` (per owner, so a slug conflict never reveals another user's PRIVATE report, 03 s13); `(owner, is_deleted)`; `(visibility, is_deleted)`.
- `ReportVersion`: unique `(definition, version_no)`; `(definition, -created_on)`; `config` GIN **only if** owner wants "which reports use field X" (default: skip).
- `ReportExecutionLog`: `(task_id)` (owner lookup for async export download); `(version, -started_at)`; `(user, -started_at)`; `(status, started_at)`; BRIN on `started_at` if volume > ~10M rows. Partition/prune by retention job (default 90 days).
- `ReportAuditLog`: `(definition, -at)`.

Candidates on existing tables, **deferred, evidence-gated** (run `EXPLAIN` on production-size copy first; each is an additive `CREATE INDEX CONCURRENTLY`): `LicenseItemPlan(license, is_active, is_deleted, is_cancelled)` partial index `WHERE is_active AND NOT is_deleted AND NOT is_cancelled` (the pivot's hot filter, `item_pivot_service.py:148-153`); `RowDetails(sr_number, transaction_type)` (the pivot's debit scan; the unique constraint already starts with `bill_of_entry`, so it does not serve `sr_number`-first lookups); `AllotmentItems(item)` exists via FK index. Do not index to chase an unmeasured query.

---------------------------------------------------------------------------
## 6. JSON config schema draft (`ReportVersion.config`, `schema_version: 1`)

```jsonc
{
  "schema_version": 1,
  "engine": "item_pivot",                 // registry key of an engine adapter
  "source": "licence_plan_line",          // ReportDataSource key (informational for adapters)
  "params": {                              // pass-through to the *existing* pre-filter query-string
    "license_status": "active",           // same names as ItemPivotReportView.get (item_pivot_report.py:581-590)
    "min_balance": 200,
    "sion_norm": null,
    "company_ids": [], "exclude_company_ids": [],
    "purchase_status": [], "expiry_date_from": null, "expiry_date_to": null
  },
  "columns": [                             // order = display order; every key must exist in ReportFieldRegistry
    {"field": "licence.number",      "label": "Licence", "visible": true, "width": 14, "pin": "left"},
    {"field": "cell.balance_qty",    "label": "Bal Qty", "visible": true, "format": {"type":"decimal","dp":3}},
    {"field": "cell.planned_cif",    "visible": true, "format": {"type":"decimal","dp":2}}
  ],
  "layout": {                              // presentation only
    "orientation": "licence_rows|item_columns",
    "group_by": ["notification", "company"],
    "pivot": {"rows": ["licence.number"], "columns": ["cell.product_category"], "values": ["cell.balance_qty"]},
    "totals": {"row": true, "column": true, "grand": true},
    "freeze": {"rows": 1, "cols": 1}
  },
  "filters": [                             // post-compute, on registry fields only; AND list
    {"field": "cell.balance_qty", "op": "gt", "value": 0},
    {"field": "licence.expiry",   "op": "between", "value": ["2027-01-01","2027-12-31"]}
  ],
  "sort": [{"field": "licence.expiry", "dir": "asc"}],
  "calculated": [],                        // v1: always empty; reserved for whitelisted expressions
  "export": {"xlsx": {"sheet_name": "Item Pivot", "include_summary": true}}
}
```
Validation: DRF serializers with nested validation (no new dependency). `jsonschema` is absent from `backend/requirements.txt`, `requirements-test.txt` and `requirements_python314.txt` and is not importable in the local env, so do not assume it. Rules: unknown field key -> 400; field not permitted for user's roles -> 400; `schema_version` greater than server -> 400; max sizes (columns <= 200, filters <= 50, config <= 64 KB); no free-form SQL/eval anywhere; `engine`+`source` must match a registered pair.

---------------------------------------------------------------------------
## 7. Optimistic locking and versioning design

- `ReportDefinition.row_version` (int, starts 1). Client sends `If-Match: <row_version>` (or `row_version` in body). Save = `UPDATE ... SET row_version = row_version+1 ... WHERE id=%s AND row_version=%s`; 0 rows updated -> HTTP **409** `{error: conflict, current_row_version, current_version_no}` (not the payload; the client re-GETs, 03 s13), returned only to a caller already authorised to write. Implemented via `QuerySet.filter(...).update()` inside `transaction.atomic()`; no new dependency.
- Every successful config save inserts an immutable `ReportVersion` (`version_no = max+1`, computed under `SELECT ... FOR UPDATE` on the definition row), stores `config_sha256` (dedupe no-op saves) and `registry_hash` (field-registry hash at save time), then moves `head_version_id` (every save) and, at publish only, `published_version_id`. Rows are never updated or deleted.
- Rollback = **create a new version** whose config copies the target version (history stays linear), audit action `RESTORE`.
- Execution always records the `version_id` and `registry_hash`; if registry has since dropped a field, the run returns a clear "field X retired" error and the definition is flagged `needs_migration` (never silently dropped columns).
- Cache key: DEFINED ONLY in 03 s10 (`view:dynrep:{registry_version()}:{registry_hash}:{version_id}:{scope}:{data_version}:{sha256(...)}`; raw envelope key also carries `data_version`). The earlier scope-less key that stood here is DELETED (gate security S2): it let users with different field access share entries. Versions are immutable so a version bump alone invalidates; source-data invalidation is the `data_version` token of 03 s10 S1 (not pattern deletes on shared files).
- Soft delete only (`is_deleted`); versions and logs are retained.

---------------------------------------------------------------------------
## 8. Backward compatibility (existing pivot endpoint untouched)

- `ItemPivotReportView`, `ItemPivotViewSet`, `item_pivot_service.py`, `item_pivot_item_summary.py`, `product_classification.py`, `item_usage.py` and the Excel exporter are **not edited** in Phases 1-4. New code only imports from them.
- New endpoints live under a new prefix (suggested `/api/reports/dynamic/...`), new URL module wired by one added line in the project urls. Existing routes `license/urls.py:37,58` and the `ReportPermission` class stay identical.
- The built-in "Item Pivot (classic)" definition is a seeded `ReportDefinition(engine="item_pivot_legacy")` whose runner simply calls `ItemPivotReportView.generate_report(...)` with `params` and returns the payload verbatim. The frontend can keep using the old URL; switching is a later, owner-approved frontend step.
- **Golden-parity gate**: a test (and a management command `compare_dynamic_pivot`, read-only, same style as `reconcile_item_pivot`) runs old endpoint vs dynamic runner on the same filters and asserts byte-equal JSON for the default definition. Must pass before any user-facing switch. Cache keys are namespaced separately so no cross-contamination.
- Feature flag (settings boolean, default off) gates the new URLs; off = routes return 404, nothing else changes.

---------------------------------------------------------------------------
## 9. Migration strategy

- **Additive only**: `CreateModel` for the 4 (5) new tables in a new app `apps/reporting` (own migrations, no edit to existing apps' migrations or models; no `AddField` on `LicenseDetailsModel`, `core/models.py` or other load-bearing models). New app keeps blast radius off `license/models.py` and `core/models.py`.
- **Dry run** (before the owner applies anything): `makemigrations --dry-run --check`, `sqlmigrate reporting 0001` reviewed by owner, apply first on a restored copy of the DB (owner-run, per existing rule that agents do not write to the DB). Verify only `CREATE TABLE`/`CREATE INDEX` statements plus the audit-table trigger function and triggers (03 s12; reviewed DDL, reversible), no `ALTER` of existing tables.
- **Index creation** on any later existing-table index: separate migration using `AddIndexConcurrently` (`atomic = False`), reviewed `EXPLAIN` evidence attached.
- **Seed**: data migration or idempotent management command creating the classic Item Pivot definition + version 1 (skip if slug exists).
- **Rollback**: feature flag off (instant, no data change) -> `migrate reporting zero` drops only new tables (nothing else references them) -> remove app from `INSTALLED_APPS`. No existing table is altered so rollback cannot damage license/BOE/allotment data.
- **Retention**: scheduled Celery task (existing Celery stack) prunes `ReportExecutionLog` older than N days.

---------------------------------------------------------------------------
## 10. Staged plan (sized against the graph)

| Stage | Work | Risk | Blast radius | Owner agent |
|---|---|---|---|---|
| P1 | This document + owner decisions | none | docs | solutions-architect |
| P2 | New app `apps/reporting`: registries (code), models, migration 0001 (dry-run only first) | low | new app only | backend-engineer + data-engineer (schema) |
| P3 | `item_pivot_legacy` runner + parity test/command + read-only registry endpoint + definitions CRUD with optimistic lock + audit | low-med | new app + 1 url include | backend-engineer, qa-test-engineer |
| P4 | Presentation layer (columns/filters/sort/totals) + Excel via `core/exporters` | med | new app | backend-engineer |
| P5 | Frontend builder (new page, no edits to `ItemPivotReport.tsx`) | med | new frontend page | frontend-engineer, ux-researcher |
| P6 | Optional flat-source compiler (Option C) | med-high | new app | backend-engineer + performance-engineer, code-reviewer gate |
| All | security review of permission/field gating | - | - | security-auditor |

---------------------------------------------------------------------------
## 11. Expected affected files

New (all additive): `backend/apps/reporting/{__init__,apps,models,admin,urls,permissions,serializers}.py`; `reporting/registry/{sources,fields,calculated,engines}.py`; `reporting/services/{runner,presentation,versioning,audit}.py`; `reporting/views.py`; `reporting/migrations/0001_initial.py`; `reporting/management/commands/{seed_classic_item_pivot,compare_dynamic_pivot,prune_report_logs}.py`; `reporting/tests/*`; docs under `docs/dynamic-pivot/`; later `frontend/src/pages/reports/dynamic/*`.

Edited (minimal, one-line or additive): project settings `INSTALLED_APPS` + feature flag + new `DEFAULT_THROTTLE_RATES` scopes (`report_run`, `report_preview`, `report_publish`) + `CORS_ALLOW_HEADERS`/`CORS_EXPOSE_HEADERS` additions (03 s11, 09 s4); root `urls.py` include; nginx `location /api/reports/dynamic/` (`client_max_body_size 64k`, `proxy_read_timeout`); `.claude/index` regenerated automatically. NOT edited: `core/cache_signals.py` (the `data_version` handler is its own module, 03 s10 S1) and `accounts/permissions.py` (`DynamicReportRunPermission`, `DynamicReportBuilderPermission`, `DynamicReportBuilderOnlyPermission`, `DynamicReportAdminPermission` live in `apps/reporting/permissions.py`, 03 s9).

Explicitly NOT touched: `license/services/item_pivot_*.py`, `license/views/item_pivot_report.py`, `product_classification.py`, `a3627_classifier.py`, `item_usage.py`, `license/models/core.py`, `core/models.py`, `core/materialized_views.py`, existing migrations, `frontend/src/pages/reports/ItemPivotReport.tsx`.

Migration requirements: one new migration file in one new app; no data backfill besides the idempotent seed; no existing-table DDL.

---------------------------------------------------------------------------
## 12. Risks and trade-offs
- Post-compute filtering means a "filter on balance > 0" does not make the run cheaper; mitigation: keep the existing pre-filter `params` as the primary narrowing mechanism and cap runs (row/column limits, Celery for large exports using `CeleryTaskTracker`).
- Config flexibility invites unbounded exports: enforce limits and log in `ReportExecutionLog`.
- Registry drift: a retired field breaks saved versions; handled by `registry_hash` + `needs_migration` flag (7).
- Field-level permissions only as strong as registry tagging; security-auditor review required.
- `ActivityLog` writes are best-effort on a background thread (`core/middleware.py:99-114`); that is why definition lifecycle audit gets its own transactional table.
- Single-org tenancy (owner decision Dec 2026) assumed: no tenant column. If tenancy changes, add `org_id` to definition and logs.

---------------------------------------------------------------------------
## 13. Owner approval checklist
- [ ] Approve Option B (registry over protected services); Option A rejected for pivot; Option C deferred.
- [ ] Approve new app `apps/reporting` and the 4 new tables (+ optional `ReportShare`: yes / no).
- [ ] Approve code-defined registries (no DB-editable sources/fields) and "no user SQL, no eval".
- [ ] Approve reuse of Django Groups/roles; define which roles may create/edit/run builder reports (proposal: view/run = existing `ReportPermission` roles PLUS `REPORT_BUILDER` and `REPORT_ADMIN`, so builders/admins can load the registry and run reports (03 s9); create/edit = new `REPORT_BUILDER` group).
- [ ] Approve visibility model (private / role / all report viewers).
- [ ] Approve optimistic locking (409) and immutable versions with rollback-as-new-version.
- [ ] Approve execution-log retention (default 90 days) and audit retention (indefinite).
- [ ] Approve "classic pivot untouched" guarantee + golden-parity gate before any UI switch + feature flag default off.
- [ ] Decide on `license_balance_mv` fan-out (1.4): leave, or schedule a separate fix (not part of this work).
- [ ] Decide on dead `ItemPivotAggregationService` (1.2): leave, or schedule cleanup.
- [ ] Confirm DB migrations are applied by the owner only (agents dry-run `sqlmigrate`, never write to the DB).
- [ ] Confirm whether user-defined calculated fields are wanted in v1 (proposal: no).
- [ ] Confirm export formats for v1 (proposal: JSON + Excel; PDF later).

---------------------------------------------------------------------------
## 14. Gate conditions applied (Phase 2 gate reviews)

DOCS ONLY. Normative detail lives in 03 s17 (conditions matrix, governance coverage table) and 09 s8; this section records only what changes the DATA design here. Nothing resolves an OPEN DECISION.

- **Cache key (security S2, backend B1/B2):** the key in s7 is deleted in favour of 03 s10. `data_version` is a random token (`cache.add` seed, `cache.set(uuid4().hex)` bump inside `transaction.on_commit`), never `cache.incr`. Model list for the bump extends the s1 writers with `LicenseExportItemModel`, `core.PurchaseStatus`, the `SionPlanning*` family and HSN/SION mapping models; a bulk-writer inventory test covers `.update()` writers such as `license/signals.py:220-328,597`.
- **Registry schema (financial F1-F3):** `additive` is replaced by `grain`, `summable_over`, `currency`, `unit` (s2.2 item 4, s3 ReportFieldRegistry). `licence.balance_cif` is renamed `licence.customs_balance_cif`. Names `used*`, `balance*`, `available*` are reserved to system fields/calcs.
- **Tables (security S6/S7, backend B8):** `ReportAuditLog` is append-only at application level and tamper-evident at DB level (superseded in detail by s15): model `save()`/`delete()` raise on existing rows, DB-level `BEFORE UPDATE OR DELETE` row trigger plus a `BEFORE TRUNCATE` statement trigger via `RunSQL` (no `REVOKE`: one DB user owns and runs everything, so it would be a no-op; tamper-evident, not tamper-proof against the DB owner; 03 s12; owner-run apply; DDL beyond CREATE TABLE, flag it in the s9 dry-run review), written in the same transaction as the change, never pruned. Add nullable `approver_id` FK to `ReportAuditLog` (recorded for PUBLISH/RESTORE/UNARCHIVE; actor != approver when visibility is wider than PRIVATE) and `config_sha256` in the PUBLISH `detail`. `ReportExecutionLog.error` stores exception class + sanitized message only.
- **Optimistic lock (security S11):** publish, restore and unarchive use the same CAS on `row_version` as save; `version_no` assignment and the `published_version_id` move are one transaction; publish verifies the tested draft's `config_sha256`.
- **Validation at run time (security S1):** the stored config is re-validated against the current registry and caller roles on every run/preview/export/restore (03 V13); `registry_hash` on the version is drift detection only, not proof of validity.
- **Limits (security S9):** config <= 64 KB is checked on the raw body before JSON parsing (`DATA_UPLOAD_MAX_MEMORY_SIZE` is not set in `settings.py` and Django's default is not a 64 KB guard); cells, `in`-list, parser depth, Decimal exponent caps per 03 V14/s8.
- **Governance gaps (backend B8):** DEFERRED for owner decision, with reasons, in 03 s17.4: approval workflow state (`pending_approval`), per-definition export grants (`ReportShare` stays optional), field-deprecation admin endpoint, saved execution plans. No new table is added for them; the 4 + 1 optional table count in s3 is unchanged.
- **Open decisions added:** OD-16 expose `license_numbers` in dynrep params (default no); OD-17 may a REPORT_ADMIN author self-publish wider-than-PRIVATE (default no) and may admins read others' PRIVATE configs (default no).

---------------------------------------------------------------------------
## 15. Second-pass conditions applied

DOCS ONLY; checked against the body text and cited source (`settings.py:201-210, 299-318, 450-482`; `core/models.py:775-806`; `core/views/media.py`). Normative text is 03 s18 and 09 s9; this section lists only what changes the data design. No OPEN DECISION is resolved.
- **ER and names:** `current_version_id` is replaced by `head_version_id` + `published_version_id` and a `status` column (as 03 s13 already assumed); permission classes are the four `DynamicReport*Permission` classes in `apps/reporting/permissions.py`, not `ReportBuilderPermission`; the `core/cache_signals.py:327` edit is removed from s11 (03 s10 S1 uses its own signal module).
- **Slug:** unique per owner (`unique(owner, slug)`), removing the global-slug existence oracle.
- **Export ownership (no ALTER):** `CeleryTaskTracker` has no user column; `ReportExecutionLog` (new table) gains `task_id`, `export_file`, `download_expires_at`; downloads go through an owner-checked endpoint over `dynrep_exports/<uuid4>/` files, not `ProtectedMediaView`.
- **Audit table:** row + TRUNCATE triggers via `RunSQL` (reversible), `actor`/`approver` FKs `DO_NOTHING` with username snapshots, no `REVOKE`; honest claim = tamper-evident, not tamper-proof against the DB owner. Migration review now expects trigger DDL in `sqlmigrate`.
- **Edited files:** settings (throttle scopes, CORS lists), nginx location, no shared-module source edits.
- **Superseded:** s6 (draft config sketch) is superseded by 03 s2 (`rows/columns/values/having/calculations` with `tests` and `result_unit`); the s2.1 "non-additive" wording means `grain`/`summable_over` (03 s3.2).


---------------------------------------------------------------------------
## Third-pass conditions applied (gate-review-3)

DOCS ONLY; no OPEN DECISION resolved. Normative text is 03 s19.
- Naming: `ReportAuditLog` is the single audit-table name in s3 (the `ReportDefinitionEvent` wording is removed); markdown tables with backticked regexes now escape `|`.
- Roles: view/run = `ReportPermission` roles plus `REPORT_BUILDER`/`REPORT_ADMIN` (03 s9).
- Export storage (03 s12): outside `MEDIA_ROOT` (`REPORTING_EXPORT_ROOT`) or a `dynrep_exports/` deny entry in `core/views/media.py`; no data-model change, no ALTER of existing tables.
- Approver rule: widening a published definition is accepted only from a qualified approver (03 s13); no pending-change columns are added to `ReportDefinition`.
- Not applied: none outstanding in this document.
