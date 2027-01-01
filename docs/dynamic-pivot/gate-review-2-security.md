# Phase 2 Gate Review 2 - Security/Performance (second pass)

Verdict: APPROVE WITH CONDITIONS. No P0. Four P1 design gaps remain; all are doc-level fixes before Phase 3.
Read in full: gate-review-security.md, 02, 03, 04, 09. Appendices ("Gate conditions applied") were NOT trusted; status below is from body text.
Verified source: accounts/permissions.py:5-30 (BaseRolePermission), :36-49; lmanagement/settings.py:201-210 (one DB user), :270-320 (throttles), :390 (Redis cache), :450-482 (CORS), :570 (no DATA_UPLOAD_MAX_MEMORY_SIZE); core/authentication.py (query-param JWT on GET paths containing "export"); core/views/media.py:~100-108 ("exports/" gated by LicensePermission roles, unknown prefix open to any authenticated user); core/models.py:775-806 (CeleryTaskTracker has no user column).

## A. First-pass findings, body-text status
| # | Status | Evidence / remaining gap |
|---|---|---|
| 1 re-validate | RESOLVED | 03 V13 (s2.1), 09 s1.3 |
| 2 one effective config, 02 key | RESOLVED | 03 s9 L3, s10 scope; 02 s7 line 256 is a pointer only |
| 3 adapter RUN/whitelist/str(e) | RESOLVED | 09 s1.3, s1.2 (error_id), 03 s12 (license_numbers off), test in 03 s16 |
| 4 sync bound | PARTIAL | statement_timeout is per statement; ItemPivotService.build issues many statements, total unbounded. gunicorn/nginx timeout "verify in Phase 3", licence cap value "OPEN" (03 s11). SET LOCAL inside one atomic() also holds a long transaction |
| 5 IDOR | RESOLVED for definitions/versions/audit/inspect (03 s12, 09 s1.3); NEW gaps below (export-task, media) |
| 6 audit append-only | PARTIAL | see B4 |
| 7 self-approval | PARTIAL | see B1 |
| 8 inspector | RESOLVED | 09 s3.16, 03 s12 (serializer redaction); residual P3 below |
| 9 limits | RESOLVED (spec) | 03 V14; implementation note P3-1 |
| 10 throttles | PARTIAL | see B8 |
| 11 CAS/TOCTOU | RESOLVED | 09 s3.8, 03 s13 |
| 12 frontend | RESOLVED w/ P3 | text-only rendering, formula-prefix, sheet_name, 403 tests present |
| 13 raw cache | RESOLVED | 03 s10 + test; Redis is shared (settings.py:390) so the data_version token is valid across workers |

## B. New / remaining findings
B1 P1 Second-user rule is bypassable. (a) 09 row 6 PATCH lets the BUILD author change `visibility`; the approver rule is stated only for publish/unarchive (3.8/3.9). Publish PRIVATE, then PATCH to ALL_REPORT_VIEWERS = shared report with no approval. (b) "not the author" is defined against definition owner; a REPORT_ADMIN who edits someone else's draft then publishes is a non-owner approving their own change. (c) superuser passes BaseRolePermission unconditionally; the doc never says the rule binds superusers. Two accounts held by one person cannot be detected by design (document as residual, mitigate with audit). Fix: widening visibility on a published/any definition requires the same approver rule; approver must differ from `created_by` of EVERY version since the last published one and from the owner; apply to superuser; recorded actor+approver (already planned).
B2 P1 Admin-class mismatch. 09 s1.3 defines ADMIN = `REPORT_BUILDER` read. Rows 21 (audit), 24 (admin list), 20 (all executions) are documented ADMIN/REPORT_ADMIN, but BaseRolePermission grants GET to read roles (permissions.py:19-23), so every builder would pass has_permission. Row 20 relies on get_queryset own-rows only. Fix: separate classes: read=REPORT_ADMIN for rows 21/24; row 20 keeps own-rows filter in get_queryset plus test with a builder token.
B3 P1 Export download is not owner-bound. CeleryTaskTracker has no user column, so "404 for another user's task" (09 3.15) has no storage; adding a column ALTERs an existing table (contradicts 02 no-ALTER). Download goes via ProtectedMediaView: `exports/` needs LicensePermission roles (media.py), so a REPORT_VIEWER-only caller cannot fetch their own export, while any licence-role user can fetch anyone's if the filename is guessable (field-restricted/export_roles content). Fix: store owner in a dynrep-owned row (e.g. ReportExecutionLog already has user: key the task_id to it), serve the file through an owner-checked endpoint (or a dedicated `dynrep_exports/<uuid4>/` prefix mapped in `_required_read_roles` to an owner check), random unguessable names, retention delete.
B4 P1 Audit immutability as written is not implementable. DB has ONE role (settings.py:201-210: lmanagement runs app, migrations and owns tables), so `REVOKE UPDATE, DELETE ... FROM app role` is a no-op/self-defeating (owner can re-grant). Trigger via RunSQL in migration is implementable (precedent: license/migrations/0006 RunSQL) but: owner can drop it; TRUNCATE is not blocked by a row trigger (add statement-level BEFORE TRUNCATE); actor/approver FKs with SET_NULL/CASCADE would issue UPDATE/DELETE on user deletion and be blocked by the trigger (use PROTECT/DO_NOTHING plus a username snapshot column); test DB teardown flush must be considered. State the claim honestly: tamper-evident for app-level actors, not against DB owner; optional hash-chain column.
B5 P2 Sync run bound (first-pass 4) still open: give concrete numbers (gunicorn --timeout, nginx proxy_read_timeout), require pre-filters above N licences, run licence counts >cap async, and fail CLOSED if Redis (lock/cache.add) is down.
B6 P2 versions/compare/clone information laundering. Rows 8/9/23 are RUN: a viewer can read draft heads and full history configs (unpublished work, blocked fields) and compare returns diffs naming fields the caller lacks. Fix: RUN sees published versions only; draft/history = author/ADMIN; compare applies effective-config stripping. Row 22 clone must re-run V5 against the cloner, reset visibility to PRIVATE and owner to caller (else a builder lacking a field inherits it), and not copy `needs_migration`/approval state. GET 5 returns raw `company_ids` to any viewer while the inspector masks them (3.16): decide one rule.
B7 P2 Slug existence oracle. Global unique slug => 409 `state_conflict` on create and `GET definitions/?slug=` reveal other users' PRIVATE report names (404 policy defeated). Make slug unique per owner or auto-suffix; filter slug lookup by visibility.
B8 P2 Throttles. 600/h `report_preview` vs 600 ms debounce = up to 100 requests/min while editing, exhausted in ~6 min; aborted requests still count. Also `report_run` 60/h is shared by saved-report runs, publish and is low for dashboard viewers. New scopes do not exist in settings.py:299-318 (DRF raises ImproperlyConfigured for a missing scope); a view-level throttle_classes replaces the DEFAULT burst/user classes unless re-listed. Fix: preview ~3000/h or 1.5 s debounce with no-change skip; separate publish scope (strict 30/h exists); list scopes in settings; keep burst.
B9 P2 CORS/ETag. If-Match/If-None-Match are not in the allow list (settings.py:450-466 adds only CSRF/Authorization/Idempotency-Key/x-upload-operation-id; library defaults do not include them) and CORS_EXPOSE_HEADERS (:482) lacks ETag, Location, Retry-After, X-Report-Version, X-Execution-Id. Cross-origin (Vite dev, any split prod) preflight for PATCH/DELETE with If-Match fails and 429 countdown cannot read Retry-After. 04 left this "not verified". Fix: add both lists, or accept body `row_version` everywhere (DELETE currently header-only: allow body/query).
B10 P3 Other
- 413: DATA_UPLOAD_MAX_MEMORY_SIZE is unset (default 2.5 MB) and only fires on request.body; DRF reads the stream, and chunked bodies carry no Content-Length. Implement as a bounded-read custom parser (read 64 KB+1) and set nginx client_max_body_size; do it after authentication.
- Inspector residue for BUILD: ORM model names, filter keys, `ItemPivotReportView.generate_report` callable, registry_hash, estimated_cost/limits; `POST inspect/` and `?explain` do a dry run: put on `report_preview`, not `user` scope (row 19).
- xlsx: `'` prefix shows a literal apostrophe; use writer write_string for text cells (xlsxwriter write() interprets `=`). `status_url`/`download_url` must be same-origin before href use.
- query-param JWT works for GET paths containing "export" (authentication.py), so `export-tasks/` accepts tokens in URLs; keep header-only for it.
- 409 body leaks current_version_no only after visibility passes; ensure 403/author check precedes CAS so a non-author cannot read version counters.
- Double toast for 403 approval_required/export_forbidden accepted by 04 (OD-15); cosmetic.

## C. Remaining changes
P1: (1) B1 visibility-widening + editor-based approver + superuser; (2) B2 split admin/read permission classes; (3) B3 owner-bound export storage/download; (4) B4 audit trigger design, FK on_delete, honest claim.
P2: (5) B5 concrete sync bound + Redis fail-closed; (6) B6 version/compare/clone rules; (7) B7 slug oracle; (8) B8 throttle numbers/settings; (9) B9 CORS headers or body row_version.
P3: (10) B10 items.
