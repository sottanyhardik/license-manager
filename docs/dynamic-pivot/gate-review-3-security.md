# Phase 2 Gate Review 3 - Security/Performance (third pass)

Verdict: APPROVE WITH CONDITIONS. No P0, no P1. One P2 spec contradiction (visibility-widening PATCH is unsatisfiable as written, fail-safe) plus P3 items. Status taken from BODY text of 02/03/04/09 (second-pass appendices not trusted) and checked against source.
Source verified: accounts/permissions.py:5-49, accounts/models.py:114, core/authentication.py (keywords incl. 'download','export'), core/views/media.py (prefix map; unknown prefix = any authenticated user; realpath confinement), core/models.py:775 (CeleryTaskTracker, no user column), settings.py:296-325 (no report_* scopes yet), :448-483 (CORS), :389-395 (django-redis, no IGNORE_EXCEPTIONS), nginx-license-manager.conf (300s timeouts, 100M body), user_management.py (users are deactivated, never .delete()d).

## A. Second-pass findings
| # | Status | Evidence |
|---|---|---|
| B1 approver rule | PARTIAL | Widening PATCH, editors-since-publish, superuser binding now in 03 s13 / 09 rows 6,11. Bypass attempts: two accounts = documented residual; restore (creates a version by the restorer, disqualifies them); clone (PRIVATE, owner=caller, starts at v1); rename-then-widen (widen is caught on any PATCH of a published def; on an unpublished def publish catches it); publish-PRIVATE-then-widen (caught). No bypass found. DEFECT: rule (b) requires the approver NOT be "the author of the pending visibility change", but in a single PATCH the caller IS the author; owner is excluded as owner, admin excluded as author, so widening a published def can never succeed (UI 04 s6 even tells the user to ask an admin to "press Publish", but the visibility was never saved). Fail-safe, not exploitable, but unimplementable (see P2-1) |
| B2 permission classes | RESOLVED | Verified: BaseRolePermission read=REPORT_ADMIN, write=REPORT_ADMIN works for GET and writes; BUILDER (read=write=builder+admin) works; RUN needs the has_permission override of LicenseReadOnlyPermission (stated). Superuser bypass cannot be closed at class level (permissions.py:11); the doc closes it where it matters (approver rule in service layer; superuser sees all, accepted) |
| B3 export owner-bound | RESOLVED (design) | Implementable: owner in ReportExecutionLog(task_id,user), file at dynrep_exports/<uuid4>/<random>.xlsx, served only by row 26 which resolves the path from the DB row (no client path, so no traversal/IDOR), 404 for non-owner, header-only JWT. Residual P3-2 |
| B4 audit trigger | RESOLVED | Row trigger + statement TRUNCATE trigger via RunSQL (precedent license/migrations/0006), reverse_sql drops triggers before table drop (reversible), DO_NOTHING FKs plus username snapshot (safe: users never hard-deleted), honest "tamper-evident not tamper-proof" claim. Test DB: TransactionTestCase flush TRUNCATEs every table, so conftest must set the dynrep.allow_truncate GUC on that connection (stated); TestCase rolls back |
| B5 sync bound / Redis | RESOLVED w/ P3 | Numbers given (gunicorn 120 s, nginx 130 s, 1,000 sync licences); Redis fail-closed is implementable (no IGNORE_EXCEPTIONS, so cache.add raises). Residual P3-3, P3-4 |
| B6 versions/compare/clone | RESOLVED | published-only for RUN, compare on effective config, clone re-V5 + PRIVATE + owner=caller |
| B7 slug oracle | RESOLVED | unique(owner,slug), ?slug= within visible queryset |
| B8 throttles | RESOLVED (spec) | 1,800/h vs 1,500 ms debounce + skip-unchanged = max 40/min = 2,400/h continuous, so ~45 min of non-stop typing per hour; acceptable. Scopes are listed for settings.py with default classes re-listed. Still unimplemented in settings.py (expected, Phase 3 gate item). The shared `user` 3,000/h also counts previews (P3-6) |
| B9 CORS/ETag | RESOLVED | Both lists specified (09 s4) with body row_version / ?row_version / retry_after_s fallback that needs no custom header; settings.py:453/483 confirmed to lack them today |
| B10 413 / inspector / xlsx / query-token / CAS order | RESOLVED | bounded-read + nginx 64k; write_string; header-only JWT on export-tasks; authorization before CAS; POST inspect on report_preview |

## B. Fresh adversarial pass (new from second-pass edits)
- 503 panel: generic text, no backend detail; 500 uses error_id. No leak.
- Slug rule: per-owner unique, lookup visibility-filtered. No oracle; side effect: an ADMIN/RUN `?slug=` may match several owners (P3-7).
- Preview cache: preview does not write the shared cache and consumes the per-caller effective config; the raw all-fields envelope is never returned directly. No leak found.
- download: unknown-prefix media rule would expose dynrep_exports/ to any authenticated user IF someone learned the 128-bit path; it is never surfaced, but see P3-2.
- Role gap: RUN roles = ReportPermission list, which excludes REPORT_BUILDER/REPORT_ADMIN. A user holding only those groups fails GET definitions/run (fail-closed, not a vulnerability; P3-5).

## C. Remaining changes
P0: none.
P1: none.
P2-1: Resolve the widening-PATCH contradiction (03 s13, 09 rows 6/3.5, 04 s6). Pick one: (a) widening a PUBLISHED definition is accepted only from a caller who is a qualified approver (REPORT_ADMIN, not owner, not editor since last publish); drop "nor the author of the pending change" for this case; or (b) PATCH never widens a published definition (409/403) and widening happens only through publish/unpublish. Update the UI text to match. Add a test: owner PATCH widen = 403, qualified admin PATCH widen = 200 (a), admin who edited the draft = 403.
P3-1: Export task status endpoint must read only status/progress from CeleryTaskTracker, never args/kwargs/result/traceback (may carry params).
P3-2: Defense in depth: store exports outside MEDIA_ROOT, or add a `dynrep_exports/` deny entry in media.py `_required_read_roles` (returns [] so non-superusers get 404); confirm nginx /protected-media/ is internal only.
P3-3: "Unknown licence count => refuse" has a chicken-and-egg first run; add a cheap COUNT pre-query in the adapter, or document that first runs need narrowing params.
P3-4: DRF throttles also use Redis; if Redis is down they raise before the view's 503. Map the cache ConnectionError to 503 in the dynrep exception handler.
P3-5: Add REPORT_BUILDER/REPORT_ADMIN to the RUN read set (or require them to hold a RUN role) so builders/admins can load the registry and run reports.
P3-6: Note that preview traffic also spends the shared `user` 3,000/h budget; consider raising `user` or excluding dynrep preview from it.
P3-7: `?slug=` by non-owners must also take `owner=` (or return the first visible by deterministic order).
P3-8: Phase 3 acceptance checks: conftest sets dynrep.allow_truncate; new throttle scopes present in settings.py; CORS lists updated; nginx 64k + 130 s location; builder-token tests on rows 19-21, 24.
