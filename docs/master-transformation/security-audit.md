# Security audit (read-only) - 2026-12-31, branch feature/fix-to-production

Scope: backend (Django/DRF) and frontend (React). Method: index plus targeted source reads and greps. Not a pen test. Nothing was executed against a running system.

## Overall
The posture is good. I found no raw-SQL injection, no unintended open viewset, no path traversal and no CSRF bypass.

- Default DRF permission is IsAuthenticated.
- Only 61 view classes exist. Every file that defines views sets permission_classes or get_permissions, except the three listed below.
- Raw `cursor()` use is limited to materialized views, management commands and the health check. I found no `.extra()`, `RawSQL` or `.raw()`.
- Protected media is path-confined with `realpath` and applies role checks per document prefix.
- Production settings have a fail-fast validator for DEBUG, SECRET_KEY, ALLOWED_HOSTS, secure cookies and HSTS.
- CORS is explicit and credentialed, with no wildcard.
- Password reset is anti-enumeration, throttled, and checks password validators.
- Sync endpoints use peer-token auth only.

## P1
1. **Logout does not revoke the access token.**
   - Location: `backend/apps/accounts/views/auth.py:40-56`, `backend/apps/core/authentication.py:69-74`.
   - The deny-list model `RevokedAccessToken` (`backend/apps/accounts/models.py:127`) is only read. Nothing in the app writes to it.
   - Effect: a leaked access token stays valid for 30 minutes after logout, and the "immediate revocation" the code comment promises does not exist.
   - Fix: on logout, store the request's access `jti`. On password change or reset, also blacklist the user's outstanding refresh tokens.
   - Confidence: high (grep shows no writer).

2. **Password reset and change do not invalidate existing sessions.**
   - Location: `backend/apps/accounts/views/password.py` (confirm view, `user.save()`, and ChangePasswordView).
   - Effect: a refresh token (7 days) stolen before a reset survives the reset.
   - Fix: blacklist all OutstandingTokens for the user. Add a JWT claim tied to a password-hash or version check.
   - Confidence: high.

## P2
3. **Bearer token in the query string.**
   - Location: `backend/apps/core/authentication.py:15-60`, `backend/apps/core/middleware.py:38-49`.
   - Any GET whose path contains `download`, `pdf`, `excel`, `export` and similar words accepts `?access_token=`. The token then lands in nginx logs, browser history and Referer headers. Whether it is the real access token is unverified.
   - The keyword match is a substring match on the path, so a future route containing "export" silently accepts it.
   - Fix: use short-lived single-use download tickets, as the invoice token flow already does. Failing that, use exact path allow-listing.
   - Confidence: medium-high.

4. **Media served inline from the API origin.**
   - Location: `backend/apps/core/views/media.py:154-169`.
   - `Content-Disposition: inline` is used for user-uploaded files. Only prefix-based roles are checked, and no extension or content-type allow-list exists.
   - Upload views (`backend/apps/license/views/ledger.py:328`, `backend/apps/license/views/license.py:1192`, `backend/apps/trade/views.py:298`) have no extension or MIME validation. An HTML or SVG upload would execute same-origin, and the SPA stores its JWT in localStorage (`frontend/src/context/AuthContext.tsx`). That makes stored XSS lead to token theft.
   - Fix: add `X-Content-Type-Options: nosniff` and `Content-Security-Policy: sandbox`. Serve non-PDF/image types as attachment. Validate uploads against an extension allow-list.
   - Confidence: medium. I did not confirm which upload paths store files under `media/`.

5. **Unprefixed media paths are open to any authenticated user.**
   - Location: `backend/apps/core/views/media.py:112`. `_required_read_roles` returns None for `avatars/` and `entity_*/`, which skips the role check.
   - Effect: a low-privilege role can read any file under those prefixes by guessing the path.
   - Fix: default-deny, so unknown prefixes need a role.
   - Confidence: medium.

6. **Throttle and CSRF assumptions.**
   - Location: `backend/lmanagement/settings.py:162`, `:290-310`.
   - `DisableCSRFForAPIMiddleware` is safe as written, because it only skips CSRF for bearer or query-token requests. A query-token request on a state-changing method is rejected earlier. Keep that coupling, since it depends on the GET/HEAD restriction.
   - `NUM_PROXIES=1` must match the real proxy chain. Otherwise throttle keys, and the login throttle in particular, can be spoofed through X-Forwarded-For.

7. **Bundled dev SECRET_KEY default.**
   - Location: `backend/lmanagement/settings.py:40-45`.
   - It is only rejected when IS_PRODUCTION validation runs. Confirm that deploys set the production flag, or a default-key deployment becomes forgeable-JWT.
   - Confidence: medium. Verify the deploy env.

## P3
8. **Stale docstring.** `backend/apps/license/views/inventory_balance_viewset.py:23` says "AllowAny" but the code uses ReportPermission. The code is correct, so fix the doc.
9. **Intentional AllowAny endpoints** (verified acceptable):
   - Health check (`backend/apps/core/views/health.py:20`). Confirm it returns no version or DB detail.
   - Login (`backend/apps/accounts/views/auth.py:17`). Throttled at 10/min.
   - Password reset (`backend/apps/accounts/views/password.py:32,80`). Throttled at 5/hour.
   - Invoice token link (`backend/apps/trade/views_invoice_documents.py:41`). Hashed token, 2 views, expiry, audit trail and company binding.
10. **`fields = "__all__"` on many serializers** (`backend/apps/core/serializers/models.py` has 15+ occurrences). It is currently masters only. A new sensitive column on those models would leak automatically. Prefer explicit field lists.
11. **Reflected exception text.** `backend/apps/bill_of_entry/views/parse_pdf.py:209-214` returns `f"Failed to parse PDF: {exc}"`. This is low risk, but it leaks internals. Return a generic message and log the detail.
12. **`/api/media` files are readable by `.env`-style assumptions**: `.env` is tracked in git but empty (0 bytes), so no secrets leak. Remove it from tracking anyway.
13. **Audit logging.** `ActivityLogMiddleware` logs mutating requests and login/logout in a background thread, with failures swallowed (`backend/apps/core/middleware.py:138-187`).
    - Failed logins are not logged, as far as I saw.
    - Logging is best-effort, so entries can be lost. Treat it as an operational log, not tamper-evident audit.
    - Add failed-login logging and lockout or alerting.

## Not checked
- Per-viewset `get_queryset` object-level scoping. Tenancy is single-org by owner decision, so IDOR risk is role-based only.
- Frontend route guards. The server enforces the roles that matter.
- nginx config.
- Dependency CVEs.
- The master-data-service.

## Remediation order
1. Revoke the access token on logout and blacklist refresh tokens on password change or reset (P1 #1, #2).
2. Harden media: nosniff, CSP sandbox, attachment disposition, upload validation, default-deny prefixes (P2 #4, #5).
3. Replace query-string tokens with download tickets (P2 #3).
4. Verify production env: IS_PRODUCTION flag, SECRET_KEY, NUM_PROXIES (P2 #6, #7).
5. P3 cleanups.

## Restricted-role scan (2026-12-31, pytest test DB, no shared data)

Method: one user per role (15 roles) + a no-role user + anonymous + superuser; GET and empty-body POST against all 125 parameterless `/api/` routes (auth/sync/docs routes skipped). Black-box only; object-level (detail) routes and valid-payload writes were NOT covered.

- Anonymous: 401/403 on every route, GET and POST.
- Viewer roles and no-role: POST is 403 everywhere except the by-design exceptions below. Managers reach only their own domain (e.g. ALLOTMENT_MANAGER gets allotments, BOE_MANAGER gets BOE, USER_MANAGER gets auth/users, nobody else).
- By design (any authenticated user): `/api/dashboard/` (payload filtered by role; no-role gets an empty payload), `/api/masters/*` GET (dropdown data; writes 403), `/api/tasks/` (personal, scoped to creator/assignee), `POST /api/import-item-suggestion/` (read-only lookup), `/api/auth/me/`.
- Read-style POSTs by design: `licenses/bulk-balance-excel/` (LICENSE_VIEWER, TRADE_VIEWER), `license-ledger/download-*` (TRADE_VIEWER; returned 400 validation, i.e. it is allowed to request a download).
- Defect found: DEF-005 (500 on `POST /api/payments/`).
- Not trustworthy: the SUPERUSER column (the scan tripped the 429 rate limit); superuser access was not re-verified here.
- Not done: object-level permission checks on detail routes, valid-payload write attempts per role, and per-role UI checks in the browser.

## Object-level / detail-route checks (2026-12-31, pytest test DB, fixtures only)

Scope note: the app is single-organisation (owner decision: licence, BOE and trade endpoints are role-gated only; do not add company scoping), so there is no cross-company boundary to test. "Object-level" here means role gating on detail routes, per-object scoping where it exists (tasks, users), and ID handling.

Method: every `*-detail` route whose model had a seeded row (10 routes: auth/users, licenses, license-items, allotments, bill-of-entries, trades, lines, masters companies/ports/item-names) probed with GET, empty PATCH and DELETE (each write inside a rolled-back savepoint) for 15 roles, no-role, anonymous and superuser, comparing against the same role's list route. Plus targeted tests for users, tasks, malformed IDs and valid-payload writes.

Verified:
- Detail routes match their list routes for every role (no detail route more open than its list). Managers read/write their domain; viewers read, writes 403; unrelated roles 403; anonymous 401. USER_MANAGER writes master data by explicit design (permissions.py ~L195-230).
- Malformed/hostile IDs (`abc`, `-1`, `0`, 99999999, `1' OR 1=1`, `1;DROP`) on licences, trades, allotments: 404/403 for authorised roles, 401 anonymous, no 5xx.
- Valid-payload writes: LICENSE_VIEWER PATCH licence 403, LICENSE_MANAGER PATCH 200; TRADE_VIEWER and ALLOTMENT_MANAGER PATCH trade 403; ALLOTMENT_MANAGER DELETE licence 403.
- Tasks: assignee and superuser can read/edit; a stranger gets 404 on GET/PATCH/DELETE/reassign and an empty list; assigning to a nonexistent user 400; `created_by` is not client-spoofable. Task creator access is broken: DEF-007.
- Users: non-USER_MANAGER roles get 403 on list and detail; `/auth/me` ignores `roles`/`is_superuser` in the body; USER_MANAGER cannot create a superuser, delete a superuser, or delete themselves.

Found: DEF-006 (USER_MANAGER takeover of superuser accounts, P1), DEF-007 (task creator scoping, P2).

Still NOT verified: detail routes with no seeded fixture (most nested/export/ledger routes), custom detail actions beyond tasks and reset-password, per-role valid-payload writes on every writable route, superuser behaviour under rate limiting, and the browser UI.

## Role-permission matrix (2026-12-31)
Backend: `backend/apps/accounts/tests/test_role_permission_matrix.py` (96 tests in the file; `apps/accounts` overall 114 pass + 1 strict xfail). 15 role profiles x 21 endpoints (read), x writable endpoints (POST empty body; DELETE on 7 CRUD collections), so the matrix never creates or removes data.
- Read and write access matches the permission classes for every role. Anonymous -> 401 everywhere. `is_staff` or no roles grants nothing. Superuser passes every gate.
- Reconciliation writes need TRADE_MANAGER **and** BOE_MANAGER (verified: either alone, or both viewers, is denied).
- Escalation: a USER_MANAGER cannot list/read/edit/delete/reset-password of superuser or staff (404), cannot mint a superuser/staff, cannot promote self; `/auth/me` cannot change `is_superuser`/`is_staff`/roles; throttle admin endpoints deny role users; a deactivated user's live token stops working; removing a role takes effect immediately on an existing token.
- Company PAN/GST/bank fields are masked for all but USER/LICENSE/TRADE/BOE managers and ACCOUNT_ACCESS.
- Masters writes denied to all viewer roles.
Browser: `frontend/e2e/role-ui.real.spec.ts` (15 pass): 5 profiles x 22 routes redirect to /403 correctly; header menus (opened) offer only links the role can open; viewers see no create/edit links.
Findings: DEF-010 (BOE roles on licence overview), DEF-011 (unknown roles silently dropped), OBS-001 (masters list unguarded by design).
Not covered: object-level/tenant isolation (single-org by owner decision), media/protected-file access per role, role changes mid-session in the SPA, UI hiding of per-row action buttons beyond the licence list.
