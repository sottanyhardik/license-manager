# Dynamic Pivot - Phase 2 Frontend Specification

Status: DESIGN ONLY. No source edited. Builds on `01-existing-system-audit.md` (frontend inventory, section 2) and
`02-data-architecture.md` (owner-approved Option B: registry-driven layer over the protected Item Pivot service; the existing
`ItemPivotReport.tsx` page and endpoints stay untouched until golden parity is proven). Routes, methods, payloads, error codes and
envelopes below are ALIGNED to `09-api-contracts.md`, which is the AUTHORITY (see the "Aligned to 09" section at the end); this doc follows 09 s8.1. Field semantics follow `03-query-engine.md` (grain, summable_over, currency, unit, blocked/UNVERIFIED, pre_filters vs row filters vs having). Anything blocked on an unresolved owner decision is marked **OPEN DECISION**.
Frontend facts were read 2026-12-31 on `feature/fix-to-production`.

---------------------------------------------------------------------------
## 0. Ground rules (from the real codebase)

| Topic | What exists | Consequence for this spec |
|---|---|---|
| Stack | React 19, TS strict, Vite, Tailwind v4, shadcn `new-york` in `src/components/ui/*` (alert, badge, button, card, checkbox, dialog, dropdown-menu, input, label, select, separator, sheet, skeleton, sonner, switch, table, tabs, textarea, tooltip) | Reuse only these. No new UI primitive, no visual redesign. |
| Data layer | `@tanstack/react-query` v5 is installed and provided in `main.tsx` (`api/queryClient.ts`: staleTime 30 s, retry 1) and used by `TradeForm`, `ReconciliationIssues`, `LicenseDownloadRequests`, `TaskDrawer`. The old pivot uses raw `api.get` + `useState` + `reportAbortRef` (`ItemPivotReport.tsx:439-512`). | New page uses react-query for definitions/registry/versions; live preview uses a small dedicated hook with `AbortController` (section 6) because debounce + cancel + stale-response guard is simpler explicit than via `useQuery`. |
| HTTP | `src/api/axios.js` (default export `api`, baseURL `/api/`, bearer + refresh, 39 dependants). Read in full for this spec (lines 160-215): the interceptor toasts only network errors, 403, 404 and exhausted GET 5xx retries; it does NOT toast 400/409/413/422/429 or POST/PATCH/DELETE 5xx. axios accepts `{ signal }` (already used `ItemPivotReport.tsx:509`). | No change to `axios.js`. Hooks call `api.get/post/patch/delete`. No per-call suppression flag exists, so 403 `approval_required`/`export_forbidden` and the registry-probe 404 double-toast (see 4.2; 04-OD-15). Local handling of 400/409/422/429/POST-500 is mandatory because the global layer shows nothing for them. |
| Toasts / icons | sonner; lucide-react (house `Icon` wrapper `components/Icon.tsx` maps bootstrap-style names, used by header). | New code: sonner + lucide direct. No `react-toastify`. |
| Auth | `AuthContext`: `isSuperAdmin()`, `hasRole(code)`, `hasAnyRole(codes[])`; superuser passes every role check. `PermissionGate`, `ProtectedRoute requiredAnyRole`. Role lists in `routes/authorizationRoles.ts` (single source of truth). | Add `REPORT_BUILDER_ROLES` there (OPEN DECISION: role code, see 12). |
| Dirty guard | `hooks/useUnsavedChanges.ts` (beforeunload + `guardClose`; in-app route changes NOT blocked because BrowserRouter, no data router). `useConfirmDialog.tsx`, `components/ConfirmDialog.tsx`. | Reuse. Add in-app navigation guard only for the builder's own Cancel/Back controls; document the limitation. |
| Drag reorder | **No dnd library installed** (`grep "dnd\|sortable"` over package.json: none). | Do not add one in v1. Reorder = explicit Move up / Move down buttons + `Alt+ArrowUp/Down` on a focused row (keyboard-first, WCAG 2.5.7 alternative to dragging). Optional pointer drag via native HTML5 DnD is OPEN DECISION (default: no). |
| Large tables | `ui/table.tsx`, `components/DataTable.tsx`, `DataPagination.tsx`. No virtualization lib. | Preview uses server pagination (page size <= 100) so no virtualization needed. |
| Debounce | `hooks/useDebounce.js` (value debounce). | Reuse for the preview trigger. |
| Tests | Vitest 3 + jsdom + `@testing-library` (`vitest.config.ts`, `src/test/setup.ts`); Playwright (`playwright.config.ts`, `e2e/*.spec.ts`, `@axe-core/playwright`, helper `e2e/accessibilityHelpers.ts`, mocks pattern `e2e/consolidationMocks.ts`). | Section 15 follows the same patterns. |
| Protected | `frontend/src/pages/reports/ItemPivotReport.tsx` and its utils/filters are NOT edited. | New code under `src/pages/reports/dynamic/` and `src/features/dynamicReport/`; it may import presentation-neutral helpers but must not modify them. |

---------------------------------------------------------------------------
## 1. Routes and navigation placement

Three audiences (09 s1.3: RUN = existing `ReportPermission` roles plus `REPORT_BUILDER`/`REPORT_ADMIN`; BUILD = RUN roles for reads + `REPORT_BUILDER`/`REPORT_ADMIN` for writes; BUILDER = `REPORT_BUILDER`/`REPORT_ADMIN` for every method incl. GET (inspector, executions); ADMIN = `REPORT_ADMIN` for read AND write (audit, admin list; the first draft's "ADMIN read = REPORT_BUILDER" is gone); superuser passes role checks but not the approver rule). Route params are the integer `{id}`; `slug` is display/lookup only.

| Route | Element | Guard | Audience |
|---|---|---|---|
| `/reports/dynamic` | `DynamicReportList` (saved reports I may see: own + role-shared + all-viewers; classic Item Pivot seeded definition appears with an "Opens classic page" badge) | `ProtectedRoute requiredAnyRole={REPORT_ROLES}` | any report viewer |
| `/reports/dynamic/:id` | `DynamicReportViewer` (read-only run: filters, table, export; no builder panels) | `REPORT_ROLES` | any report viewer |
| `/reports/dynamic/new` | `DynamicReportBuilder` (blank) | `REPORT_BUILDER_ROLES` | user builder |
| `/reports/dynamic/:id/edit` | `DynamicReportBuilder` (loads definition) | `REPORT_BUILDER_ROLES`; extra object check: owner or `can_edit` (server decides, UI hides) | user builder |
| `/admin/reports` | `DynamicReportAdmin` (`GET admin/definitions/`: all definitions incl. soft-deleted, metadata only, owner, status, `needs_migration`; no config of others' PRIVATE definitions, OD-17) | REPORT_ADMIN or superuser (`requireSuperuser` (**OPEN DECISION:** `ProtectedRoute` only takes roles; either add a `requireSuperuser` prop or use `USER_ADMIN_ROLES` plus an in-page `isSuperAdmin()` gate; default = in-page gate + server 403; the old "superuser only" wording is replaced by 09's ADMIN = REPORT_ADMIN) | admin |
| (no separate inspector route) | Inspector is a Sheet inside the builder/viewer (section 6I), BUILD role per 09 rows 19/25; the former superuser-only `/admin/reports/:slug/inspector` page is dropped | n/a | builder |

Notes:
- Add routes in `AppRoutes.tsx` via `lazyLoadWithRetry` like siblings (`AppRoutes.tsx:17-35`). The `/reports/item-pivot` route, `REPORT_CATALOG` entry (`routes/reportCatalog.ts:15`) and `ItemPivotReport` stay unchanged.
- Nav: **do not add a new header top-level.** (1) `REPORT_CATALOG` gets one entry per surface in group "Dynamic reports" (`Report builder` -> `/reports/dynamic`, roles `REPORT_ROLES`), so the `/reports` hub (which renders the catalog) lists it; header "Reports" menu (`AppHeader.tsx:184`) and mobile "Reports" group (`:312`) follow the catalog. (2) "Report builder admin" goes in the existing Admin menu next to "Activity Log" / "Users & Roles" (`AppHeader.tsx:258-262`) gated by REPORT_ADMIN or `isSuperAdmin()`. (3) CommandPalette entries follow the same role lists (`CommandPalette.tsx` already imports from `authorizationRoles`).
- Feature flag: backend flag off => registry endpoint 404 (02 section 8). Frontend treats 404 (`not_found`) on `GET registry/` as "feature not enabled": nav entries are hidden (probe once per session, cached in react-query with `staleTime: Infinity`) and routes render the existing 404 page. No frontend env flag.
- "Create/edit" controls (New, Edit, Save, Save As, Restore, Delete) rendered only when `hasAnyRole(REPORT_BUILDER_ROLES)`; UI hiding is COSMETIC only: the server enforces every role, visibility and field rule (a hidden button is never a control; a REPORT_VIEWER token calling a mutating endpoint must still get 403, which the UI handles gracefully).

---------------------------------------------------------------------------
## 2. File plan (all new; nothing existing edited except 4 one-line wiring edits)

```
frontend/src/
  routes/authorizationRoles.ts            EDIT (+REPORT_BUILDER_ROLES)           one line
  routes/AppRoutes.tsx                    EDIT (+5 lazy routes)                   additive
  routes/reportCatalog.ts                 EDIT (+1 entry)                         additive
  components/AppHeader.tsx                EDIT (+1 admin MenuItem, ADMIN/superuser)     additive
  features/dynamicReport/
    api/
      keys.ts                             react-query key factory
      types.ts                            wire + domain types (section 4)
      useRegistry.ts                      GET registry (fields, ops, formats, engines)
      useDefinitions.ts                   list / get / create / patch(If-Match) / delete / clone
      useLifecycle.ts                     publish / archive / unarchive (CAS, approval_required)
      useExecutions.ts  useAudit.ts       paginated read hooks (09 rows 20, 21)
      useAdminDefinitions.ts              GET admin/definitions/ (row 24)
      useVersions.ts                      list / get / compare (server) / restore {row_version, allow_retired}
      usePreview.ts                       debounced, abortable live preview (section 6)
      useExport.ts                        POST export/ body {format,...} -> blob (200) or task (202)
      useExportTask.ts                    GET export-tasks/{task_id}/ polling
      useInspector.ts                     GET inspect/ (saved) / POST inspect/ (draft); BUILD, redacted
      errors.ts                           parse DRF-dict 400 / {error,detail} 409,422,429,500 -> ApiProblem (4.2)
    state/
      configReducer.ts                    pure reducer over ReportConfig (section 5)
      useBuilderState.ts                  draft + server snapshot + dirty + conflict
      configValidate.ts                   client pre-validation (cheap, advisory)
      expression/
        tokenize.ts parse.ts typecheck.ts pure; mirror of server grammar (section 7)
    components/
      BuilderHeader.tsx                   A
      AvailableFieldsPanel.tsx            B
      FieldDropZonePanel.tsx              C-F generic panel (rows | columns | values | filters)
      FieldChip.tsx                       reorderable item (buttons + Alt+Arrow)
      ValueConfigPopover.tsx              aggregation + format per value
      FilterRow.tsx                       field/op/value editor, registry-driven
      CalculatedFieldEditor.tsx           G
      PreviewPane.tsx                     H
      ValidationSummary.tsx
      QueryInspectorSheet.tsx             I (BUILD role, read-only)
      VersionHistorySheet.tsx             J
      VersionCompareDialog.tsx
      ConflictDialog.tsx                  409 `conflict` UX
      ProblemPanel.tsx                    422 domain problems + 500 correlation id (error_id)
      FieldMetaBadges.tsx                 grain / unit / currency / blocked / UNVERIFIED badges
      UnverifiedBanner.tsx                non-removable banner from meta.unverified
      PublishDialog.tsx                   gate report + approval_required panel
      ExecutionsSheet.tsx  AuditSheet.tsx
      SaveAsDialog.tsx  ExportMenu.tsx
  pages/reports/dynamic/
    DynamicReportList.tsx  DynamicReportViewer.tsx  DynamicReportBuilder.tsx
    DynamicReportAdmin.tsx
    *.test.tsx
frontend/e2e/dynamic-report-builder.spec.ts   (+ mocks in e2e/dynamicReportMocks.ts)
```
Reuse list: `ui/{button,card,dialog,sheet,tabs,select,input,label,badge,table,checkbox,switch,tooltip,skeleton,alert,dropdown-menu,separator,textarea}`, `components/{PageHeader,EmptyState,ErrorScreen,DataPagination,ConfirmDialog,PermissionGate,DebouncedSearchInput,DateRangeFilter,AsyncSelectField}`, `hooks/{useDebounce,useUnsavedChanges,useConfirmDialog,useSubmitLock}`, `utils/documentDownload.ts`. `AsyncSelectField` (company pickers, `endpoint="masters/companies/"`) is reused for the `params` pre-filters so the dynamic page offers the same filters as the classic page (same query-string names, 02 section 6).

Sizing: each component target <= 250 lines; `DynamicReportBuilder.tsx` composes only.

---------------------------------------------------------------------------
## 3. Component tree

```mermaid
flowchart TD
  R[AppRoutes] --> B[DynamicReportBuilder page]
  B --> S[useBuilderState: draft, snapshot, dirty, conflict]
  B --> A[BuilderHeader  A]
  B --> L[Left column: AvailableFieldsPanel  B]
  B --> M[Middle: Layout tabs]
  M --> P1[FieldDropZonePanel rows  C]
  M --> P2[FieldDropZonePanel columns  D]
  M --> P3[FieldDropZonePanel values  E]
  M --> P4[FieldDropZonePanel filters  F]
  M --> CE[CalculatedFieldEditor  G]
  B --> PV[PreviewPane  H]
  B --> QI[QueryInspectorSheet  I BUILD]
  A --> PB[PublishDialog + approval_required panel]
  A --> EA[ExecutionsSheet / AuditSheet]
  B --> UB[UnverifiedBanner + FieldMetaBadges]
  B --> PP[ProblemPanel 422 / 500 error_id]
  A --> VH[VersionHistorySheet] --> VC[VersionCompareDialog]
  A --> SA[SaveAsDialog]
  A --> EX[ExportMenu]
  B --> CF[ConflictDialog 409]
  S --> RG[useRegistry]
  S --> DF[useDefinitions]
  PV --> UP[usePreview debounce + AbortController]
  QI --> UI[useInspector]
  PB --> LC[useLifecycle]
```

Layout (no redesign; existing Card + grid): desktop >= 1280: three columns `[fields 280px | layout panels 1fr | preview 1fr]`, preview below panels at 1024-1279, single column stack with `Tabs` (Fields / Layout / Preview) below 768 (section 14).

---------------------------------------------------------------------------
## 4. Types and wire contract (aligned to 09; 09 is the AUTHORITY)

Base path `/api/reports/dynamic/` (09 s1.1; `api` baseURL is `/api/`, so hooks call `reports/dynamic/...`). `{id}` = integer definition pk in every route; `slug` is only an attribute, unique per owner (list lookup `GET definitions/?slug=`, resolved inside the caller-visible set; the UI never treats a slug hit as proof another user's report exists); the frontend routes use `:id` too (section 1). Config shape is exactly the 03 s2 / 09 s3.3 `config` block (`schema_version`, `engine`, `source`, `params`, `rows`, `columns`, `values`, `filters`, `sorting`, `grouping`, `calculations`, `pagination`, plus `having`). The frontend never invents field keys; every key must exist in the registry payload. Money/quantity values arrive as Decimal **strings**; never convert to JS number for arithmetic.

```ts
// features/dynamicReport/api/types.ts (shapes from 09 s3.1-3.17)
type FieldType = 'string' | 'int' | 'decimal' | 'date' | 'bool';   // = 03 s3.2 FieldSpec.type (no 'integer'/'boolean'/'enum')
interface RegistryField {                       // GET registry/fields/ (09 s3.2); forbidden fields are OMITTED, not flagged
  key: string; label: string; type: FieldType; kind: 'dimension' | 'measure' | 'flag';
  unit?: 'qty' | 'cif' | 'price' | 'pct' | 'ratio' | 'count' | 'none'; dp?: number;   // semantic class only (03 s3.2); no physical unit
  grain?: string; summable_over?: string[];     // [] / absent = never summable (unit_price, pct, ratio, floored cells)
  currency?: 'FC' | 'INR' | 'none';              // qty/pct/ratio/count are 'none'
  allowed_aggs?: string[]; filterable: boolean; sortable: boolean; groupable: boolean;
  protected?: boolean; status: 'active' | 'blocked_open_decision' | 'deprecated' | 'retired';   // 'retired' is a 03 s3.2 status (tombstone)
  blocked_by: string[];                         // OD ids, e.g. ['OD-05']
  known_issues: string[];                       // e.g. ['F-05']
  usable: boolean | 'draft_only'; export_allowed: boolean; unverified?: boolean;
}
interface RegistryInfo {                        // GET registry/ (09 s3.1)
  registry_hash: string; classifier_registry_version: string; schema_version_max: number;
  flags: { user_formulas_enabled: boolean };
  engines: { key: string; label: string; sources: string[]; prefilter_params: string[] }[];
  sources: { key: string; label: string; grain: string; mandatory_predicates: string[]; driver_key: string }[];
  open_decisions: { id: string; title: string; state: string; blocks_fields: string[] }[];
}
interface DefinitionHeader { id: number; slug: string; name: string; status: 'draft'|'published'|'archived';
  visibility: string; engine: string; is_system: boolean; owner: {id:number; username:string};
  row_version: number; head_version_no: number; published_version_no: number | null; modified_on: string; needs_migration?: boolean }
interface Definition extends DefinitionHeader { config: ReportConfig }       // GET definitions/{id}/ + ETag
interface RunResponse {                         // 09 s3.12: StandardPagination keys + columns/groups/totals/meta
  count: number; next: string|null; previous: string|null; page_size: number; total_pages: number; current_page: number;
  columns: { key: string; label: string; type: string; unit?: string; dp?: number; pin?: 'left'; pivot_value?: string }[];
  results: Record<string, string | { value: string | null; display?: string; error?: string }>[];
  groups?: unknown[]; totals?: Record<string, string>;
  meta: { definition_id: number|null; version_no: number|null; registry_hash: string; generated_at: string; cache_hit: boolean;
          duration_ms: number; omitted_fields: string[]; calc_errors: Record<string, number>; known_issues: string[];
          unverified: boolean; blocked_fields: string[]; execution_id?: number; preview?: boolean; truncated?: boolean;
          semantics_policy?: Record<string, string> };
}
```
The classic seeded definition (`engine=item_pivot_legacy`) returns the verbatim legacy envelope plus `meta`, no pagination (09 s3.12); the viewer opens the classic page for it (section 13), so the generic renderer never receives it.

### 4.1 Hook-to-endpoint table (every row is a 09 catalogue row)

| Hook | Method + path | 09 row | Notes |
|---|---|---|---|
| `useRegistry` | GET `registry/` | 1 | RUN. `staleTime` 5 min; 404 = feature flag off |
| `useRegistryFields` | GET `registry/fields/?source=&kind=&q=&page=` | 2 | paginated (`StandardPagination`); 400 on unknown `source` |
| `useDefinitions.list` | GET `definitions/?status=&engine=&owner=me\|id&q=&slug=&page=` | 3 | row = header without `config` |
| `useDefinitions.create` | POST `definitions/` `{name, slug, visibility, config, change_note}` | 4 | 201 draft v1, `row_version: 1`, `ETag`, `Location` |
| `useDefinitions.get` | GET `definitions/{id}/` | 5 | 200 + `ETag: "<row_version>"`; `If-None-Match` -> 304 for polling |
| `useDefinitions.save` | **PATCH** `definitions/{id}/` header `If-Match: "<row_version>"` (or body `row_version`) + `{name?, visibility?, config?, change_note?}` | 6 | `config` replaces the whole block (not a merge). `PUT` is 405 and is never used. 400 `row_version_required` if neither given |
| `useDefinitions.remove` | DELETE `definitions/{id}/` header `If-Match` (no body) | 7 | 204; 409 `state_conflict` for `is_system` |
| `useVersions.list/get` | GET `definitions/{id}/versions/`, `.../versions/{n}/` | 8, 9 | immutable |
| `useVersions.restore` | POST `definitions/{id}/versions/{n}/restore/` body `{row_version, allow_retired}` | 10 | `allow_retired` is a BODY field only. 201 new DRAFT; 422 `retired_fields_on_restore` `{fields}` |
| `useVersions.compare` | GET `definitions/{id}/versions/compare/?from=&to=` | 23 | server structural diff; client `diffConfigs` is only a fallback for draft-vs-server (unsaved side) |
| `useLifecycle.publish` | POST `definitions/{id}/publish/` `{row_version, version_no, config_sha256}` | 11 | see 6A and 4.3 |
| `useLifecycle.archive / unarchive` | POST `definitions/{id}/archive/` , `.../unarchive/` `{row_version}` | 12 | unarchive re-runs the gate and approver rule |
| `useDefinitions.clone` (Save As) | POST `definitions/{id}/clone/` | 22 | new draft, `cloned_from`; BUILD write. For an UNSAVED draft Save As = `create` with the draft config |
| `validate` | POST `validate/` `{config}` | 13 | 200 `{valid, normalised_config, warnings[], omitted_fields[], blocked_fields[]}`; invalid config = **400** DRF shape |
| `useFormulaValidate` | POST `formulas/validate/` `{source, calculations[], sample}` | 14 | scope `report_preview` |
| `useRun` (viewer) | **POST** `definitions/{id}/run/` `{version, runtime_params, runtime_filters, sorting, page, page_size, refresh}` | 15 | read-intent POST, RUN role. No GET form. `version`: `published` (default) / `head` (BUILD) / integer; `refresh` needs BUILD |
| `usePreview` | POST `preview/` `{config, runtime_params, page, page_size}` | 16 | BUILD; scope `report_preview` (1,800/h) + concurrency cap; skip the request when the config hash is unchanged; never put config in a query string |
| `useExport` | **POST** `definitions/{id}/export/` `{format:'xlsx', version, runtime_params, runtime_filters, sorting}` | 17 | 200 file (<= 5,000 rows) with headers `X-Report-Version`, `X-Execution-Id`; 202 `{task_id, status_url}` for larger. No `?format=`, no GET |
| `useExportTask` | GET `export-tasks/{task_id}/` | 18 | `{status: PENDING\|STARTED\|SUCCESS\|FAILURE, progress, download_url, error}`; poll; 404 = another user's task. `download_url` is the same-origin owner-checked path `export-tasks/{task_id}/download/` (09 row 26); the client refuses an absolute or cross-origin `status_url`/`download_url` before using it, and fetches it as an authed blob (below) |
| `useInspector` | GET `definitions/{id}/inspect/?version=` ; POST `inspect/` `{config}` for an unsaved draft | 19, 25 | **BUILD** (not superuser-only); redacted for every role. `?preview/?inspect=1` does not exist |
| `useExecutions` | GET `definitions/{id}/executions/?status=&user=&date_from=&date_to=&page=` | 20 | ADMIN all rows; BUILD own rows only |
| `useAudit` | GET `definitions/{id}/audit/?page=` | 21 | ADMIN |
| `useAdminDefinitions` | GET `admin/definitions/?status=&owner=&deleted=&page=` | 24 | REPORT_ADMIN / superuser; metadata only, no `config` of others' PRIVATE definitions (OD-17) |

Auth for downloads: header bearer via `openAuthedFile`, never `?access_token=` (07 F12; the server also rejects query tokens on `export-tasks/`, which `core/authentication.py` would otherwise accept because the path contains `export`). Because export is a POST with a JSON body, `useExport` posts through `api` with `responseType: 'blob'` and hands the blob to the existing download helper; it must not re-implement token handling (verify the helper accepts a blob/POST variant at implementation; if not, a small local helper in `useExport.ts` without editing `documentDownload.ts`).

### 4.2 Error contract (09 s1.2; replaces the old `{code,message,errors[{path}]}` assumption)

Two shapes only; `errors.ts` normalises them into one `ApiProblem` for the UI:

| HTTP | Body | UI handling |
|---|---|---|
| 400 | DRF nested dict, e.g. `{"config": {"values": [{"field": ["Unknown field ..."]}], "filters": {"items": [{"value": ["Decimal expected."]}]}}}`, or `{error, detail}` with `row_version_required`, `field_forbidden`, `invalid_params`, `page_out_of_range`, `filter_on_calc` | Walk the nested dict into config paths (`config.values[0].field` -> `values[0].field`) and attach to the exact chip/row/filter; `error` codes -> Alert with `detail`. Used for field-level form errors |
| 401 | DRF default | handled by `axios.js` refresh (GETs only; POST/PATCH do not replay, user retries) |
| 403 | DRF `permission_denied`, or `{error: 'export_forbidden' \| 'approval_required', detail}` | `approval_required` -> approval panel (6A); `export_forbidden` -> disabled Export with reason; plain 403 -> permission message |
| 404 | `{error: 'not_found'}` | not visible, deleted, or flag off (no existence leak): "not found"; never "forbidden" wording |
| 409 | `{error: 'conflict', detail, current_row_version, current_version_no}` OR `{error: 'state_conflict', detail}` (slug taken, archived/system definition, `detail: "draft_changed"` on publish hash mismatch) | **`conflict`** -> ConflictDialog (section 9); the body is NOT the server definition: the client re-GETs `definitions/{id}/`. **`state_conflict`** -> Alert with `detail`; no dialog |
| 413 | `request_too_large` | "Report definition too large (64 KB limit)"; do not retry |
| 422 | `{error, detail, ...extras}`: `formula_invalid` (`key`, `position`, `message`), `formula_cycle` (`cycle[]`), `reserved_name`, `grain_violation`, `unit_mismatch`, `currency_mismatch`, `field_blocked_open_decision` (`fields`, `blocked_by`), `publish_test_failed` (`gate`), `result_too_large` (`limit`, `actual`, `hint`), `timeout`, `field_retired` (422 in EVERY context incl. save, not a 400 field error), `retired_fields_on_restore` (`fields`) | "Explain this problem" panel (ProblemPanel), NOT field-level red text. Formula codes attach to the calculation `key`; others show extras |
| 429 | `throttled` / `too_many_running` / `busy` + `Retry-After` header AND `retry_after_s` in the body | countdown from the header, else `retry_after_s` (the header is unreadable cross-origin unless the server exposes it, 09 s4); auto-retry disabled (6H) |
| 503 | `{error: 'service_unavailable', detail}` (Redis down: the server fails closed and ran nothing) | generic Alert "Reporting is temporarily unavailable"; no auto-retry |
| 500 | `{error: 'internal_error', detail (generic), error_id}` | generic Alert + **correlation id** (`error_id`) with a copy button; never `str(e)` |

Rules: save-time 400 = DRF shape; V10 formula errors are 422 on EVERY save including drafts; blocked-field use (V11) is 422 only at publish/export/unarchive, so drafts may save and preview blocked fields (flagged `meta.unverified`) (09 s1.2 timing rule).

**Toast suppression (read from `src/api/axios.js:160-215`, not assumed).** The response interceptor toasts only: network error (no response), **403** ("Access denied..."), **404** ("Resource not found."), and exhausted 5xx retries on replay-safe (GET) requests. It does NOT toast 400, 409, 413, 422 or 429, and does not toast a 5xx on POST/PATCH/DELETE (not replay-safe, no retry). Consequences: (a) 409/422/400/429 need no suppression, the hooks render them locally; (b) **403 `approval_required` / `export_forbidden` and the registry-probe 404 (feature flag off) WOULD double-toast** with the local UI. No per-call suppression flag exists in `axios.js`, and it is not edited (39 dependants). Mitigation: avoid provoking them (hide controls by role first; probe the registry once) and accept one generic toast alongside the local panel; if the duplicate is unacceptable a flag in `axios.js` needs a separate blast-radius pass (04-OD-15). (c) POST 500s (run/preview/export) produce no toast, so the local Alert with `error_id` is the only feedback and must always render.

### 4.3 Optimistic locking (09 s4)
`If-Match: "<row_version>"` (quoted strong ETag; bare integer tolerated). Required on PATCH, DELETE, restore, publish, archive, unarchive (via header or body `row_version`; DELETE: header or `?row_version=<n>`). Cross-origin (Vite dev, any split prod) needs `If-Match`/`If-None-Match` in the server's CORS allow list and `ETag`/`Retry-After` in its expose list (09 s4); the body/query fallbacks keep the contract working without them. Every response returns the new `row_version` and `ETag`; store it as `baseRowVersion`. Stale -> 409 `conflict` (section 9). Retry after success with the same `row_version` is a 409, never a duplicate version, so Publish/Archive buttons lock via `useSubmitLock` while in flight.

### 4.4 Numeric and presentation rules
Values are Decimal strings plus server `display`; the client only displays `display` (or formats the string with registry `dp`), never `Number()` for sums or re-derivation. Calc error cells arrive as `{value: null, error: 'div_zero'}` and render as a muted "error: div by zero" text (never as 0 or blank). Excel export is separate and server-built (6A Export).
---------------------------------------------------------------------------
## 5. State model

Single `useBuilderState(slug?)` hook (reducer + selectors); no global store.

```ts
interface BuilderState {
  snapshot: { definition: Definition; config: ReportConfig } | null; // last server-confirmed (version N)
  draft: ReportConfig;                  // what the user is editing (always valid JSON shape, maybe semantically invalid)
  meta: { name: string; visibility: Visibility; changeNote: string };
  baseRowVersion: number | null;        // row_version from GET definitions/{id}/ ETag; sent as If-Match "<n>" on PATCH/DELETE/restore/publish/archive
  baseVersionNo: number | null;         // version_no the draft was forked from
  dirty: boolean;                       // derived: deepEqual(draft, snapshot.config) === false (canonical-sorted compare) || meta changed
  saveStatus: 'idle'|'saving'|'conflict'|'error';
  conflict: { current_row_version: number; current_version_no: number; server: Definition | null } | null; // server filled by re-GET after 409 `conflict`
  selection: { panel: 'rows'|'columns'|'values'|'filters'|'calculated'|null; index: number|null };
  validation: { client: FieldError[]; server: FieldError[]; problems: ApiProblem[] }; // server = 400 DRF dict by path; problems = 422 domain errors (ProblemPanel)
  previewParams: { page: number; pageSize: number };           // not part of config, not dirty
}
```
Actions (pure reducer, unit-tested): `LOAD(definition)`, `ADD_FIELD(panel, key, index?)`, `REMOVE(panel, i)`, `MOVE(panel, from, to)`, `SET_VALUE_AGG(i, agg)`, `SET_FORMAT(i, fmt)`, `SET_LABEL(i, label)`, `ADD_FILTER/UPDATE_FILTER/REMOVE_FILTER`, `SET_SORT`, `SET_PARAM(k, v)`, `ADD_CALC/UPDATE_CALC/REMOVE_CALC`, `SET_META`, `RESET` (draft := snapshot.config), `SAVED(definition)` (snapshot := server, baseRowVersion := server.row_version, dirty := false), `CONFLICT({current_row_version,current_version_no})`, `CONFLICT_LOADED(server)` (after re-GET), `ADOPT_SERVER` (discard draft, take server), `SET_PAGE`.

Rules:
1. `dirty` compares canonical JSON (keys sorted, defaults filled) so reorder-then-undo returns to clean. `useUnsavedChanges(dirty)` wires beforeunload and `guardClose` on Back/Cancel.
2. Placement legality is enforced in the reducer against the registry: a field can enter rows/columns only if `groupable`, a filter only if `filterable`, sorting only if `sortable`; value aggregations only from `allowed_aggs` AND the grain/unit/currency rule (6C-F: advisory mirror of 03 V7; server 422 `grain_violation`/`unit_mismatch`/`currency_mismatch` is authoritative); a `calc.*` field is rejected in row `filters` (server 400 `filter_on_calc`; use `having`). Illegal drops are rejected with an `aria-live` message, not silently ignored.
3. When `registry_hash` differs from the version's `registry_hash`, show a non-blocking Alert "Registry changed since this version was saved"; retired/deprecated fields render with a `Retired` Badge and an error on the chip (02 section 7: never silently dropped). `needs_migration` definitions open with all affected paths pre-flagged.
4. Draft is mirrored to `sessionStorage` (`dynrep:draft:<slug|new>`) on every change (debounced 500 ms) and offered for recovery on next open (survives accidental tab close; not shared across users because sessionStorage is per tab). OPEN DECISION: whether drafts should also be server-persisted (default: no, YAGNI).
5. Preview params (`page`, `pageSize`) and the inspector are view state, never dirty.
6. Server snapshot refetch policy: `useDefinitions.get` has `refetchOnWindowFocus: false` while `dirty` to avoid clobbering; the re-GET runs on 409 `conflict` and may use `If-None-Match` (304) for cheap polling.

---------------------------------------------------------------------------
## 6. Sections A-L

### A. Header (`BuilderHeader`)
Content: breadcrumb (`Reports / Report builder / <name>`), editable name (Input, required, 3-100 chars), visibility Select (values per 09: `PRIVATE`, `ROLE:<GROUP>`, all-report-viewers; OPEN DECISION: sharing model, 02 s13; choosing wider than PRIVATE shows the approval hint, 6K), status Badge (draft/published/archived), version badge (head `v7`, published `v6`; `row_version` visible to admin only), dirty Badge ("Unsaved changes"), `needs_migration` badge, UNVERIFIED badge when the last preview had `meta.unverified`.
Actions (left to right) with states:

| Button | Enabled when | Behaviour |
|---|---|---|
| Save | builder role (author or ADMIN), `dirty`, no blocking client errors, not saving, not archived/system | optional change-note (inline Input in Save popover, <= 200 chars); `PATCH definitions/{id}/` with `If-Match: "<baseRowVersion>"` and the whole `config`; success -> `SAVED`, sonner "Saved as draft v8" (a save never publishes); disabled+spinner while saving (`useSubmitLock`) |
| Save As | builder role | `SaveAsDialog` (name, visibility) -> `POST definitions/{id}/clone/` (saved) or `POST definitions/` with the draft config (unsaved) -> navigate to new `/{id}/edit` |
| Publish / Archive | saved, not dirty, author or ADMIN | `PublishDialog` and archive/unarchive confirm (6K); 403 `approval_required` approval panel |
| Executions / Audit | BUILD (own rows) / ADMIN | `ExecutionsSheet`, `AuditSheet` (6L) |
| Reset | `dirty` | ConfirmDialog "Discard unsaved changes?" -> `RESET` |
| Version history | definition saved | opens `VersionHistorySheet` (section 8) |
| Export | definition saved AND no unsaved changes (else prompt "Save to export" - exports always cite a saved version, 02 s3 `ReportExecutionLog`) | ExportMenu (xlsx only; PDF is deferred, a body `format` other than xlsx returns 400; OPEN DECISION 02 s13): `POST definitions/{id}/export/` `{format:'xlsx', version, runtime_params, runtime_filters, sorting}`. 200 = file download (note `X-Report-Version`/`X-Execution-Id` headers surfaced in the toast); 202 = poll `GET export-tasks/{task_id}/` (progress, then `download_url`: the same-origin owner-checked `.../download/` path fetched as an authed blob, not protected media); 403 `export_forbidden` = menu disabled with reason (evaluated BEFORE 422, so a caller without export rights never sees blocked-field errors); 422 `field_blocked_open_decision` = ProblemPanel; 429 = throttle message (export scope 100/h). Help text: "Excel cells are numeric (Decimal with number format); totals use unrounded values; a calculation error (and any aggregate containing one) leaves the cell empty with a status comment; text cells are written as strings, so `=`/`+`/`-`/`@`-leading text is safe and no apostrophe is added; numeric cells hold the dp-quantized value (Excel doubles: a sum of displayed cells may differ from the total by a sub-unit); a draft/UNVERIFIED export carries an UNVERIFIED banner row." The classic export path is unchanged for the legacy definition. |
| Preview | always | toggles preview pane focus on mobile; on desktop "Refresh now" bypasses the debounce (see Refresh) |
| Refresh | always | viewer: `run/` with `refresh: true` (BUILD only, else plain re-run); builder preview: plain re-run (`preview/` never uses the shared cache) |
| Inspector | builder role (BUILD, 09 rows 19/25; not superuser-only) | opens `QueryInspectorSheet` |

Overflow: below 1024 px, Save stays visible; others collapse into a `dropdown-menu` ("More").
Viewer variant (`DynamicReportViewer`): header shows name, published version, Refresh, Export, and a link "Edit" (builder role and author/ADMIN; hint only, the server decides). The viewer runs `POST run/` (`version: 'published'`); a definition with no published version returns 404 for non-authors, rendered as "not available".

### B. Available fields panel (`AvailableFieldsPanel`)
- Source: `useRegistryFields()` (`GET registry/fields/`, paginated; the hook loads all pages for the field palette); zero hardcoded keys (grep guard test: no string literal matching a registry key outside fixtures).
- Search (`DebouncedSearchInput`, matches label, key; server-side via `registry/fields/?q=` when paginated), source/kind filters (Select, `source=`/`kind=`), type filter chips (string/number/date...), "Show retired" toggle off by default, "Only unused" toggle.
- Row: label, type icon, and `FieldMetaBadges` (text + icon, never colour only): **grain** Badge (e.g. `cell`, `licence`) with tooltip "Summable only across: {summable_over}" (empty `summable_over` = "Never summable", replaces the old Sigma/additive marker and 03's removed boolean `additive`); **unit** Badge (`qty`, `ratio`...); **currency** Badge (`FC` / `INR`; none shown for non-money); `calculated` marker; `Deprecated`/`Retired` Badge; and status badges: **Blocked** (`status: blocked_open_decision`, tooltip lists `blocked_by` OD ids; `usable: "draft_only"` => "Draft only: cannot publish or export", `export_allowed: false`), **UNVERIFIED** (`unverified: true`), and `known_issues` chips (e.g. F-05). Tooltip/popover shows `allowed_aggs`, filter/sort/group capability and the issue list (all from 09 s3.2). Fields the caller may not use are simply absent (09 omits them).
- Blocked/UNVERIFIED fields stay selectable for drafts (09 s1.2: drafts may save and preview them) but adding one raises the **drafts warning** (below) immediately; "Hide blocked fields" toggle on by default is OPEN (default off, visibility is safer than silent omission).
- Action per field: `Add to` dropdown menu listing only the panels the field's `roles` permit (keyboard friendly; the primary alternative to drag). Double-click / Enter = add to its default panel (dimension -> rows, measure -> values).
- Fields already used show a check; adding twice to a panel disallowed except values (same measure with different aggregation allowed only if `aggregations` has >1 entry).
- Empty search -> EmptyState "No fields match"; registry loading -> Skeleton rows; registry error -> Alert with Retry.
- Virtualization not required (registry expected < 300 fields); revisit if registry > 500.

### C-F. Rows / Columns / Values / Filters panels
One `FieldDropZonePanel` driven by `panel` prop; shared `FieldChip`.

- **Rows / Columns**: ordered chips (label, remove X, Move up/down, drag handle omitted v1). Only fields with that role. Per chip: optional label override (rendered as text), sort (asc/desc, `nulls`) in rows panel via `sorting`, "Subtotals"/"Grand total" switches bound to `grouping.subtotals`/`grouping.grand_total`, `grouping.by` picker limited to `groupable` fields whose grain is compatible (03: grouping by non-service keys needs a registry-declared compatible grain; otherwise 422).
- **Values**: chip + `ValueConfigPopover`: aggregation Select limited to `allowed_aggs`. **Grain/unit/currency guard (advisory mirror of 03 V7, server authoritative):** `sum` is offered only when the effective group-by collapses nothing outside `summable_over` (e.g. a `cell.*` measure sums only when grouping includes the service bucket / `licence.number` as its `summable_over` says); `unit_price`, percentages and ratios offer no Sum (empty `summable_over`); mixing fields of different `unit` or different `currency` in one value, calculation or +/- is blocked in the UI with an inline reason ("Cannot add qty to ratio", "Cannot combine FC and INR; no rate rule approved"), and the rejected placement is announced via `aria-live`. If the server still returns 422 `grain_violation` / `unit_mismatch` / `currency_mismatch` the ProblemPanel shows it. `first` is not an aggregation (removed in 03). Group-level ratios are recomputed server-side from sums, never averaged (no UI averaging of pct/ratio). Format dp comes from registry `dp`/`format` (qty 3 dp, money 2 dp, D-F), not hardcoded. Values arrive as Decimal strings.
- **Filters**: three DISTINCT panels, labelled so they cannot be confused (03 s5.3, F7): (1) **Scope (pre_filters)**, the `params` block: the only narrowing that reaches the protected service, including the Financial `min_balance`; it drives cost and the real population. (2) **Row filters** (`filters`): applied to projected rows BEFORE calculations/grouping, registry fields only; a filter on `calc.*` is rejected (400 `filter_on_calc`), so `calc.*` fields are not offered here; row filters on `cell.*`/`item.*` combined with licence-grain measures are rejected 422 `grain_violation`, shown in the ProblemPanel with the hint "licence totals would not equal the sum of the filtered cells". Helper text: "Row filters do not change which licences are fetched; they filter rows before grouping." (3) **Having** (`having`, post-calculation / post-group filter): offered fields are `calc.*` and group aggregates; helper text: "Applied after calculations and grouping." The Customs-style `licence.customs_balance_cif` field is labelled "Customs-style balance (not the min-balance filter)" and a row filter on it shows a note that the Scope `min_balance` uses the Financial balance (OD-08, F-01). `FilterRow` = field Select (fields with `filterable`) -> operator Select (operators by field type per 03 s2: string eq/ne/in/not_in/contains/startswith, decimal/int eq..between/in, date ...) -> value editor chosen by field type: string = Input; integer/decimal = number Input; date = date Input / `DateRangeFilter` for `between`; enum = Select/multi from `enumValues`; boolean = Switch. Operators needing no value (`is_null`) hide the editor; `between` renders two inputs; `in` renders tag input. Changing field resets operator/value if invalid (reducer). AND list per 02 s6; `in` lists respect the server max-length cap (400 on excess).
- **Scope filters** (`params`): company include/exclude (`AsyncSelectField`), licence status, expiry range, min balance, norm, purchase status, licence numbers - same names as the registry's `engines[].prefilter_params` (`license_status`, `min_balance`, `sion_norm`, `company_ids`, `exclude_company_ids`, `purchase_status`, `expiry_date_from/to`), with option hooks from `ItemPivotFilters.tsx` (`usePurchaseStatusOptions`, `useMasterOptions`). `licence numbers` is NOT offered: it is not in the `params` allow-list (OD-16 undecided). Shown as a collapsible Card "Scope (pre-filters)" above row filters. At run time only keys in the definition's `params` allow-list may be overridden via `runtime_params` (else 400 `invalid_params`).
- Each panel header shows count vs limit ("Columns 12 / 200") and a keyboard hint. Empty panel: dashed placeholder text "Add a field from the left" with an `Add field` button that focuses the fields search.
- Errors: path-addressed (`columns[2].field`) render under the chip with `role="alert"` summary count in the panel header.

Keyboard reorder (all panels): chip is a focusable `li` in a `ul` with `aria-roledescription="sortable item"`; `Alt+ArrowUp/Down` moves; `Delete` removes (with undo toast, 5 s); `Enter` opens config popover; position announced via a polite live region ("Bal Qty moved to position 2 of 6"). Move up/down buttons are always visible (not hover-only) for pointer/touch users.

### G. Calculated-field editor (`CalculatedFieldEditor`)
**OPEN DECISION: v1 ships with `calculations: []` empty (02 s6, s13 proposal "no"; OD-11).** If the owner approves user formulas, this section applies; if not, the tab is hidden and only built-in calculated registry fields (`calc.*`) appear in B. The editor is designed so it can ship dark behind `registry.flags.user_formulas_enabled`.

- List of calculated fields (name, expression preview, result type, status icon) + "New calculated field". Edit in a Sheet/Dialog: name (identifier-safe, unique, not colliding with registry keys), label, result type (inferred, read-only), format, expression `Textarea` (monospace, `spellCheck=false`, `aria-describedby` to error list).
- **Formula grammar** (authoritative: 03 s8; server returns 422 `formula_invalid`/`formula_cycle`/`reserved_name`; V10 errors are raised on EVERY save, not only publish; mirrors server grammar; server is authoritative, 02 s6 "whitelisted expression grammar over registry field keys, no eval/SQL"): numeric/string/boolean/date literals; field references by registry key, written `[licence.number]` or bare `cell.balance_qty`; operators `+ - * / ( )`, comparisons, `and or not`; functions from `registry.functions` only (from 03 s8, e.g. `round, abs, min, max, if, coalesce`); identifiers are registry keys with dots (`cell.balance_qty`, `calc.x`) and keywords such as `if`/`null` are not identifiers; keys `used*`, `balance*`, `available*` are RESERVED (422 `reserved_name`); `%` has the Decimal semantics fixed in 03 s8; no assignments, loops, attribute access, indexing, string concatenation beyond a declared `concat`, no unknown identifiers. Max length (e.g. 500 chars) and depth from `registry.limits`. Division by zero yields an error VALUE (`div_zero`), distinct from null, propagating through arithmetic (03 s8 GATE-B6); results arrive as `{value:null, error:'div_zero'}` and `meta.calc_errors[key]` gives the count, rendered as "n rows with errors" in the meta strip and as muted error cells (04-OD-4 stays open only for UX wording, not semantics).
- Authoring aids: field autocomplete (typing `[` or Ctrl+Space lists registry fields filtered to numeric/value-capable), function help popover, "Insert field" button (keyboard alternative), inline token highlighting is OPTIONAL (v1: plain Textarea + error list; no new editor library).
- Validation pipeline: (1) client `tokenize -> parse -> typecheck` (pure, instant, advisory) for squiggle-free messages with line/column (`"Unknown field 'cell.balanc_qty'. Did you mean 'cell.balance_qty'?"`, `"Type mismatch: string + decimal"`, `"Function 'exec' is not allowed"`); (2) debounced `POST formulas/validate/` (09 row 14, scope `report_preview`) for the authoritative result: `inferred_unit`, `inferred_currency`, `depends_on`, `warnings` (`possible_div_zero` with sample counts), per-test pass/fail, `sample_error_rate`, `evaluation_order`; errors map 422 `formula_invalid` `{key, position, message}` to the editor position, `formula_cycle` `{cycle[]}`, and `grain_violation`/`unit_mismatch`/`currency_mismatch` to the ProblemPanel. The editor shows inferred unit/currency badges and cannot create a calculation that mixes units/currencies or re-derives reserved `used`/`balance`/`available` names. Formulas are also gated by `registry.flags.user_formulas_enabled`; when false, 422 `formula_invalid` + `detail: "user formulas disabled"` and the tab stays hidden (OD-11). Calc results are filtered only via `having`. Server errors override client; show both sources distinctly. Errors listed with `role="alert"` under the field and mirrored into `ValidationSummary`.
- Dependency safety: deleting a field that a calculation references -> block with explanation listing dependents; cycles rejected (error "Circular reference: a -> b -> a").
- A calculated field behaves as a value (or filter/row field if the registry says so) once valid; invalid ones stay in the draft but block Save and are skipped by Preview (preview shows "1 calculated field skipped").
- Security: expression text is treated as data only; never `eval`, `Function`, `dangerouslySetInnerHTML`; errors are rendered as text.

### H. Live preview (`PreviewPane`, `usePreview`)
Behaviour:
1. Trigger: any change in a *preview-relevant* slice of `draft` (columns, layout, filters, sort, params, calculated) -> `useDebounce(draft, 1500 ms)` and skip when the config hash is unchanged since the last request; plus manual Refresh; page/pageSize change fires immediately. Metadata (name, visibility, note) does not trigger.
2. Pre-flight: if client validation has blocking errors, do NOT call the server; show ValidationSummary ("Fix 2 issues to preview").
3. Request: `POST preview/` with `{config, runtime_params, page, page_size}` (09 row 16; BUILD; throttle `report_preview` 1,800/h + per-user concurrency cap; aborted requests still count server-side; preview, `formulas/validate` and `POST inspect/` also spend the shared `user` 3,000/h budget, 03 s11); `AbortController` per request; a new trigger aborts the previous in-flight one; `request id` counter ignores late responses even if abort fails; `useEffect` cleanup aborts on unmount. Aborted requests are not errors (match `axios.isCancel`/`CanceledError`, same pattern as `ItemPivotReport.tsx:493-512`).
4. Rendering: `ui/table` with sticky header + first columns pin (reuse the sticky approach covered by `e2e/item-pivot.sticky.spec.ts`; **do not copy the 1951-line renderer**; the preview renders the generic `RunResponse` (`columns`, `results`, `groups`, `totals`, `meta`) from 09 s3.12/3.13). Numbers formatted from server-provided format metadata only; no client re-derivation of money (the old page's client-side recomputation of item summary is the exact anti-pattern called out in 01 s0 point 4).
4b. **Having label (mandatory, OD-18 default).** Whenever `meta.having_applied` is true the grand-total/subtotal row shows the visible text "Total of all N groups before HAVING (M shown)" (N = `meta.rows_before_having`, M = rows/groups after having); it is part of the table region, never dismissible and also printed in screenshots. If the owner later flips OD-18 to recompute, the label is removed with the setting.
5. Pagination: `DataPagination`, page sizes 25/50/100 (max `registry.limits.previewPageMax`); page resets to 1 when config changes; "Showing 1-50 of N" with `count` from the response (09 returns `count`; `page_out_of_range` 400 resets to page 1). `totals` cover the full filtered set, not the page.
6. Meta strip: `count`, `duration_ms`, `cache_hit`, version basis ("Unsaved draft" vs "v7"), `registry_hash` short, `calc_errors` summary, `known_issues` chips. **Truncation banner** when `meta.truncated: true` (preview is hard-capped at `REPORTING_PREVIEW_MAX_ROWS`, default 2,000; truncation is explicit, never silent). **UnverifiedBanner (non-removable):** whenever `meta.unverified === true` (draft/head/preview using blocked fields) a persistent banner with `meta.blocked_fields` and the OD ids reads "UNVERIFIED: this result uses fields whose meaning is not yet decided; do not rely on these numbers"; it has no dismiss control, is part of the table region (also in screenshots), and the Publish and Export actions are disabled while it shows (server also returns 422/403). Also surface `meta.omitted_fields` (fields stripped for this caller) as an Alert and `meta.semantics_policy` in a details popover.
7. States: idle (no fields yet) EmptyState "Add rows and values to see a preview"; loading first time = Skeleton table; refetch = keep previous data dimmed (`aria-busy`, `opacity-60`) with a thin progress bar - no layout jump; empty result = EmptyState "No rows match" + hint to relax filters; 400 (DRF dict) = ValidationSummary with path links that focus the offending chip; 422 = ProblemPanel (formula/grain/unit/currency/`result_too_large` with `limit`/`actual`/`hint`/`timeout`) - NOT path-attached red text; 500 `internal_error` = Alert with the generic `detail` and the **correlation id `error_id`** (copy button, so support can find the server log; never `str(e)`; POST 500s produce no global toast, 4.2) + Retry; **429** (`throttled` / `too_many_running` / `busy`) = "Too many previews, retry in N s" read from the `Retry-After` header, auto-retry disabled and the debounce trigger paused until the countdown ends (preview scope 600/h, burst 180/min); 403/404 = permission/feature messages.
8. Cost guard: preview always requests a page, never the full set; the server cap is `REPORTING_PREVIEW_MAX_ROWS` (default 2,000, surfaced as `meta.truncated`; configurable value stays OPEN, 04-OD-11).
9. Stale-while-edit: while a request is pending and the user edits again, the dimmed table remains and a "Updating..." status (polite live region) shows.

### I. Query inspector (`QueryInspectorSheet`, BUILD role)
- Per 09 rows 19/25 the inspector requires the BUILDER class (`REPORT_BUILDER`/`REPORT_ADMIN` for GET too; a plain RUN-role viewer gets 403), NOT superuser-only: `GET definitions/{id}/inspect/?version=` for a saved definition and `POST inspect/ {config}` for an unsaved draft (there is no `preview/?inspect=1`). The button is hidden without a builder role (cosmetic; server returns 403/404 and is the control). Redaction is applied server-side for EVERY role including superuser.
- READ-ONLY: Sheet from the right (`ui/sheet`), tabs (`ui/tabs`): **Plan** (engine adapter, source, pre-filter params actually sent to the protected service, post-compute steps in order: filter -> sort -> group -> totals -> format), **Registry resolution** (each requested field -> source/measure group/mandatory predicates such as hidden-BOE and allotment-without-BOE, 02 s2.1), **Execution** (`estimated_cost`, `limits`, `query_count` (`measured:false` unless superuser/DEBUG `?explain=true`), cache COMPONENT NAMES only (never keys) and `ttl_s`), **Raw config** (formatted JSON, copy button), **Warnings** (grain/unit misuse, retired fields, blocked fields).
- For a non-admin builder the response also omits ORM model names, filter keys, the callable name, `registry_hash`, `estimated_cost` and `limits` (03 s12); `POST inspect/` and `?explain` are throttled on `report_preview`.
- The server response contains NO SQL text, NO EXPLAIN output, NO parameter values, NO cache keys, NO stack traces and NO secrets; party names/ids are masked unless REPORT_ADMIN/superuser, and `license_numbers` is not exposed (OD-16). The UI therefore has nothing sensitive to hide and must not try to reconstruct it; UI renders as preformatted text with copy; no run-arbitrary-query box, no edit controls, no "execute" semantic.
- Contents are inert text (React escaping); no HTML injection from plan strings.

### K. Lifecycle: publish, archive, approval (`PublishDialog`, `useLifecycle`)
- **Publish** (builder role, author or ADMIN; saved, not dirty; head version only). Flow: (1) user runs "Test" (a `preview/` or `validate/` pass of the saved head) and the UI remembers the head `config_sha256` (from the version list); (2) Publish opens `PublishDialog` summarising visibility, blocked/UNVERIFIED fields and the draft's `config_sha256`; (3) `POST publish/ {row_version, version_no: head_version_no, config_sha256}`. Success 200 shows `published_version_no` (server numbering: tested draft 5 becomes published 6, a NEW version row; the UI shows the response value, never computes it) and the `gate` report (sample rows, formula test pass/fail, error rates, blocked fields).
- Errors: 422 `publish_test_failed` -> gate table with failing formulas; 422 `field_blocked_open_decision` -> list of `fields` with `blocked_by` OD ids (link to section B blocked-field help), including transitive blocking via `calc.*` and F-05/F-05b/R-01 fields while OD-01 is UNDECIDED; 422 `formula_invalid`; 409 `state_conflict` `draft_changed` (hash mismatch: re-test); 409 `conflict` (section 9).
- **Approval flow (OD-17, not resolved here).** When visibility is wider than PRIVATE the server requires a qualified approver (REPORT_ADMIN, not the owner, not the creator of any version since the last publish; superusers included), else 403 `approval_required`; the same 403 answers a `PATCH` that WIDENS the visibility of an already-published definition: such a PATCH is accepted ONLY from a qualified approver (a `REPORT_ADMIN` who is not the owner and not an editor since the last publish, superusers included; 03 s13), so an owner/editor widening it always gets 403 and the visibility is NOT saved (the control must surface the panel and never assume a visibility change saved). A qualified admin changes the visibility themselves with a normal PATCH (200). The author-side UI shows "Sharing a published report needs a different administrator" (hint text only, derived from visibility and the caller's roles) and, on a 403 `approval_required`, switches to an "Awaiting second administrator" panel that tells the author to ask a REPORT_ADMIN to open the report and either press Publish (publish/unarchive case) or change the visibility themselves (widening case). There is NO submit/approve/reject state or endpoint (09 s8.2: DEFERRED); the UI must not fake a pending state or poll for approval. The approver sees the same Publish button on the definition page; their publish records `actor`/`approver` in `ReportAuditLog` (shown in L). Whether an admin may also self-publish PRIVATE is not a UI decision.
- **Archive / Unarchive** (author or ADMIN): `POST archive/` / `unarchive/` `{row_version}`; ConfirmDialog; unarchive re-runs the gate (same 422s) and the same approver rule (403 `approval_required`); 409 `state_conflict` for `is_system`. Archived definitions show a badge and are read-only for non-admins.
- Retry safety: buttons use `useSubmitLock`; a repeated click after success would be a 409, which the UI treats as "already applied" after a re-GET.

### L. Executions, audit and admin list (`ExecutionsSheet`, `AuditSheet`, `DynamicReportAdmin`)
- **Executions** (`GET definitions/{id}/executions/`, filters `status`, `user`, `date_from`, `date_to`): table of id, version_no, user, status, fmt, duration_ms, row_count, cache_hit, `registry_hash`, `data_version`, started_at, sanitized error (class + message only). BUILDER sees only their own rows, ADMIN (`REPORT_ADMIN`) sees all (server enforces in `get_queryset`; the user filter is hidden for non-admins). No filter VALUES are shown (09 stores only `filters_sha256`). Paginated.
- **Audit** (`GET definitions/{id}/audit/`, ADMIN = `REPORT_ADMIN` only; a builder gets 403): action (PUBLISH, ARCHIVE, RESTORE ...), actor, approver, from/to version, `detail.config_diff` lines, timestamp. Read-only; no edit/delete controls anywhere (append-only server-side). Shown as plain text.
- **Admin list** (`GET admin/definitions/?status=&owner=&deleted=`, REPORT_ADMIN/superuser): metadata only (no config of others' PRIVATE definitions, OD-17); columns owner, status, visibility, `needs_migration`, deleted flag, row_version; links go to the viewer, never expose another user's PRIVATE config. Whether admins may read PRIVATE configs stays OD-17b (default no).

---------------------------------------------------------------------------
## 7. Interaction diagram

```mermaid
sequenceDiagram
  autonumber
  actor U as User
  participant UI as Builder UI
  participant ST as useBuilderState
  participant RG as useRegistry
  participant PV as usePreview
  participant API as /api/reports/dynamic (09)
  U->>UI: open /reports/dynamic/{id}/edit
  UI->>RG: GET registry/ and registry/fields/
  UI->>API: GET definitions/{id}/
  API-->>ST: LOAD(definition, ETag row_version)
  U->>UI: add field / reorder / set filter
  UI->>ST: reducer action (legality, grain, unit, currency checked vs registry)
  ST-->>UI: dirty = true, client validation
  ST->>PV: draft changed (debounce 1500 ms, skip if unchanged)
  PV->>API: POST preview/ {config, page} (AbortController)
  Note over PV,API: next edit aborts the in-flight request
  API-->>PV: 200 RunResponse (meta.unverified?) | 400 DRF dict | 422 problem | 429 Retry-After
  PV-->>UI: render rows, UNVERIFIED banner, or attach errors / ProblemPanel
  U->>UI: Save
  UI->>API: PATCH definitions/{id}/  If-Match "row_version"
  alt 200
    API-->>ST: SAVED(new row_version, head_version_no)
  else 409 conflict
    API-->>ST: {current_row_version, current_version_no}
    ST->>API: GET definitions/{id}/ (re-fetch server copy)
    ST-->>UI: ConflictDialog (keep editing / save copy / reload / overwrite)
  else 400 DRF dict
    API-->>ST: errors by config path
  else 422
    API-->>ST: ProblemPanel (formula / grain / unit / currency)
  end
  U->>UI: Publish
  UI->>API: POST publish/ {row_version, version_no, config_sha256}
  alt 200
    API-->>ST: published_version_no, gate
  else 403 approval_required
    API-->>UI: approval panel (second REPORT_ADMIN must publish)
  else 422 publish_test_failed | field_blocked_open_decision
    API-->>UI: gate report / blocked field list
  end
  U->>UI: Version history -> Compare -> Restore
  UI->>API: GET versions/compare/?from=&to=
  UI->>API: POST versions/{n}/restore/ {row_version, allow_retired}
  API-->>ST: new DRAFT version (history stays linear)
```
---------------------------------------------------------------------------
## 8. Version history, compare, restore (`VersionHistorySheet`, `VersionCompareDialog`)

- Sheet lists versions newest first via `GET definitions/{id}/versions/` (09 row 8): `version_no`, `state` (`draft`/`published`), author, timestamp, `change_note`, `config_sha256` short, "published" badge on the version the published pointer targets, `registry changed` marker (compare `registry_hash` to the current registry), `retired fields` warning. Paginated (page of 20) via `useVersions`. Loading = Skeleton, empty (only v1) = plain text, error = Alert+Retry.
- Row actions: **View** (`GET versions/{n}/`, loaded read-only into the preview pane without touching the draft: "Viewing v4 (read-only)" banner with "Back to current"); **Compare**: pick two (checkbox max 2, or "vs head" shortcut) -> `GET definitions/{id}/versions/compare/?from=&to=` (09 row 23, RUN + visibility) renders the structural diff by section (columns, values aggregation/format, filters, having, params, sort, calculations as monospace text diff, +/- with sr-only prefixes "Added/Removed", not colour only). Comparing the UNSAVED draft against a server version has no endpoint; the client `diffConfigs` pure function covers that one case only (04-OD-12 resolved in effect by 09 for saved versions; draft-vs-saved remains client-side). **Restore** (builder role).
- Restore: ConfirmDialog states "Creates a new DRAFT version as a copy of v4. History is not rewritten." Calls `POST versions/{n}/restore/` with `{row_version, allow_retired: false}` (body field, never a query param). Success 201 = new draft at `max+1` (`restored_from: n`); does NOT publish. If `dirty`, warn that the unsaved draft is discarded (or offer Save first). 422 `retired_fields_on_restore` `{fields}` -> dialog listing the retired fields with a second explicit confirm "Restore anyway" that resends with `allow_retired: true` (definition then shows `needs_migration`). 409 `conflict` -> section 9.
- History is immutable and linear; there is no delete/edit of versions in the UI.
---------------------------------------------------------------------------
## 9. 409 conflict handling UX (`ConflictDialog`)

Trigger: PATCH/DELETE/restore/publish/archive/unarchive returns **409 `conflict`** with `{error, detail, current_row_version, current_version_no}` (09 s3.5). The body does NOT contain the server definition, so the hook immediately re-GETs `definitions/{id}/` (ETag = the new `row_version`) to obtain it. The other 409 (`state_conflict`: slug taken, archived/system definition, publish `detail: "draft_changed"`) is NOT this dialog: it renders as an Alert with `detail` (for `draft_changed`: "The draft changed after it was tested; re-run the test, then publish").
1. `saveStatus = 'conflict'`; draft is preserved untouched (never overwritten automatically); Save disabled; focus moves into the dialog (Radix Dialog traps and restores focus).
2. Dialog text: "Someone else saved this report (now v{current_version_no}) while you were editing." No blame wording (the 409 carries no author; show author/time from the re-GET if present). Shows a compact diff between my draft and the re-fetched config using `diffConfigs`; shows a loading state until the re-GET returns and an error with Retry if it fails.
3. Choices (buttons, keyboard reachable, safe default = non-destructive):
   - **Keep editing** (close; draft stays; Save remains blocked until a choice is made) - default focus.
   - **Save mine as a copy** -> SaveAsDialog prefilled "<name> (copy)" (`clone/` for a saved base, or `create` with the draft config); no data loss.
   - **Reload latest (discard my changes)** -> destructive variant, second confirm; `ADOPT_SERVER`.
   - **Overwrite with mine** -> rebase: `baseRowVersion := current_row_version` then re-submit PATCH; shown only to the owner / REPORT_ADMIN and only after the diff has been shown (OPEN DECISION: allow overwrite at all; default allow for owner with explicit confirm, because history makes it reversible via Restore).
   - (Field-level merge is out of scope: OPEN DECISION, default no.)
4. If the re-GET returns 404 (deleted or no longer visible; 09 gives no existence leak) show "This report is no longer available" and offer Save As.
5. Same dialog for restore/publish/archive conflicts. Automatic retry is never performed. Publish/Restore/Archive repeated after success also return 409, which the dialog explains as "already applied" when the re-GET `row_version` equals the expected post-action value.
6. Telemetry: none beyond the server-side `ReportExecutionLog` / `ReportAuditLog`.
---------------------------------------------------------------------------
## 10. Loading, empty, error states (matrix)

| Area | Loading | Empty | Error |
|---|---|---|---|
| Registry | Skeleton in fields panel; builder panels disabled | "No fields available for your role" | Alert + Retry; 404 => feature-off route 404 |
| Definition load | Skeleton page shell (header + 3 cards) | n/a (404 -> NotFound) | 403 -> `/403`; 404 -> "not found" (not visible and missing are indistinguishable by design); 5xx -> ErrorScreen with Retry + `error_id` |
| Definition list | Skeleton rows | EmptyState "No saved reports yet" + New (builder role only) | Alert + Retry |
| Preview | Skeleton table first run; dimmed previous data after | "Add rows and values to preview" / "No rows match" | typed per section 6H.7 |
| Versions | Skeleton list | "No earlier versions" | Alert + Retry |
| Save | button spinner, form locked | n/a | 400 -> path-addressed errors + summary; 422 -> ProblemPanel; 409 `conflict` -> section 9, `state_conflict` -> Alert; 413 -> size message; 5xx -> sonner error "Could not save; your changes are kept" + `error_id` (draft kept) |
| Publish / Archive | button spinner | n/a | 403 `approval_required` -> approval panel; 422 gate/blocked -> PublishDialog report; 409 -> section 9 |
| Executions / Audit | Skeleton | "No runs yet" / "No audit entries" | Alert + Retry |
| Export | button pending; 202 shows task progress | n/a | 403 `export_forbidden`; 422 blocked field; 429 -> `Retry-After` message; task `FAILURE` -> `error` text; sonner error |
| Inspector | Skeleton | n/a (unsaved drafts use `POST inspect/`) | Alert |
Error text never includes raw exception strings from the server; display `detail` (409/422/500 `{error, detail}`) or the DRF field messages, plus the correlation id `error_id` for 500s.

---------------------------------------------------------------------------
## 11. Accessibility (WCAG 2.2 AA)

- Landmarks: page `main`; panels are `section` with `aria-labelledby`; preview region `aria-live="polite"` only for the short status ("Preview updated, 48 rows"), never the table content.
- Keyboard: every action reachable without a mouse; reorder via Alt+Arrow and Move buttons (2.5.7 dragging alternative); add-to-panel via menu; shortcuts documented in a `?` popover: `Ctrl/Cmd+S` Save (prevents browser dialog only inside builder), `Alt+Up/Down` reorder, `Delete` remove, `Ctrl+Enter` refresh preview. No single-character shortcuts (2.1.4).
- Focus: visible focus ring from existing ui primitives (do not override); after Add the focus moves to the new chip; after Remove focus moves to the next/previous chip or the panel's Add button; dialogs/sheets return focus to opener (existing drawer behaviour from commit `a49f3833`).
- Names/labels: all inputs have `Label` associations (cf. commit `84a6d4ed`); icon-only buttons carry `aria-label`; sort/aggregation states exposed by text not colour; grain/unit/currency/blocked/UNVERIFIED/retired/error markers have text or sr-only text; the UNVERIFIED banner is a persistent `role="status"` region.
- Errors: inline `aria-invalid` + `aria-describedby`; ValidationSummary links focus the control; status messages via live region (4.1.3).
- Contrast: use existing semantic tokens (`text-foreground`, `text-muted-foreground`, `bg-card`, `border`, `destructive`); no hardcoded hex; diff add/remove use tokens + `+`/`-` glyphs.
- Table: `scope` headers, `caption`/`aria-label` on preview table, sticky headers do not obscure focus (scroll-padding), horizontal scroll container is keyboard-focusable (`tabIndex=0`, labelled).
- Motion: no new Framer Motion; honour `prefers-reduced-motion` (skeleton pulses only).
- Verification: `@axe-core/playwright` scan in light and dark, 1440 and 390, builder with dialogs open (reuse `e2e/accessibilityHelpers.ts`).

---------------------------------------------------------------------------
## 12. Dark mode, mobile, permissions

**Dark mode**: only semantic tokens/CSS variables (shadcn slate); no `bg-white`/hex; status colours via existing `Badge` variants and `destructive`; JSON/expression areas use `bg-muted font-mono`. Verified by screenshots in both themes (pattern `docs/ui-ux/screenshots`).

**Mobile (< 768)**: builder shows `Tabs` Fields | Layout | Preview (single column); header actions: Save primary, rest in "More" menu; filter rows stack vertically; chips keep Move up/down buttons (touch target >= 44 px; hover-only controls forbidden); preview table scrolls horizontally with first column sticky; version history/inspector Sheets go full width; compare dialog becomes stacked sections. Editing the calculated-field expression on mobile is allowed but a banner recommends desktop (OPEN DECISION: restrict to view-only below 768; default allow). Viewer page is the primary mobile experience.

**Permission-based hiding** (UI is convenience, server is authority; 02 s13):

| Capability | Who | UI behaviour |
|---|---|---|
| See list/view/run/export | `REPORT_ROLES` (existing `ReportPermission`) | routes guarded; nav via catalog |
| Create/Save/Save As/Restore/Delete/Publish/Archive | `REPORT_BUILDER_ROLES` (**OPEN DECISION**: new group code, proposal `REPORT_BUILDER`, OD-13; superuser implicitly) + author or REPORT_ADMIN | buttons not rendered (not merely disabled) when lacking role; when role ok but not author/ADMIN, Save disabled with tooltip "Read-only: owned by X" (derived from `owner`) and Save As remains; shared-publish shows the approval hint (6K) |
| Field visibility | server omits fields the role may not use from `registry/fields/` and strips/rejects them at run (one effective config per caller; `meta.omitted_fields`, 400 `field_forbidden` for runtime filter/sort) | panel lists only returned fields; a saved config referencing a stripped field shows a locked chip "Not permitted" |
| Query inspector | BUILD (builder role) | hidden without builder role; server enforces and redacts |
| Executions (own rows) / all rows, audit, admin list | BUILD own / REPORT_ADMIN | hidden without role; server 403 and `get_queryset` scoping |
| Export | RUN + export gate | disabled with reason on 403 `export_forbidden` |
| 403 from any call mid-session | | the global toast already fires (axios.js); additionally redirect to `/403` for page loads (existing pattern in `AllotmentsRoute`). 404 for not-visible objects is shown as "not found" |
**All client-side permission hiding is COSMETIC only.** Never rely on it for security; the server re-checks role, per-object visibility (404 not 403, IDOR-safe) and per-field rules on every call, and each mutating endpoint needs a server test with a REPORT_VIEWER token (gate-security 12). No client check may be read as a guarantee.
Cache/permission note: because the registry and field payloads are role-filtered, react-query keys include a user/role fingerprint (`['dynrep','registry', userId]`) and the cache is cleared on logout (07 F10 analog on the client).

---------------------------------------------------------------------------
## 13. Behaviour that must NOT change
- `/reports/item-pivot`, `ItemPivotReport.tsx`, `ItemPivotFilters.tsx`, `itemPivotReportUtils.ts`, existing endpoints, Excel path: untouched.
- No edits to `api/axios.js` (its toast behaviour was read, 4.2), `AuthContext`, `ui/*` primitives (shared blast radius: button 29 dependants etc.).
- Four additive wiring edits only (roles, routes, catalog, header). Their consumers (`REPORT_CATALOG` -> `ReportsHub`, `CommandPalette`; `AppHeader` -> `AppHeader.test.tsx`) have existing tests that must stay green.
- Classic seeded definition (`engine=item_pivot_legacy`, 02 s8; its run body is the verbatim legacy envelope, 09 s3.12) opens the classic page until golden parity is proven (**OPEN DECISION:** when the owner flips the switch; not part of this phase).

---------------------------------------------------------------------------
## 14. Test plan

### Unit (Vitest, pure, fast; no DOM)
- `configReducer`: every action; legality rejection (wrong role panel, disallowed aggregation/operator); move bounds; limits; `RESET`/`SAVED`/`CONFLICT`/`ADOPT_SERVER` transitions; reorder-then-undo returns `dirty=false` (canonical compare).
- `configValidate`: unknown field key, retired field, duplicate, limits, empty report.
- `expression/*`: tokenizer, parser, typechecker: valid grammar, every forbidden construct (identifier not in registry, function not allowed, attribute access, assignment, `__proto__`, semicolons, unbalanced parens, over-length, depth), type mismatch, cycles, error line/column, "did you mean" suggestion. Table-driven (>= 40 cases).
- `errors.ts`: DRF nested-dict 400 -> config paths; `{error,detail}` 409 `conflict` (`current_row_version`) vs `state_conflict`; 422 extras per code; 429 `Retry-After`; 500 `error_id`; unknown shapes -> generic.
- Grain/unit/currency guard (pure): sum rejected for empty `summable_over`, unit mismatch, currency FC+INR; `calc.*` rejected in row filters (`filter_on_calc`) but accepted in `having`.
- `diffConfigs`: add/remove/move/relabel per section; identical configs -> empty.
- Key factory / registry selectors: filters-by-role, search/category filtering.
- Grep-guard test: no hardcoded registry field keys in `features/dynamicReport/**` outside `*.test.*` fixtures.

### Component (Vitest + Testing Library, mocked `api`)
- `AvailableFieldsPanel`: search, category, retired toggle, Add menu shows only permitted panels, empty/loading/error.
- `FieldDropZonePanel`/`FieldChip`: Alt+Arrow reorder + live region text, Delete + undo, buttons for reorder, limit counter.
- `FilterRow`: operator list equals `field.operators` for string/number/date/enum/boolean fixtures; value editor switches by type; between/in/is_null.
- `ValueConfigPopover`: field with empty `summable_over` (unit_price/pct/ratio) offers no Sum; no `first`; unit/currency mixing blocked with message.
- `FieldMetaBadges`/`AvailableFieldsPanel`: grain/unit/currency badges render from metadata; blocked (`blocked_by` OD ids) and UNVERIFIED badges; drafts warning on adding a blocked field.
- `UnverifiedBanner`: shown when `meta.unverified`, has no dismiss control, Publish/Export disabled while shown.
- Filter panels: Scope vs Row filters vs Having labelled separately; `calc.*` only in Having.
- `CalculatedFieldEditor`: error rendering with `role=alert`, server error overrides, dependency-delete block.
- `usePreview`: debounce (fake timers), abort on new edit (assert `signal.aborted` and late response ignored), unmount aborts, 400 path mapping, 422 ProblemPanel, 429 countdown from `Retry-After` and trigger paused, 500 shows `error_id`, `meta.truncated` banner, pagination reset on config change, no call when client-invalid.
- `useLifecycle`/`PublishDialog`: publish body `{row_version, version_no, config_sha256}`; 403 `approval_required` -> approval panel (no fake pending state); 422 gate/blocked list; 409 `draft_changed` Alert; archive/unarchive CAS.
- `useExport`: POST body (no `?format=`), 200 blob vs 202 -> `useExportTask` polling; 403 `export_forbidden` disables the menu.
- `ExecutionsSheet`/`AuditSheet`: admin vs own-rows rendering, read-only, no filter values.
- `BuilderHeader`: button enablement matrix (dirty/role/saved/unsaved-export/archived/system), Save sends `PATCH` with `If-Match: "<n>"` (assert method is PATCH, never PUT).
- `ConflictDialog`: 409 `conflict` -> dialog, re-GET of `definitions/{id}/`, draft preserved, each choice's effect, focus return; `state_conflict` shows an Alert instead.
- `VersionHistorySheet`: list, view-readonly banner, compare selection max 2 uses `versions/compare/?from=&to=`, restore confirm + dirty warning, `retired_fields_on_restore` -> `allow_retired` body resend.
- `QueryInspectorSheet`: not rendered without a builder role; rendered read-only for builder (no inputs that execute); draft uses `POST inspect/`.
- Permission: viewer sees no Save/Edit; builder sees them; non-author/non-admin -> disabled Save with tooltip. Server-side counterpart (backend, not UI): a REPORT_VIEWER token must get 403 on every mutating endpoint; the UI test only proves hiding is cosmetic (hidden controls, plus a forced call yields a handled 403).
- Existing suites that must remain green: `AppHeader.test.tsx`, `ReportsHub.test.tsx`, `CommandPalette.test.tsx`, `ItemPivotReport.render.test.tsx`, `ItemPivotFilters.test.tsx`, `ItemPivotReport.test.ts`.

### E2E (Playwright, `e2e/dynamic-report-builder.spec.ts`, route-mocked like `consolidationMocks.ts`; real-backend variant only for the parity check, gated like `data-bearing.real.spec.ts`)
1. Builder creates a report: add fields from the panel, reorder by keyboard, preview renders, Save -> toast `v1`.
2. Edit existing, keep typing: preview requests are debounced and earlier ones cancelled (assert request count < keystrokes); a mocked 429 with `Retry-After` pauses previews.
3. Validation: invalid calculated expression shows editor-position error (422 `formula_invalid`), Save disabled, preview skipped; blocked field in a draft shows the UNVERIFIED banner and disables Publish/Export.
4. 409: second context saves first; first user sees ConflictDialog (body has only `current_row_version`/`current_version_no`; the page re-GETs), chooses "Save mine as copy", no data lost.
5. Version history: compare two versions via the compare route, restore -> new draft version, history linear. 5b. Publish: gate report; shared visibility returns 403 `approval_required` and the approval panel appears; a second administrator context publishes successfully.
6. Permissions: viewer role has no builder routes (redirect `/403`), no Save, no Inspector; builder sees Inspector; admin sees Executions/Audit/admin list.
7. Export: `POST export/` body asserted (no `?format=`), xlsx via bearer header (no `access_token` in URL); 202 path polls `export-tasks/{task_id}/`.
8. Accessibility: axe scan (light + dark, 1440 + 390) with sheet and dialog open; keyboard-only run of add/reorder/save.
9. Mobile 390: tab layout, no horizontal page scroll, touch-size controls.
10. Parity smoke (real backend, later phase): classic seeded definition JSON equals classic endpoint (backend gate `compare_dynamic_pivot` is the authority; UI test only confirms render).
Quality gates before "done": `npm run lint && npm run typecheck && npm run build && npm test` from `frontend/`; Playwright suite run locally; dev-server visual smoke.

---------------------------------------------------------------------------
## 15. Acceptance criteria

1. No field key, operator, aggregation or function list is hardcoded in the new feature; everything renders from the registry response (test-enforced).
2. A user can only place a field per its `groupable`/`filterable`/`sortable` flags and only choose aggregations from `allowed_aggs`; grain, unit and currency mixing is prevented in the UI (server 422 authoritative); illegal actions are rejected with an announced message.
3. Builder state: dirty is accurate (reorder-then-undo is clean); leaving via tab close prompts; Reset restores the server snapshot exactly.
4. Preview: debounced (default 1,500 ms, no request when the config is unchanged), previous request aborted on each new change, late responses never render, paginated, never fetches the full dataset, shows loading/empty/error/validation states as specified; no preview call while client validation blocks.
5. Save is `PATCH definitions/{id}/` with `If-Match: "<row_version>"`; success updates version badge; 409 `conflict` re-GETs and opens ConflictDialog and never loses or silently overwrites the draft; 400 errors attach to the exact config path; 422 domain errors show in the ProblemPanel; 500s show the correlation id.
6. Version history lists immutable versions, supports view, server compare (2 versions) and restore-as-new-draft; history stays linear.
6b. Publish/archive/unarchive use CAS and the tested `config_sha256`; shared publish shows the second-administrator (`approval_required`) flow without a fake pending state; executions, audit and export-task hooks exist and are read-only.
6c. Blocked/UNVERIFIED fields and drafts carry a non-removable banner; Publish and Export are disabled while it shows; Scope (pre_filters), Row filters and Having are separate labelled panels.
7. Calculated fields (only if enabled, OPEN DECISION) accept only the restricted grammar; every forbidden construct yields a specific message; server validation is authoritative; no `eval`/`Function`/HTML injection.
8. Query inspector is available to the builder role (09), is read-only, and the UI renders only the redacted server payload (no SQL, parameters, cache keys or secrets).
9. Viewers cannot see or reach create/edit/restore/delete/publish controls; non-admins cannot see audit/admin list; hiding is cosmetic only and the server still enforces (403 handled gracefully).
10. WCAG 2.2 AA: keyboard-only completion of add/reorder/filter/save/restore; axe violations = 0 in light and dark at 1440 and 390; reorder works without dragging.
11. Dark mode and 390 px layout verified by screenshots; no light-only colours.
12. Existing pivot page, endpoints and the 6 listed existing test files are unchanged and green; the only edits to existing files are the 4 additive wiring edits.
13. `npm run lint`, `npm run typecheck`, `npm run build`, `npm test` green; Playwright spec green locally.

---------------------------------------------------------------------------
## 16. OPEN DECISIONS (consolidated)

Numbering: `OD-nn` = the ONE scheme in 03 s14 (OD-01..OD-20; `OD-04` reserved/unused). Rows below marked `04-OD-n` are THIS document's own UI decisions; `04-OD-3` (user formulas) is 03's OD-11, `04-OD-1` (builder role) is 03's OD-13, `04-OD-11` (preview cap) has no 03 counterpart.

| # | Decision | Default proposed | Blocks |
|---|---|---|---|
| 04-OD-1 | Builder role code and whether it is a new group (`REPORT_BUILDER`) (02 s13) | new group | routes/guards, 12 |
| 04-OD-2 | Superuser route guard mechanism (`requireSuperuser` prop vs in-page gate) | in-page gate + server 403 | 1 |
| 04-OD-3 | User-defined calculated fields in v1 (02 s13) | NO (tab hidden, `calculated: []`) | section G entirely |
| 04-OD-4 | Divide-by-zero UX wording (semantics: error value `div_zero`, 03 s8) | error cell + count in meta | G |
| 04-OD-5 | Visibility/sharing model (private/role/all; `ReportShare`) | enum only | A, 12 |
| 04-OD-6 | Export formats v1 (xlsx only vs PDF) | xlsx | A |
| 04-OD-7 | Pointer drag-and-drop in addition to keyboard/buttons | no | C-F |
| 04-OD-8 | "Overwrite with mine" on 409 `conflict` | allowed for owner/superuser after diff | 9 |
| 04-OD-9 | Field-level merge on conflict | no | 9 |
| 04-OD-10 | Server-persisted drafts | no (sessionStorage only) | 5 |
| 04-OD-11 | Preview row cap value (09: `REPORTING_PREVIEW_MAX_ROWS`, default 2,000; `count` returned) | 2,000, `meta.truncated` | H |
| 04-OD-12 | Server-side version diff vs client diff | 09 now provides `versions/compare/` (row 23); client diff only for unsaved draft vs saved | 8 |
| 04-OD-13 | Mobile editing of expressions: allow vs view-only | allow with banner | 12 |
| 04-OD-14 | When/if classic Item Pivot route switches to the dynamic definition | not in this phase; after parity gate | 13 |
| 04-OD-15 | `axios.js` was READ: no per-call toast suppression exists; 400/409/413/422/429 and POST 5xx are never toasted, but 403 and 404 are (so 403 `approval_required`/`export_forbidden` and the registry-probe 404 double-toast). Add a flag only after a blast-radius pass (39 dependants) | accept one generic toast + local panel | 4.2 |
| OD-16 (03/09) | Expose `license_numbers` as a run/pre-filter param | NOT exposed; no UI | 6C-F, 6I |
| OD-17 (03/09) | Self-publish / admin read of PRIVATE configs; no submit/approve/reject workflow (DEFERRED in 09) | second REPORT_ADMIN must publish wider-than-PRIVATE; admin list is metadata only | 6K, 6L |

## 17. Risks
- Endpoint/envelope shapes now follow 09 (the authority); any later 09 change must be mirrored here (see "Aligned to 09").
- Global 403/404 toasts duplicate local panels (4.2); POST 500s have no toast, so the local `error_id` Alert must always render.
- Preview throttle (1,800/h, burst 180/min) and 429 handling; sync export threshold is 5,000 rows, larger exports are async tasks.
- Blocked/UNVERIFIED drafts can be screenshotted despite the banner; the banner is a mitigation, the server publish/export block is the control.
- Row filters and having run after the protected service (03 s5.3), so preview cost is driven by Scope (pre_filters), not by builder filters; UI wording must not promise speed-ups.
- No drag library: keyboard/button reorder is the v1 contract; pointer drag may be requested by users.
- Preview POST with a 64 KB config: at the first draft's 600 ms debounce up to 100 requests/min (6,000/h, exhausting any hourly scope in minutes and brushing the 180/min burst); the 1,500 ms debounce, skip-if-unchanged and abort cap it at about 40/min, 429 UX defined.
- Client expression parser must stay in lockstep with the server grammar; mitigated by server authority and shared test vectors (suggest a JSON fixture of valid/invalid expressions consumed by both test suites).


---------------------------------------------------------------------------
## 18. Aligned to 09

Authority: `09-api-contracts.md` (s2 catalogue, s8.1 contract points). Reviewed against `03-query-engine.md` field metadata and gate reviews (backend B4, security items 8/12, financial F1-F7).

Mismatches fixed
1. "align with 09" placeholders: every hook now cites its real 09 catalogue row (4.1); header/intro and the "Doc 09 is not written" risk removed.
2. `:slug` -> `{id}` (routes, hooks, sequence diagram); `slug` only via `GET definitions/?slug=`.
3. `PUT/PATCH` -> `PATCH` only (PUT is 405); config replaced whole.
4. `run`: GET/POST -> POST only; `export`: POST/GET `?format=` -> POST with JSON body; 202 + `export-tasks/{task_id}/` polling added.
5. `inspect`: superuser-only + `preview/?inspect=1` -> BUILD role, `GET definitions/{id}/inspect/` and `POST inspect/`; the `/admin/reports/:slug/inspector` page dropped.
6. 409: body is NOT the full definition; `conflict` carries `current_row_version`/`current_version_no` and the client re-GETs; `state_conflict` is a separate Alert (slug taken, archived/system, `draft_changed`).
7. 400 vs 422: 400 = DRF nested dict (field-level path errors), 422 = domain errors in a ProblemPanel; the old "422 = save validation" and `{code,message,errors[{path}]}` envelope are gone; 413, 429 (`Retry-After`) and 500 `error_id` correlation id added.
8. Routes re-homed: clone -> row 22, versions/compare -> row 23, admin/definitions -> row 24, preview inspect -> `POST inspect/` row 25.
9. New hooks/UI: publish, archive/unarchive, executions, audit, export-tasks, registry/fields, formulas/validate, admin list (4.1, 6K, 6L).
10. If-Match: quoted `"<n>"`, required on PATCH/DELETE/restore/publish/archive/unarchive; DELETE header only; restore body `{row_version, allow_retired}` (`allow_retired` body-only).
11. 03 field metadata: grain/`summable_over`/unit/currency badges, unit/currency mixing and non-summable prevention, `additive` removed, `first` removed (6B, 6C-F, 6G).
12. Blocked/UNVERIFIED fields, drafts warning, non-removable UnverifiedBanner (`meta.unverified`/`blocked_fields`), Publish/Export disabled while shown (6B, 6H).
13. `pre_filters` (Scope) vs row filters vs `having` panels; `filter_on_calc`; Customs-style balance label (6C-F).
14. Approval: second-REPORT_ADMIN publish and `approval_required` panel, no fake workflow (6K; OD-17 referenced).
15. Excel export notes (numeric cells, unrounded totals, empty error cells, text cells via `write_string` (no `=+-@` apostrophe prefix), UNVERIFIED banner row, 5,000-row sync threshold) and preview throttle 429 handling (6A, 6H).
16. Client-side permission hiding documented as cosmetic only; server test per mutating endpoint noted (12, 14).
17. Test plan, acceptance criteria, risks and OD table updated accordingly.

Toast suppression: `src/api/axios.js` (lines 160-215) was read. 400/409/413/422/429 and POST 5xx are never toasted; 403 and 404 are, so `approval_required`/`export_forbidden` and the registry-probe 404 double-toast. No per-call flag exists; not edited (04-OD-15, 4.2).

Left unresolved (no OPEN DECISION resolved here)
- All earlier OPEN DECISIONs (04-OD-1..04-OD-15 in s16, renamed in the second pass so they no longer collide with 03's OD-nn) kept; OD-16 (`license_numbers` not exposed by default) and OD-17 (self-publish, admin read of PRIVATE configs, deferred approval workflow) referenced, not decided. OD-11 (user formulas) and 09 OD ids shown on blocked fields come from the registry at runtime.
- Whether `utils/documentDownload.ts` supports a POST/blob download (verify at implementation; fallback is a local helper in `useExport.ts`).
- Exact `visibility` string set beyond the 09 examples (`PRIVATE`, `ROLE:<GROUP>`), and the visual treatment of the "Hide blocked fields" default.
- Server `ETag`/`Retry-After` header exposure to the browser (CORS expose-headers) is a backend/deploy check; now specified in 09 s4 (allow and expose lists, with body/query `row_version` and `retry_after_s` fallbacks); still to be verified at implementation.

---------------------------------------------------------------------------
## 19. Second-pass conditions applied

DOCS ONLY; each change checked against 09/03 body text; no OPEN DECISION resolved.
- **OD numbering:** this document's decisions are `04-OD-n` (s16 and every cross-reference); 03's `OD-nn` scheme is the only unprefixed one; `OD-04` is reserved/unused (03 s14).
- **Types (backend C10):** `FieldType` is `string|int|decimal|date|bool` and `kind` includes `flag` as in 03 s3.2; `currency` adds `'none'` (qty has no currency); `unit` lists the 03 classes incl. `price`; `retired` stays as a registry status (03 now defines it); `field_retired` is a 422 ProblemPanel everywhere, no longer a 400 field error.
- **Permissions:** four audiences incl. BUILDER (inspector, executions) and ADMIN with read set `REPORT_ADMIN` (audit, admin list); client hiding stays cosmetic.
- **Throttle/debounce:** preview debounce 1,500 ms plus skip-if-unchanged against `report_preview` 1,800/h; 429 countdown reads `Retry-After` or body `retry_after_s`; 503 fail-closed panel added.
- **Approval:** a visibility-widening PATCH can return 403 `approval_required`; approver differs from every editor since the last publish and binds superusers.
- **Export:** owner-bound same-origin `download_url` fetched as an authed blob, header-only token, refuse cross-origin `status_url`/`download_url`; text cells are strings (no apostrophe), numeric cells quantized, error and error-containing aggregate cells empty with status.
- **CORS/ETag:** body `row_version`, DELETE `?row_version=`, `retry_after_s`; allow/expose lists are in 09 s4.
- Not applied here: the slug-lookup UX beyond "no existence inference" (nothing further to specify) and any change to `axios.js` (not edited, 04-OD-15).


---------------------------------------------------------------------------
## Third-pass conditions applied (gate-review-3)

DOCS ONLY; no OPEN DECISION resolved. Normative text is 03 s19.
- Table rows at the drag-reorder line now escape `|`; RUN includes `REPORT_BUILDER`/`REPORT_ADMIN` (s1).
- K (approval): widening a published definition by PATCH works only for a qualified admin; owners/editors get 403 and nothing is saved; panel text updated; no pending state.
- H item 4b: mandatory on-screen label "Total of all N groups before HAVING (M shown)" when `meta.having_applied` (OD-18 default, still OPEN for the owner); preview spends the shared `user` budget.
- Not applied: Excel label is specified in 09 s3.14 (backend export); no UI work beyond the label.
