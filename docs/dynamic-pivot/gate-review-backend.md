# Phase 2 Gate Review - Backend/Architecture

Verdict: APPROVE WITH CONDITIONS (docs 03/09/04 vs 02 and source; read-only review).

Verified good
- (1) ItemPivotReportView.generate_report (item_pivot_report.py:638-792) has no request, user or query_params use. It takes plain string args. Callable outside a request. The view's own cache is bypassed, so the adapter must add its own.
- (2) The /api/reports/dynamic/ prefix fits conventions (license/urls.py:55-61 uses reports/<kebab>/). No existing `dynamic` route, no collision. The include must sit before `_api_404` (lmanagement/urls.py:56). apps/reporting does not exist yet.

Required changes
1. Cache (03 s10): the raw-envelope key `view:dynrep:raw:{registry_version()}:{params_hash}` omits data_version. Raw envelopes are stale for 300 s, which silently re-opens R-03. Add data_version to the raw key.
2. data_version counter: `cache.incr` raises on a missing key. An evicted or restarted counter resets to 0 and resurrects old entries. Use `add` then `incr`, or a time/uuid token. Bump via `transaction.on_commit`, not in post_save, otherwise a concurrent run caches pre-commit data under the new version.
3. Signal list is incomplete: missing LicenseExportItemModel, the classification/mapping tables and purchase-status. license/signals.py:220 uses bulk `.update()`, which bypasses signals. Add a bulk-writer inventory test.
4. 04 vs 09 mismatches (04 claims "all align" and line 470 says 09 is unwritten, both stale):
   - Identifier is :slug in 04 but {id} in 09.
   - PUT/PATCH.
   - `clone/`, `versions/compare/`, `admin/definitions/` and `preview/?inspect=1` are absent from 09.
   - `run` is GET/POST in 04 but POST only in 09.
   - `export` is POST/GET with `?format=` in 04 but POST with a body in 09.
   - `inspect` is superuser in 04 but BUILD in 09; 03 s12 also lists POST inspect.
   - 409 body is the full current definition in 04, only `current_row_version` and `current_version_no` in 09.
   - 04 says 422 is the save-validation error. 09 uses 400 for DRF dicts and 422 only for domain errors.
   - Error envelope `{code,message,errors[{path}]}` in 04 vs DRF nested dict or `{error,detail}` in 09.
   - 04 has no hooks for publish, archive, executions, audit or export-tasks.
   - If-Match quoting and `If-Match` on DELETE.
   Fix: make 09 the authority and rewrite 04 s4/s9 to it.
5. 03 vs 09 internal conflicts:
   - V10 formula errors return 422 on every save (03), but 09 s3.3 says only at publish.
   - `allow_retired` is a query param (03 s13) but a body field (09 s3.7).
   - 03 s13 says "published->published: save" but 09 publish inserts a new version row (version_no 5 requested, 6 published). State it once.
6. Formula grammar (03 s8) gaps:
   - Identifier rule is undefined. Registry keys contain dots (`cell.balance_qty`) but the examples use bare `total_qty`, and keyword collisions (`if`, `null`) are not handled.
   - `if` is in atom but not FUNC. `as_unit` and `avg_of` are referenced but not in the grammar.
   - `%` sign semantics (Decimal truncation) are unspecified.
   - 0/0 raises DivisionUndefined, which must map to div_zero, not "overflow".
   - Error-value propagation (error+1, and/or with error) is unspecified.
   - min/max/round(n) argument rules and null handling are unspecified.
7. SemanticsPolicy (03 s14) is sound but needs three additions:
   - A test seam: the frozen policy is read at registry load, so tests need a `build_registry(policy)` factory.
   - Transitive blocking for calc.* built on blocked fields.
   - A clear 403 `export_forbidden` vs 422 `field_blocked_open_decision` precedence for exports.
   Also note p0_p1_fixes UNDECIDED leaves F-05/R-01 fields `active`. That is honest, but publish is NOT blocked for them.
8. Missed requirements: no doc defines superuser governance items A-E (I could not find the directive text; confirm), an approval workflow (author publishes alone, no submit/approve/reject state or endpoint), per-definition export grants, a field-deprecation lifecycle (`deprecated` status exists but no admin endpoint, sunset or migration path), or a saved execution-plan artefact (inspect is live only). Add a governance state machine (draft->pending_approval->published) and the admin endpoints, or record them as explicit owner deferrals.

Not checked: the ItemPivotService body, and the directive A-E wording.
