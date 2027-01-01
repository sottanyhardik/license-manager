# Dynamic Pivot - Phase 2 API Contracts

Status: DESIGN ONLY. Companion to `03-query-engine.md` (referred to as "03 sN"). No route exists yet. OD-n = OPEN DECISION ids defined in 03 s14 (ONE numbering scheme; `OD-04` is reserved/unused; 04's local decisions are `04-OD-n`).

---------------------------------------------------------------------------
## 1. Conventions verified in the repo

- Project urls (`backend/lmanagement/urls.py:44-52`): each app is mounted under `path("api/", include("apps.<app>.urls", namespace="<app>"))`; accounts under `api/auth/`, masters under `api/masters/`, sync under `api/sync/`. Unknown `^api/` paths hit `_api_404` (`urls.py:56`). No version segment (`/api/v1`) anywhere.
- App urls (`license/urls.py`): `routers.DefaultRouter()` with **kebab-case plural prefixes** (`license-item-plans`, `item-pivot`), trailing slashes, `app_name` set; report APIViews at `reports/<kebab-name>/` (`reports/item-pivot/`, `reports/active-licenses/`); specific `path()` entries listed BEFORE `include(router.urls)`; task status at `ledger-task-status/<str:task_id>/`.
- Auth: JWT (also from query param) then session (`settings.py:271-277`); default permission `IsAuthenticated`; roles are Groups (`accounts/permissions.py`).
- Pagination: `StandardPagination` = `{count,next,previous,page_size,total_pages,current_page,results}`, `page`, `page_size` (max 200) (`core/pagination.py:22-54`).
- Errors: serializer errors are DRF-standard (`{"field": ["message"]}`); custom views return `{"error": "<message>"}` (`item_pivot_report.py:600`, `sion_planning_rule.py:657` returns 409 this way). Throttle 429 + `Retry-After` from DRF.
- Dates in JSON responses: project default `DATE_FORMAT %d-%m-%Y`; request filters in the pivot use `YYYY-MM-DD` (`item_pivot_report.py:595`). The dynamic API **accepts and emits ISO `YYYY-MM-DD`** for config/filter values (configs are stored data, not display) and `display` strings follow the project format. Money/quantity values are Decimal **strings**, never JSON numbers.

### 1.1 Prefix decision (compared)
| Option | Example | Verdict |
|---|---|---|
| `/api/reporting/...` (directive suggestion, = app name) | `/api/reporting/definitions/` | clean, but no existing `reporting` prefix; diverges from `reports/` already used by the pivot/active/expiring reports |
| `/api/reports/dynamic/...` (**chosen**) | `/api/reports/dynamic/definitions/` | sits beside `reports/item-pivot/`, `reports/active-licenses/` in the same namespace family; frontend can group by `/api/reports/`; no collision (license urls use `reports/<specific-name>/` only, none named `dynamic`) |
| `/api/dynamic-reports/` router prefix | `/api/dynamic-reports/` | follows the router convention but splits report APIs across two roots |
Mount: `path("api/", include("apps.reporting.urls", namespace="reporting"))`, inside `apps.reporting.urls` all routes begin `reports/dynamic/`. The include line is conditional on `REPORTING_ENABLED` (03 s15). Router-vs-APIView: `DefinitionViewSet` (ModelViewSet-like, `DefaultRouter`, basename `dynamic-report-definitions`) + explicit `path()` APIViews for non-CRUD verbs, listed before `include(router.urls)` as in `license/urls.py`.

### 1.2 Error model
Serializer-level (400): DRF standard, with config paths as nested keys:
```json
{"config": {"values": [{"field": ["Unknown field 'cell.bal_qty'."]}], "filters": {"items": [{"value": ["Decimal expected."]}]}}}
```
Domain-level: `{"error": "<snake_code>", "detail": "<human message>", ...extras}`. (`error` key kept for parity with existing views; `code` is the same snake string - frontend branches on `error`.)

| HTTP | `error` code | When |
|---|---|---|
| 400 | (DRF dict) / `row_version_required` / `field_forbidden` / `invalid_params` / `page_out_of_range` / `filter_on_calc` | structurally invalid request, bad pre-filter params (mirrors view:593-601), forbidden field referenced at save time, OR in a filter/having/sort/group-by/runtime filter at run time (rejected, never silently ignored). A RETIRED field is never 400: it is 422 `field_retired` in every context (save, run, preview, export, re-validation) |
| 413 | `request_too_large` | raw body > 64 KB: bounded-read parser (64 KB + 1 byte, works for chunked bodies) run after authentication, plus nginx `client_max_body_size 64k` on this prefix (03 V14) |
| 401 | DRF default | unauthenticated |
| 403 | DRF default `permission_denied` / `export_forbidden` / `approval_required` | role lacks endpoint permission; export gate (evaluated BEFORE any 422 on the same request); publish/unarchive of a definition wider than PRIVATE, OR a `PATCH` that widens visibility on a published definition, without a qualified approver (03 s13: REPORT_ADMIN, not the owner, not the author of any version since the last publish; binds superusers). For the widening PATCH the CALLER must be that qualified approver: owner/editor widening a published definition is always 403 and nothing is saved |
| 404 | `not_found` | missing, soft-deleted, OR not visible to caller (no existence leak) ; flag off |
| 409 | `conflict` (`current_row_version`, `current_version_no`) / `state_conflict` | optimistic-lock mismatch; illegal state transition (publish an archived def, edit system def), slug already used BY THE CALLER (slug is unique per owner, never reveals another user's definition). Authorization (404/403/approver rule) is evaluated BEFORE the lock check, so `current_*` counters are only returned to an authorised writer |
| 422 | `field_retired` / `formula_invalid` / `formula_cycle` / `reserved_name` / `field_blocked_open_decision` / `publish_test_failed` / `result_too_large` / `timeout` / `grain_violation` / `unit_mismatch` / `currency_mismatch` / `retired_fields_on_restore` | well-formed but semantically unsatisfiable (03 s2.1, s8, s11, s13) |
| 429 | `throttled` / `too_many_running` / `busy` | DRF throttle (`report_run`, `report_preview`, `report_publish`, `export`, burst) with `Retry-After` AND `retry_after_s` in the body (the header is unreadable cross-origin unless exposed, s4); per-user concurrency cap (TTL lock released in `finally`); single-flight wait timeout |
| 503 | `service_unavailable` | Redis/cache backend down: single-flight lock, run counter and data_version cannot be trusted, so run/preview/export FAIL CLOSED and execute nothing (03 s11) |
| 500 | `internal_error` (message generic + `error_id` correlation id; adapter exceptions are wrapped, stack logged server-side, **never** `str(e)` - unlike classic view:610,632, R-13) | unexpected |

Timing rule (one place; 03 conforms): formula parse/type/cycle errors (V10) are 422 on EVERY save including drafts; blocked-field use (V11) is 422 only at publish/export/unarchive (drafts may save and preview them, flagged `meta.unverified`). Why 422 vs 400: 400 = the request is malformed; 422 = parseable, but the engine cannot satisfy it. Keeps the frontend's field-error rendering (400) separate from "explain this problem" panels (422).

### 1.3 Permission codes used below
`RUN` = `DynamicReportRunPermission` (roles of `ReportPermission`: REPORT_VIEWER, LICENSE_MANAGER, TRADE_MANAGER, ALLOTMENT_MANAGER, BOE_MANAGER, INCENTIVE_LICENSE_MANAGER, PLUS `REPORT_BUILDER` and `REPORT_ADMIN` so builders/admins can load the registry and run reports; every method treated as read, like `LicenseReadOnlyPermission`); `BUILD` = `DynamicReportBuilderPermission` (RUN roles (incl. `REPORT_BUILDER`/`REPORT_ADMIN`) for GET, `REPORT_BUILDER` or `REPORT_ADMIN` for POST/PATCH/DELETE); `BUILDER` = `DynamicReportBuilderOnlyPermission` (`REPORT_BUILDER`/`REPORT_ADMIN` for EVERY method including GET; rows 19, 20); `ADMIN` = `DynamicReportAdminPermission` (read AND write = `REPORT_ADMIN`; rows 21, 24; the earlier "ADMIN read = REPORT_BUILDER" let every builder through `BaseRolePermission`'s GET rule). Superuser passes ROLE checks only; it is bound by the approver rule (03 s13). Role names = OD-13. Plus per-object visibility (03 s9) and per-field gating. Each run/preview/export/inspect endpoint checks `RUN` itself before invoking the adapter (the adapter calls `generate_report` on a view object outside DRF dispatch, so the classic view's `ReportPermission` never fires). Versions, executions, audit, export-tasks, inspect and `?version=N` all resolve through the visibility queryset in `get_queryset`: a miss is 404, never 403 (IDOR); BUILDER sees own execution rows only (ADMIN all), enforced in `get_queryset` not the serializer, with a test using a plain builder token. RUN callers (non-owner) see only PUBLISHED versions; draft heads and history are owner/ADMIN (03 s13). `export-tasks/` endpoints authenticate with the header-only JWT class: `core/authentication.py` otherwise accepts a query-param token on GET paths containing `export`. Every request re-validates the stored config against the current registry and the caller's roles (03 V13) and uses ONE per-caller effective config for run, preview, export, inspector and cache scope (03 s9).

---------------------------------------------------------------------------
## 2. Endpoint catalogue

Base `/api/reports/dynamic/`. `{id}` = definition pk (int). All bodies JSON, UTF-8.

| # | Method | Route | Purpose | Permission | Success | Throttle |
|---|---|---|---|---|---|---|
| 1 | GET | `registry/` | version info + sources + engines | RUN | 200 | user |
| 2 | GET | `registry/fields/?source=&kind=&q=` | fields visible to caller (greyed blocked ones included) | RUN | 200 paginated | user |
| 3 | GET | `definitions/` | list visible definitions | RUN | 200 paginated | user |
| 4 | POST | `definitions/` | create (draft v1) | BUILD (write) | 201 | user |
| 5 | GET | `definitions/{id}/` | header + effective config (non-owner: published version only; `params` literal ids masked as in 3.16) | RUN (visibility) | 200 + `ETag` | user |
| 6 | PATCH | `definitions/{id}/` | save draft / rename / visibility (new immutable version if config changed; a visibility WIDENING on a published definition is accepted only from a qualified approver (03 s13), else 403 `approval_required` and nothing is saved) | BUILD (author or ADMIN) | 200 | user |
| 7 | DELETE | `definitions/{id}/` | soft delete | BUILD author / ADMIN; not `is_system` | 204 | user |
| 8 | GET | `definitions/{id}/versions/` | version list (RUN: published only; owner/ADMIN: all) | RUN (visibility) | 200 paginated | user |
| 9 | GET | `definitions/{id}/versions/{n}/` | one immutable version (RUN: published only) | RUN (visibility) | 200 | user |
| 10 | POST | `definitions/{id}/versions/{n}/restore/` | new draft copied from version n | BUILD author / ADMIN | 201 | report_publish |
| 11 | POST | `definitions/{id}/publish/` | test gate then publish (visibility wider than PRIVATE: qualified approver per 03 s13, else 403 `approval_required`) | BUILD author / ADMIN | 200 | report_publish |
| 12 | POST | `definitions/{id}/archive/` , `unarchive/` | lifecycle | ADMIN or author | 200 | user (archive) / report_publish (unarchive) |
| 13 | POST | `validate/` | validate a config without saving | BUILD | 200 | user |
| 14 | POST | `formulas/validate/` | parse/type/test formulas against sample | BUILD | 200 | report_preview |
| 15 | POST | `definitions/{id}/run/` | execute published (or draft for author) | RUN (visibility) | 200 | report_run |
| 16 | POST | `preview/` | execute an unsaved config (capped, builder) | BUILD | 200 | report_preview |
| 17 | POST | `definitions/{id}/export/` | xlsx export (sync small / async large) | RUN + export gate | 200 file or 202 | export |
| 18 | GET | `export-tasks/{task_id}/` | async export status (owner of the task only, via `ReportExecutionLog.user`; header-only JWT) | RUN (owner) | 200 | user |
| 19 | GET | `definitions/{id}/inspect/` | query inspector (redacted, read-only) | BUILDER | 200 | report_preview |
| 20 | GET | `definitions/{id}/executions/` | execution log (own rows unless REPORT_ADMIN) | BUILDER (ADMIN sees all) | 200 paginated | user |
| 21 | GET | `definitions/{id}/audit/` | lifecycle audit | ADMIN | 200 paginated | user |
| 22 | POST | `definitions/{id}/clone/` | new draft definition copied from the visible config (`cloned_from`), V5 re-run for the CLONER, owner = caller, visibility PRIVATE, no `needs_migration`/approval state copied; no config is shared | BUILD (write) | 201 | user |
| 23 | GET | `definitions/{id}/versions/compare/?from=&to=` | structural diff of two visible versions, computed on the caller's effective configs (RUN: published only) | RUN (visibility) | 200 | user |
| 24 | GET | `admin/definitions/?status=&owner=&deleted=` | all definitions incl. soft-deleted, metadata only (no `config` of others' PRIVATE definitions, OD-17) | REPORT_ADMIN / superuser | 200 paginated | user |
| 25 | POST | `inspect/` | inspector for an UNSAVED config in the body (replaces `preview/?inspect=1`, which is not provided) | BUILD | 200 | report_preview |
| 26 | GET | `export-tasks/{task_id}/download/` | stream the finished xlsx (owner check, RUN + export gate re-checked; 404 for any other user; header-only JWT) | RUN (owner) | 200 file | export |

Run/export/preview are POST (body carries runtime filters) but read-intent, hence RUN-style permission (no write role needed), exactly the `LicenseReadOnlyPermission` precedent (`permissions.py:36-49`: bulk-balance-excel).

---------------------------------------------------------------------------
## 3. Contracts

### 3.1 `GET /api/reports/dynamic/registry/`
200:
```json
{
  "registry_hash": "9f2c1ab07e3d",
  "classifier_registry_version": "a3627-2026-12-01",
  "schema_version_max": 1,
  "flags": {"user_formulas_enabled": false},
  "engines": [{"key": "item_pivot", "label": "Item Pivot", "sources": ["licence_plan_line"], "prefilter_params": ["license_status","min_balance","sion_norm","company_ids","exclude_company_ids","purchase_status","expiry_date_from","expiry_date_to"]}],
  "sources": [{"key": "licence_plan_line", "label": "Licence x item cell", "grain": "1 row / licence x category:SION cell",
               "mandatory_predicates": ["plan.is_active", "not plan.is_deleted", "not plan.is_cancelled"], "driver_key": "licence_id"}],
  "open_decisions": [{"id": "OD-05", "title": "Billed handling", "state": "UNDECIDED", "blocks_fields": ["cell.billed_qty","cell.billed_cif"]}]
}
```
Errors: 403, 404 (flag off).

### 3.2 `GET /api/reports/dynamic/registry/fields/?source=licence_plan_line&page=1`
200 (StandardPagination):
```json
{"count": 41, "next": null, "previous": null, "page_size": 50, "total_pages": 1, "current_page": 1,
 "results": [
  {"key": "cell.plan_qty", "label": "Plan qty", "type": "decimal", "kind": "measure", "unit": "qty", "dp": 3,
    "grain": "cell", "summable_over": ["licence.number"], "currency": "none", "allowed_aggs": ["sum","min","max"], "filterable": true, "sortable": true, "groupable": false,
    "protected": true, "status": "active", "blocked_by": [], "known_issues": [],
    "usable": true, "export_allowed": true, "unverified": false},
   {"key": "cell.balance_qty", "label": "Balance qty", "type": "decimal", "kind": "measure", "unit": "qty", "dp": 3,
    "grain": "cell", "summable_over": ["licence.number"], "currency": "none", "allowed_aggs": ["sum","min","max"],
    "status": "blocked_open_decision", "blocked_by": ["OD-01","OD-05"], "known_issues": ["F-05","F-06"],
    "usable": "draft_only", "export_allowed": false, "unverified": true},
   {"key": "cell.billed_qty", "label": "Billed qty", "type": "decimal", "kind": "measure", "unit": "qty", "currency": "none", "status": "blocked_open_decision",
    "blocked_by": ["OD-05"], "known_issues": ["F-02","F-03","F-05b"], "usable": "draft_only", "export_allowed": false, "unverified": true}
 ]}
```
Fields the caller may not use are omitted (not listed as forbidden). 400 on unknown `source`. Usage, billed and balance fields (and everything that depends on them, 03 s3.2 `depends_on` graph) are `blocked_open_decision`, `usable: "draft_only"`, `export_allowed: false`, `unverified: true` while OD-01 and the related ODs are UNDECIDED; no `active` field carries F-05/F-06/F-01. `currency` is `none` for qty/pct/ratio/count fields and `FC` only for CIF/price fields; the sample above is therefore authoritative for 04.

### 3.3 `POST /api/reports/dynamic/definitions/`
Request:
```json
{"name": "Expiring balances by exporter", "slug": "expiring-balances",
 "visibility": "ROLE:REPORT_VIEWER",
 "config": {"schema_version": 1, "engine": "item_pivot", "source": "licence_plan_line",
            "params": {"license_status": "active", "min_balance": 200},
            "rows": [{"field": "licence.number"}, {"field": "licence.expiry"}],
            "columns": [{"field": "cell.key"}],
            "values": [{"field": "cell.plan_qty", "agg": "sum", "format": {"type": "decimal", "dp": 3}}],
            "filters": {"op": "and", "items": [{"field": "cell.plan_qty", "op": "gt", "value": "0"}]},
            "sorting": [{"field": "licence.expiry", "dir": "asc", "nulls": "last"}],
            "grouping": {"by": [], "subtotals": false, "grand_total": true},
            "calculations": [], "pagination": {"page_size": 50, "mode": "rows"}},
 "change_note": "first cut"}
```
201:
```json
{"id": 14, "slug": "expiring-balances", "name": "Expiring balances by exporter", "status": "draft",
 "visibility": "ROLE:REPORT_VIEWER", "engine": "item_pivot", "is_system": false, "owner": {"id": 7, "username": "ops1"},
 "row_version": 1, "head_version_no": 1, "published_version_no": null,
 "created_on": "2026-12-31T10:15:00Z", "modified_on": "2026-12-31T10:15:00Z",
 "config": { "...": "as stored, normalised (defaults filled)" }}
```
Headers: `ETag: "1"`, `Location: .../definitions/14/`.
Errors: 400 (any V1-V9), 403 (no builder role), 409 `state_conflict` (slug already used by the caller; slug is unique per owner), 422 `formula_invalid`/`formula_cycle`/`reserved_name`/`grain_violation`/`unit_mismatch` on this and every save (V10, V7); blocked fields are NOT a save error (V11 applies at publish only; drafts accept them), 413 body > 64 KB.

### 3.4 `GET /api/reports/dynamic/definitions/?status=published&q=&owner=me&page=1`
Standard paginated list; row = header without `config` (`id, slug, name, status, visibility, engine, owner, row_version, published_version_no, modified_on`). Filters: `status` (draft|published|archived), `engine`, `owner` (`me`|id), `slug` (exact, resolved inside the caller-visible queryset only, so it never confirms another user's PRIVATE report; slug is unique per owner, so several owners may match for ADMIN/RUN callers: results are ordered deterministically `(owner_id, id)` and a caller may add `owner=`), `q` (name/slug icontains). Default ordering `-modified_on`. Only visible definitions are returned.

### 3.5 `PATCH /api/reports/dynamic/definitions/{id}/`
Headers: `If-Match: "3"` (or body `row_version`). Request (partial):
```json
{"name": "Expiring balances", "config": {"...": "full config; PATCH replaces the config block as a whole"}, "change_note": "added sort"}
```
200: same shape as 3.3 with `row_version: 4`, `head_version_no: 2` (a new immutable version row; if `config_sha256` equals head, no new version, `row_version` still bumps only if header fields changed).
409:
```json
{"error": "conflict", "detail": "Definition was modified by another user.", "current_row_version": 5, "current_version_no": 3}
```
400 `row_version_required` when neither header nor body field is present. 404 for not visible / deleted. 403 when not author and not ADMIN; 403 `approval_required` when the PATCH widens `visibility` of a published definition and the caller is not a qualified approver (03 s13: `REPORT_ADMIN`, not the owner, not `created_by` of any version since the last publish; binds superusers); the widening is NOT stored (no pending state). Tests: owner PATCH widen = 403; qualified admin PATCH widen = 200; admin who edited the draft = 403; superuser who edited = 403. Authorization precedes the lock check: a caller who may not write never sees `current_row_version`. 409 `state_conflict` for `is_system` or archived definitions.
Config replace-whole (not JSON-merge) because partial merges of nested lists are ambiguous and break the immutable-version model.

### 3.6 `DELETE /definitions/{id}/` (`If-Match` required)
204. 409 `state_conflict` for `is_system` (classic). 409 `conflict` on stale `If-Match`.

### 3.7 Versions
RUN callers (non-owner, non-ADMIN) receive PUBLISHED versions only; draft heads and full history are owner/ADMIN. `GET .../versions/` rows: `{"version_no": 3, "state": "published", "schema_version": 1, "config_sha256": "...", "registry_hash": "...", "change_note": "...", "created_by": {...}, "created_on": "..."}`; `GET .../versions/{n}/` adds `config`.
`POST .../versions/{n}/restore/` body `{"row_version": 4, "allow_retired": false}` (`allow_retired` is a BODY field only, never a query param) -> 201 new draft version (`version_no: max+1`, `restored_from: n`), definition `row_version` bumped. 422 `retired_fields_on_restore` with `{"fields": ["cell.old_field"]}` unless `allow_retired=true` (then definition flagged `needs_migration: true`). 409 `conflict` on stale row_version. History is never rewritten. Restore creates a DRAFT only, uses the same CAS as save, and is audited with actor.

### 3.8 `POST .../definitions/{id}/publish/`
Request: `{"row_version": 4, "version_no": 5, "config_sha256": "<hash of the tested draft>"}` (`version_no` names the TESTED draft, which must be head; the server refuses if its `config_sha256` differs from the one supplied/tested, so what was tested is what is published).
200:
```json
{"status": "published", "published_version_no": 6, "row_version": 5,
 "gate": {"passed": true, "sample_rows": 200, "formula_tests": {"plan_cif_per_qty": {"passed": 3, "failed": 0}}, "error_rates": {"plan_cif_per_qty": 0.0}, "blocked_fields": []}}
```
422 `publish_test_failed` (with `gate` showing failures) / `field_blocked_open_decision` (`fields`, `blocked_by`) / `formula_invalid`. 409 on stale row_version or non-head `version_no`. Numbering (stated once, 03 s13 conforms): publishing, inside one transaction with CAS on `row_version`, inserts a NEW `state=published` version row with `version_no = max+1` (request names draft 5, response `published_version_no` is 6) and identical `config_sha256`, then moves the published pointer. Visibility wider than PRIVATE: caller must be a qualified approver (REPORT_ADMIN, not the owner, not the creator of any version since the last publish; superusers included, 03 s13), else 403 `approval_required`; `ReportAuditLog` records `actor` and `approver`. 409 `state_conflict` with `detail: "draft_changed"` on hash mismatch. 422 also when any referenced field is blocked, including transitively via `calc.*` and including F-05/F-05b/R-01 fields while OD-01 is UNDECIDED.

### 3.9 `POST .../archive/` and `unarchive/`
Body `{"row_version": 5}` -> 200 `{"status": "archived", "row_version": 6}`. Unarchive re-runs the gate (422 as 3.8 possible), uses CAS, and for visibility wider than PRIVATE needs the same qualified-approver rule (403 `approval_required`), recorded as actor + approver. 409 for `is_system`.

### 3.10 `POST /api/reports/dynamic/validate/`
Request `{"config": {...}}` -> 200 `{"valid": true, "normalised_config": {...}, "warnings": [{"code": "filter_on_computed_no_pushdown", "path": "filters.items[0]"}], "omitted_fields": [], "blocked_fields": []}`. Invalid config returns **400** in DRF shape (same as save) - this endpoint exists so the builder UI validates without writing.

### 3.11 `POST /api/reports/dynamic/formulas/validate/`
Request:
```json
{"source": "licence_plan_line",
 "calculations": [{"key": "plan_cif_per_qty", "expr": "round(cell.planned_cif / cell.plan_qty, 2)", "result": "decimal", "dp": 2, "result_unit": "price",
                   "tests": [{"inputs": {"cell.planned_cif": "200", "cell.plan_qty": "4"}, "expect": "50.00"},
                             {"inputs": {"cell.planned_cif": "0",   "cell.plan_qty": "0"},  "expect": {"error": "div_zero"}}]}],
 "sample": "auto"}
```
200:
```json
{"results": [{"key": "plan_cif_per_qty", "valid": true, "inferred_unit": "price", "inferred_currency": "FC", "depends_on": ["cell.planned_cif", "cell.plan_qty"],
              "warnings": [{"code": "possible_div_zero", "detail": "divisor cell.plan_qty is 0 in 3 of 200 sample rows"}],
              "tests": {"passed": 2, "failed": 0}, "sample_error_rate": 0.015}],
 "evaluation_order": ["plan_cif_per_qty"], "ast": {"plan_cif_per_qty": {"op": "call", "name": "round", "args": ["..."]}}}
```
`tests[].expect` is a Decimal string (exact compare), `null`, or an error object `{"error": "div_zero"|"overflow"|"invalid"}` (the ids of 03 s8.2; `#DIV/0` is display text only, never a contract value). Mixed-type or unit errors are 422 `formula_invalid`/`unit_mismatch` here and on every save (03 V10), never first at publish. 422 `formula_invalid` (`{"key": "x", "position": 14, "message": "Unknown name 'cell.ballance_qty'"}`), 422 `formula_cycle` (`{"cycle": ["a","b","a"]}`), 422 `grain_violation` / `unit_mismatch` / `currency_mismatch` / `reserved_name` (keys `used*`, `balance*`, `available*` are reserved, 03 s3.3). 422 `formula_invalid` + `detail: "user formulas disabled"` when `REPORTING_USER_FORMULAS` is False and expressions are supplied (OD-11); built-ins unaffected.

### 3.12 `POST .../definitions/{id}/run/`
Request (all optional):
```json
{"version": "published",
 "runtime_params": {"sion_norm": "E126", "min_balance": 200},
 "runtime_filters": [{"field": "licence.expiry", "op": "lte", "value": "2027-03-31"}],
 "sorting": [{"field": "cell.plan_qty", "dir": "desc"}],
 "page": 1, "page_size": 50,
 "refresh": false}
```
`version`: `published` (default) | `head` (author/BUILD only) | integer version_no. `runtime_params` may only override keys listed in the definition's `params` allow-list (else 400 `invalid_params`); `runtime_filters` are AND-ed with the saved filters and obey field permissions; `refresh` needs BUILD.
200:
```json
{"count": 128, "next": null, "previous": null, "page_size": 50, "total_pages": 3, "current_page": 1,
 "columns": [
   {"key": "licence.number", "label": "Licence", "type": "string", "pin": "left"},
   {"key": "cell.plan_qty", "label": "Plan Qty", "type": "decimal", "unit": "qty", "dp": 3, "pivot_value": "CATEGORY_A:SION_1"}],
 "results": [
   {"licence.number": "0311234567", "licence.expiry": "2027-02-14", "cell.plan_qty": {"value": "1250.000", "display": "1,250.000"}}],
 "groups": [{"key": "licence.notification", "value": "098/2009", "subtotal": {"cell.plan_qty": "5400.000"}}],
 "totals": {"cell.plan_qty": "98765.432", "scope": "pre_having"},
 "meta": {"definition_id": 14, "version_no": 6, "registry_hash": "9f2c1ab07e3d", "report_version": "canonical-item-pivot-v1",
          "generated_at": "2026-12-31T10:20:00Z", "cache_hit": false, "duration_ms": 2410,
          "omitted_fields": [], "calc_errors": {"plan_cif_per_qty": 2}, "known_issues": [], "unverified": false, "blocked_fields": [], "execution_id": 9912,
          "semantics_policy": {"p0_p1_fixes": "UNDECIDED", "billed_handling": "UNDECIDED"}}}
```
Pagination keys are exactly `StandardPagination`'s; `columns`, `groups`, `totals`, `meta` are additional. `totals` covers the full filtered set, not the page, and is computed BEFORE `having` (`totals.scope = "pre_having"`, with `meta.having_applied` / `meta.rows_before_having`; 03 s5.3 step 3b, OD-18). UI (04 s6H) and Excel MUST print "Total of all N groups before HAVING (M shown)" whenever `meta.having_applied` is true. Calc errors: cell `{"value": null, "error": "div_zero"}`.
For `engine=item_pivot_legacy` (classic seeded definition) the body is the **verbatim existing envelope** (`groups`, `summary`, `items`, `grand_total`, `report_version`, 01 s6.1) plus top-level `meta`; no pagination (classic contract; parity gate 03 s15).
`meta.unverified: true` + `meta.blocked_fields` are set (non-removable) whenever the run uses blocked fields (draft/head/preview only). The response is ALWAYS built from the per-caller effective config, never straight from the raw-envelope cache (03 s10).
Errors: 400 invalid runtime input (incl. `field_forbidden` for a runtime filter/sort on a field the caller lacks); 403; 404 (not visible / flag off / no published version for non-author); 409 `state_conflict` (archived, non-admin); 422 `result_too_large` (`{"limit": 100000, "actual": 240000, "hint": "narrow params"}`) / `timeout` / `field_retired` / `field_blocked_open_decision` (only possible for `version=head` since publish blocks them); 429 `throttled` / `too_many_running`; 500 `internal_error`.

### 3.13 `POST /api/reports/dynamic/preview/`
Request `{"config": {...}, "runtime_params": {}, "page": 1, "page_size": 25}`. Throttle scope `report_preview` (1,800/hour, separate from `report_run`; the builder debounces 1,500 ms and skips unchanged configs, 03 s11) plus the per-user concurrency cap. Same response as 3.12 with `meta.preview: true`, `definition_id: null`, hard-capped to `REPORTING_PREVIEW_MAX_ROWS` (default 2,000; excess rows truncated and `meta.truncated: true`, never silently). Does not populate the shared cache. Logged to `ReportExecutionLog` with `version_id: null`. Errors as 3.12 plus 400 config errors.

### 3.14 `POST .../definitions/{id}/export/`
Request `{"format": "xlsx", "version": "published", "runtime_params": {}, "runtime_filters": [], "sorting": []}`.
- Small (<= 5,000 projected rows, `REPORTING_SYNC_EXPORT_ROWS`; lowered from 20,000 for xlsx memory): 200, `Content-Type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`, `Content-Disposition` built with `core/reports/export_naming.py`, headers `X-Report-Version: 6`, `X-Execution-Id: 9913`. Built through `BaseExcelExporter`/`ExcelWorkbookBuilder` (`core/exporters/excel/`), numeric cells written from Decimal (not float strings) with `number_format`; rounding happens only at presentation and totals are computed from unrounded values (03 s5.3); error cells are written EMPTY with an adjacent status/comment (`div_zero`), never `#DIV/0` text inside a numeric column; text cells (labels, headers, string values) are written with the writer's `write_string`, never `write()`, so `=`/`+`/`-`/`@`-leading text is stored as text and no `'` prefix is used (it would display as a literal apostrophe); numeric cell = the value quantized at the field's dp (HALF_UP) as a number with a matching `number_format`, totals computed from unrounded values then quantized once, and Excel stores IEEE doubles (about 15 significant digits) so a sum of displayed cells may differ from the displayed total by a sub-unit (03 s5.3 step 6); an error inside an aggregate makes the aggregate cell empty + status, it is never skipped; `sheet_name` is sanitised (no `[]:*?/\`, max 31 chars, de-duplicated, non-empty); an export of a draft/blocked-field run carries an UNVERIFIED banner row; when `meta.having_applied` the total row label reads "Total of all N groups before HAVING (M shown)" (mandatory, OD-18 default).
- Large (> 5,000 rows): 202 `{"task_id": "c0ffee...", "status_url": "/api/reports/dynamic/export-tasks/c0ffee.../"}` (a Celery task tracked in `CeleryTaskTracker`; the owner is recorded in `ReportExecutionLog.task_id`/`user`, 03 s12). `status_url` and `download_url` are same-origin relative paths; the client must refuse an absolute or cross-origin value before using it as an `href`.
Errors: 403 `export_forbidden` (endpoint or any field in `export_roles`; evaluated first, so a caller who may not export never sees 422 `field_blocked_open_decision`); 400 `format` != xlsx (pdf deferred, 02 checklist); 422 / 429 as run (429 uses the existing `export` scope, 100/hour); 503 `service_unavailable` if Redis is down (the dynrep exception handler maps the cache `ConnectionError` to 503 even when a DRF throttle raises it first, 03 s11).
The classic Excel streaming exporter (`view:1846`) is not reused for dynrep results; the classic definition's export delegates to it unchanged (`GET /api/reports/item-pivot/?format=excel` stays the supported path until the UI switch).

### 3.15 `GET /export-tasks/{task_id}/`
200 `{"task_id": "...", "status": "PENDING|STARTED|SUCCESS|FAILURE", "progress": 60, "download_url": null|"/api/reports/dynamic/export-tasks/{task_id}/download/", "error": null}` - same shape idea as `ledger-task-status/<task_id>/`. The handler reads ONLY `status`/`progress` (and error class) from `CeleryTaskTracker`, never its `args`/`kwargs`/`result`/`traceback`, which may carry report params. `download_url` is the same-origin path `/api/reports/dynamic/export-tasks/{task_id}/download/` (row 26): an owner-checked endpoint, NOT `ProtectedMediaView` (`CeleryTaskTracker` has no user column, `ProtectedMediaView` gates `exports/` by licence roles so a REPORT_VIEWER-only caller could not fetch their own file while a licence-role user could fetch another's if the name were guessable, and unknown prefixes are open to any authenticated user). The file lives at `dynrep_exports/<uuid4>/<random>.xlsx`, is deleted after 24 h, and both endpoints reject query-param tokens (header-only JWT). 404 for another user's task or an expired file. Row 26 success: 200 with `Content-Disposition` from `core/reports/export_naming.py`.

### 3.16 `GET .../definitions/{id}/inspect/?version=6`
200:
```json
{"engine": "item_pivot", "source": "licence_plan_line", "grain": "1 row / licence x category:SION cell",
 "mandatory_predicates": ["plan.is_active", "not plan.is_deleted", "not plan.is_cancelled"],
 "protected_call": {"callable": "ItemPivotReportView.generate_report", "args": {"license_status": "active", "min_balance": 200, "sion_norm": null, "company_ids": "<redacted: 0 ids>", "...": "..."}},
 "enrichers": [{"field": "trade.last_invoice_date", "model": "trade.LicenseTradeLine", "filter_keys": ["license_id__in"], "group_key": "license_id", "queries": 1}],
 "pipeline": ["filter", "calculations", "group", "sort", "paginate", "format"],
 "fields": [{"key": "cell.plan_qty", "protected": true, "status": "active", "known_issues": []},
             {"key": "cell.balance_qty", "protected": true, "status": "blocked_open_decision", "known_issues": ["F-05"]}],
 "cache": {"components": ["registry_version", "registry_hash", "version_id", "field_scope", "params_hash", "data_version"], "ttl_s": 300},
 "estimated_cost": "heavy", "limits": {"max_licences": 5000, "max_rows": 100000},
 "query_count": {"measured": false}}
```
Read-only. For EVERY role including superuser (redaction is applied in the response serializer, not the permission class): no SQL text, no EXPLAIN output, no parameter values, no cache keys (only component NAMES), no stack traces, no secrets. `?explain=true` (superuser/DEBUG only) adds a measured `query_count` only. Party names/ids (including `company_ids`) are masked unless the caller is the definition's owner or `REPORT_ADMIN`/superuser (the same rule masks `params` in row 5). For a caller who is not `REPORT_ADMIN` the payload also omits ORM model names, filter keys, the `callable` name, `registry_hash`, `estimated_cost` and `limits`. The exposed `args` are only the adapter whitelist; `license_numbers` is not exposed (OD-16). The same payload is returned by `POST inspect/` (row 25) for an unsaved config.

### 3.17 `GET .../executions/` and `.../audit/`
Paginated. Execution row: `{"id": 9912, "version_no": 6, "user": {...}, "status": "ok", "fmt": "json", "duration_ms": 2410, "row_count": 128, "cache_hit": false, "registry_hash": "...", "data_version": "3f9c1e2ab47d4c6e9b0a5d7e8f1c2b34", "started_at": "...", "error": null}` (no filter values; `filters_sha256` only). Filters: `status`, `user`, `date_from`, `date_to`. BUILDER sees own rows; ADMIN (`REPORT_ADMIN`) all. The audit endpoint is ADMIN only. Audit row: `{"id": 55, "action": "PUBLISH", "actor": {...}, "approver": {...}, "from_version": 5, "to_version": 6, "detail": {"config_diff": ["values[0].format.dp: 2 -> 3"]}, "at": "..."}`.

---------------------------------------------------------------------------
## 4. Optimistic-locking contract (summary)
Header format: `If-Match: "<n>"` (quoted strong ETag, RFC 7232; a bare integer is tolerated). DELETE takes `If-Match` OR `?row_version=<n>` (no body). Every mutating call on a definition (6, 7, 10, 11, 12) requires the caller's last-seen `row_version` via `If-Match: "<n>"` or body `row_version`. Responses always return the new `row_version` and `ETag`. Stale -> 409 `conflict` with `current_row_version`; client reloads (GET 5) and may re-apply. GET 5 supports `If-None-Match` -> 304 (cheap polling). Create returns `row_version: 1`.

Cross-origin contract (`settings.py:450-482` has neither list): add `If-Match` and `If-None-Match` to `CORS_ALLOW_HEADERS` (library defaults do not include them, so a cross-origin preflight for PATCH/DELETE with `If-Match` fails) and `ETag`, `Location`, `Retry-After`, `X-Report-Version`, `X-Execution-Id` (plus the already-listed `Content-Disposition`) to `CORS_EXPOSE_HEADERS`. Independently of those settings, every contract works without custom headers: `row_version` in the body (PATCH, restore, publish, archive, unarchive), `?row_version=<n>` on DELETE, and `retry_after_s` in the 429 body, so a split-origin deployment (Vite dev) degrades instead of failing.

## 5. Idempotency and safety
- GETs have no side effects (inspect/registry never write). Run/preview/export write only `ReportExecutionLog` (and cache); they never write business tables.
- Publish/restore/archive are retry-safe: repeating with the same `row_version` after success gets 409, never a duplicate version (CAS).
- No endpoint accepts SQL, ORM lookups, Python, or arbitrary field paths; every identifier is validated against the registry (03 s2.1).

## 6. OpenAPI / client
`drf-spectacular` (already mounted at `/api/schema/`): serializers carry `extend_schema`; the config block documented as a nested serializer so the frontend generates types. Registry endpoint is the runtime source for field pickers.

## 7. Open decisions that surface in the API
| OD | Visible as |
|---|---|
| OD-01 P0/P1 fixes (R-01, F-05, F-01) | `meta.semantics_policy.p0_p1_fixes`, `known_issues` on fields; while UNDECIDED these fields are `blocked_open_decision` (draft only, UNVERIFIED, cannot publish/export) |
| OD-05 billed | fields `cell.billed_*` `blocked_open_decision`; 422 on publish |
| OD-06 reversals/CREDIT, cancelled BOEs (F-11) | blocked fields / policy in meta; no credit netting fields offered |
| OD-07 ARO allotted vs debited | `cell.allotted_*`/`debited_*` carry `known_issues: ["F-04"]` |
| OD-08 authoritative balance | `licence.customs_balance_cif` (renamed from `balance_cif`) labelled "customs-style", never the `min_balance` pre-filter semantics + alternative `calc.financial_balance_cif` blocked |
| OD-11 user formulas | 422 on non-empty `calculations` while flag off; `registry.flags.user_formulas_enabled` |
| OD-13/14 roles, export-restricted fields | role names in permissions table; `export_allowed` per field |
| OD-16 expose `license_numbers` | not in `params` allow-list (default); would add it to `runtime_params`/inspector |
| OD-17 self-publish / admin read of PRIVATE configs | 403 `approval_required` rule (3.5, 3.8, 3.9); `admin/definitions/` metadata only |
| OD-18 totals after `having` | `totals.scope = "pre_having"` (3.12) |
| OD-19 physical unit tag | none in v1: qty fields carry `unit: "qty"` only (3.2) |
| OD-20 async run above the sync licence cap | 422 `result_too_large`; no async-run endpoint |
| OD-02, OD-03, OD-09, OD-10, OD-12 | no API surface (cache strategy, flag/branch, dead code, mv fan-out) |

---------------------------------------------------------------------------
## 8. Gate conditions applied (and authority notes for 04)

DOCS ONLY. This document is the authority for the HTTP contract; `04-frontend-specification.md` must be rewritten against it (04 s4/s9 are stale: its "all align" claim and the line saying 09 is unwritten are wrong). Each gate review item was verified against the cited lines before editing; no OPEN DECISION is resolved here.

### 8.1 Contract points for 04 (backend gate B4)
| Topic | 09 rule |
|---|---|
| Identifier | `{id}` (int pk) in every route. `slug` is an attribute unique PER OWNER, looked up with `GET definitions/?slug=` inside the caller-visible queryset; there is no `:slug` route |
| Update verbs | `PATCH` only (config replaced whole, 3.5). `PUT` -> 405 |
| `run` | POST only (body carries runtime filters); no GET form |
| `export` | POST with a JSON body (`format` in the body); no `?format=` and no GET form |
| `inspect` | `GET definitions/{id}/inspect/` and `POST inspect/` (unsaved config), BUILD, redacted for every role; not superuser-only. Unsaved preview inspect is NOT `preview/?inspect=1` |
| Added routes | `clone/`, `versions/compare/`, `admin/definitions/`, `POST inspect/`, `export-tasks/{task_id}/download/` (catalogue rows 22-26) |
| Hooks present | publish (11), archive/unarchive (12), executions (20), audit (21), export-tasks (18) |
| 409 body | `{"error": "conflict", "detail": ..., "current_row_version": N, "current_version_no": M}`; NOT the full definition (client re-GETs; ETag/If-None-Match) |
| Validation error codes | 400 = DRF nested dict (structure, forbidden/retired fields, bad params); 422 = domain errors with `{"error","detail",...}`. 04's "422 is the save-validation error" and its `{code,message,errors[{path}]}` envelope are not used |
| If-Match | quoted `"<n>"` or body `row_version` (DELETE: `?row_version=`); required on PATCH/DELETE/restore/publish/archive/unarchive; CORS lists in s4 |

### 8.2 Gate conditions reflected in this contract
Security: re-validation on every use and one effective config (1.3, 3.12); RUN enforced by the endpoint and correlation-id 500s (1.2, 1.3); `license_numbers` not exposed, OD-16 (3.16, s7); concurrency/throttle scopes (2: rows 14, 16, 25 use `report_preview`); approver rule and CAS+sha256 on publish/unarchive (3.8, 3.9); IDOR via visibility queryset (1.3); inspector redaction for every role (3.16); 413 and run limits (1.2); Excel injection and sheet_name (3.14); sync export threshold 5,000 (3.14); raw cache never served unprojected (3.12).
Financial: field metadata `grain`/`summable_over`/`currency` (3.2); `grain_violation`/`unit_mismatch`/`currency_mismatch`/`reserved_name` codes (1.2, 3.11); `meta.unverified`/`blocked_fields` (3.12); blocked-by-default for usage/billed/balance fields (3.2, s7); numeric Excel cells and no `#DIV/0` text in numeric columns (3.14); `customs_balance_cif` rename (3.2 field list, s7); `having`/`pre_filters` semantics live in the config (03 s2, s5.3).
Backend: 422-vs-400 timing, `allow_retired` in body, publish numbering stated once (1.2, 3.7, 3.8); error `403 export_forbidden` before `422 field_blocked_open_decision` (3.14); governance coverage table and DEFERRED items (03 s17.4), in particular the approval-workflow endpoints (`submit/`, `approve/`, `reject/`), per-definition export grants, field-deprecation admin endpoint and saved execution plans are DELIBERATELY absent from the catalogue (DEFERRED with reasons, owner decision).

---------------------------------------------------------------------------
## 9. Second-pass conditions applied

DOCS ONLY; verified against body text and cited source lines; no OPEN DECISION resolved (OD-18/19/20 added with safe defaults, 03 s14). The authority notes of s8 still hold; where an earlier example differs, this section wins.
- Samples: 3.2/3.3/3.12/3.16 no longer show a blocked field as active; qty currency `none`; examples use the active `cell.plan_qty` with column `cell.key`; 3.17 `data_version` is a uuid hex token.
- Permissions: classes per route (1.3 and catalogue): RUN, BUILD, BUILDER (rows 19, 20), ADMIN with read set REPORT_ADMIN (rows 21, 24); row 20 own-rows via `get_queryset`.
- Approver rule extended to the visibility-widening PATCH, editors since last publish, superusers (1.2, 3.5, 3.8, 3.9); authorization precedes the 409 lock check; two-accounts residual risk accepted in 03 s13.
- Reads: RUN sees published versions only (rows 5, 8, 9, 23); clone resets owner/visibility and re-validates (row 22); slug is per owner and lookups are visibility-filtered (3.3, 3.4).
- Export: owner-bound random-path download (rows 18, 26, 3.15), header-only JWT, same-origin `status_url`/`download_url`, `write_string` text cells, quantized numeric cells and precision note, error cells empty (3.14). `expect` error object and `result_unit` in 3.11.
- Operations: throttle scopes `report_run` 300/h, `report_preview` 1,800/h (rows 14, 16, 19, 25), `report_publish` 30/h (row 11); 429 body `retry_after_s`; 503 fail-closed; bounded-read 413 + nginx; CORS allow/expose lists with body/query `row_version` fallback (s4).
- `field_retired` is 422 everywhere (1.2). Not applied: none outstanding in this document; settings/nginx edits named here are Phase 3 source work.


---------------------------------------------------------------------------
## Third-pass conditions applied (gate-review-3)

DOCS ONLY; no OPEN DECISION resolved. Normative text is 03 s19.
- s1.3 and rows 1-3, 5, 8, 9: RUN includes `REPORT_BUILDER`/`REPORT_ADMIN`.
- Throttle: rows 10 (restore) and 12 (unarchive) now `report_publish`, consistent with 03 s11 (archive stays `user`).
- Rows 6/11, 3.5, s1.2 403: widening PATCH accepted only from a qualified approver; owner/editor = 403, nothing saved; tests listed.
- 3.15: `download_url` example is the row 26 path; the status endpoint reads status/progress only. 3.4: deterministic `?slug=` ordering `(owner_id, id)` plus optional `owner=`. 503 includes cache `ConnectionError` raised by DRF throttles.
- 3.12/3.14: mandatory "Total of all N groups before HAVING (M shown)" label in UI and Excel when `meta.having_applied`.
- Not applied: none outstanding in this document.
