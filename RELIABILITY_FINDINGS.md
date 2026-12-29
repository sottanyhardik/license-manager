# Reliability findings (static read-only audit; not exhaustive; nothing here is verified by a failing test yet)
| ID | Sev | Where | Finding | Status |
|---|---|---|---|---|
| F-B1 | P1 | backend/apps/core/scripts/calculate_balance.py:54,65,90,137 | debited CIF summed as float feeding allotted/debited value | FIXED (BUSINESS-RULE CHANGE, owner-requested, auditor APPROVED): CIF Decimal + HALF_UP 2dp. Stored values differ only for a half-cent DEBIT sum (3-dp ledger imports); local DB: 0 of 8,063 items affected, production not checked |
| F-B2 | P1 | same :187 | stored-vs-computed compare via float() can skip a real update | FIXED (Decimal compare, same change) |
| F-B3 | P2 | bill_of_entry/services/boe_service.py:372-400 | BOE prefill CIF in float | FIXED: Decimal, 2dp HALF_UP, floats only at the JSON edge (shape unchanged). Also found+fixed latent 500 on zero-CIF allotment items (non-existent `unit_price`); intended fallback pricing rule = OPEN owner question |
| F-B4 | P2 | license/services/item_report_financials.py (view casts at item_report.py:410,436 are JSON-edge conversions) | unit price divided in float (0.3/0.1 = 2.9999999999999996) | FIXED: Decimal division, float result (shape unchanged) |
| F-B5 | P2 | license/models/header.py:632 | float casts of SWP/cheese/WPC unit prices | NOT A DEFECT, no change: they feed scipy linprog (`optimize_milk_distribution`), a float LP solver; results return via lossless `_to_decimal`. Removing the float = replacing the allocation solver (allocation behaviour, needs owner approval) |
| F-B6 | P2 | allotment/api/views.py:23-28 | `except Exception: pass` hides rate lookup failure | FIXED (uncommitted): logged, behaviour unchanged) |
| F-B7 | P2 | license/models/items.py:406-415 | broad except in `usable` | NOT A DEFECT (dead branch): the guard `hasattr(self,"item")` is always False on LicenseImportItemsModel (it has only `items` M2M), so the try body never runs and `usable` always returns the round_down(credit qty) value; no non-test caller. Reviving the old_quantity branch would be a BUSINESS-RULE CHANGE, owner decision. Signal swallow logged separately |
| F-B8 | P2 | core/tasks.py:13-26 | failed FX sync reported as Celery SUCCESS, no retry | FIXED (re-raise, time limit, no retry: DGFT 403 is not transient) |
| F-B9 | P2 | core/tasks_materialized_views.py | audit was wrong on swallowing (already re-raised); no time_limit/retry | FIXED (limits + OperationalError retry) |
| F-B10-12 | P2 | license/tasks.py:109,171; core/sync/tasks.py | sync tasks: FIXED (time limits only; periodic + idempotent). license tasks: FIXED (uncommitted): limits 600/660, retry on OperationalError, ledger upload in one transaction (rolls back partial import)|
| F-B15 | P3 | core/views/activity_log.py:27 | pagination disabled | FIXED (uncommitted): already capped (default 100, max 1000); added optional ?offset, bare list kept |
| F-B18 | P3 | HTTP path | no request-ID middleware | FIXED (uncommitted): RequestIDMiddleware + X-Request-ID response header; log correlation not wired (no LOGGING config) |
| F-B13, F-B14, F-B16, F-B17 | - | - | ids not present in this tracker or the audit output kept in the repo | NOT TRACKED: cannot be fixed without the original description |
| F-F1 | P2 | frontend tokens in localStorage | XSS exposure; cookie move = backend change | RECOMMENDATION |
| F-F3 | P2 | AllotmentFormModal.tsx:215-235 | parseFloat money math (suggestion only; backend recomputes - unverified) | FIXED (uncommitted): exact BigInt decimal helper (utils/exactDecimal.ts, 5 tests); form suggestions no longer use float; no component test |
| F-F9 | P3 | api axios GET dedupe key | nested params dropped from key -> possible wrong collapse | FIXED (uncommitted): recursive stable key + responseType in key; 4 tests, red on old code |
| F-F10 | P3 | App.tsx | single error boundary, no per-route reset | FIXED (uncommitted): ErrorBoundary resetKey + Try again; AdminLayout wraps page in a per-route boundary (nav survives, resets on navigation); 3 tests |
| F-F14 | - | AllotmentAction.tsx:1138 | FALSE POSITIVE: .catch with toast already present | CLOSED |
| F-F5 | P3 | Settings.tsx:204 | empty catch -> toast.error | FIXED (eslint+tsc clean) |
| B-1 | P3 | test_output_item_persistence | stale: expected rule versions removed by migration 0087 | FIXED test, pass |
| B-2 | P3 | test_product_matching_migrations | stale: table list lacked license_itempivotsnapshot (0088) | FIXED test, pass |
| B-3 | P3 | test_masters_query_count | 41 seeded item names + 10 > page_size 50 | FIXED test (page_size 200), pass |
| B-4 | P3 | 7 test files | unused imports (ruff F401) | FIXED |
| B-5 | P2 | tests/architecture | ORM-writes-in-views ratchet fails | FIXED (d2ec0fbf, service extraction; baseline not raised) |

Security audit (static; 0 P0 / 2 P1 / 9 P2 / 7 P3; the deployment and server-config folders were not readable by the guard hook and were not reviewed):
- S-1 P1 db-tools.sh:27,30 + backend/setup/* hold literal DB passwords in git. Rotate; history not cleaned.
- S-2 P1 license/api/views/ledger.py TRADE_VIEWER could upload/overwrite or link purchase invoice copies. FIXED: `upload` and `recover-orphan` now need TRADE_MANAGER / LICENSE_MANAGER / LEDGER_MANAGER (new LicenseLedgerPackageWritePermission). Package creation/download stays open to viewers. PERMISSION CHANGE, requested by owner.
- S-3 P2 password change/reset did not revoke refresh tokens. FIXED: all three flows (forgot-password confirm, admin reset, self change) blacklist the user's outstanding refresh tokens in the same transaction as set_password; self change keeps the caller's session (optional `refresh` field, sent by ChangePasswordForm). Access tokens (30 min) are stateless and still expire on their own.
- S-4 P2 /admin/ has no nginx rate limit. FIXED (uncommitted): 5r/s per IP, burst 10, 429; 4 TLS/HTTP configs; test added. Not deployed.
- S-5/6 P2 SECRET_KEY fallback + ALLOWED_HOSTS=* unless DJANGO_ENVIRONMENT=production (main + master-data-service). FIXED: backend refuses the fallback key when any non-local host is configured; MDS refuses the fallback key and `*` hosts in production mode (DEBUG off, not testing) and defaults unset hosts to local-only. DEPLOY NOTE: each server must have DJANGO_SECRET_KEY (backend) / SECRET_KEY + ALLOWED_HOSTS (MDS) set before this ships, or the process will not start.
- S-7 P2 nginx /index.html (and /static/, /assets/, /media/ in the http-only config; MDS /static/) dropped the server-level security headers. FIXED in the 5 repo configs by repeating each file's own server-level headers in every location that sets add_header; pinned by tests/test_nginx_security_headers.py. NOT DEPLOYED: servers keep the old config until it is rolled out; `nginx -t` not run (nginx not installed locally).
- S-8 P2 no CSP; tokens in localStorage. CSP: Report-Only shipped in 4 nginx confs (uncommitted, not deployed); flip to enforcing after a clean console. Tokens-in-localStorage: OPEN (auth redesign, owner decision).
- S-9 P2 licence PDF upload has no size/type/page cap. FIXED (uncommitted): view reuses validate_boe_pdf (10 MB, %PDF-, no active content, 50 pages; BOE_PDF_* settings).
- S-10/11 P2 db-tools.sh: restore ON_ERROR_STOP FIXED (uncommitted; psql restore path now exits non-zero on SQL errors and shows the last 15 stderr lines; not executed, it drops the local DB). Remote /tmp dumps now `umask 077` (0600), script umask 077 for local copies (uncommitted, not executed).
- S-12..18 P3 (triaged; uncommitted):
  - S-14 QR fetch redirects: FIXED (manual hop-by-hop DGFT host check, max 5, http/https only).
  - S-15 XFF audit IP: FIXED (last XFF entry, the one nginx appends; first is spoofable).
  - S-16 proxy URL logged: FIXED (host only; URL may carry credentials).
  - S-18 update-balance missing task: FIXED (cherry-pick of 9ffec366 restores `license.update_all_license_balances` + beat 10am/8pm IST; BUSINESS-RULE CHANGE: null threshold 500 -> 100; balance write moved to services/balance_store.py for the architecture ratchet). cif-balance-auditor: CHANGES NEEDED -> owner decided 2026-12-28: is_active deactivate-only, null threshold 100 everywhere (core.constants.NULL_BALANCE_THRESHOLD; list/report filters 200 and validation 500 moved to 100). Follow-up uncommitted.
  - S-12 media default-allow prefixes: OPEN (avatars/, entity_* are intentionally any-authenticated; deny-by-default could break them; owner decision).
  - S-13 http login fallback: NOT LOCATED (no http fallback found in Login.tsx/axios/accounts); needs the original audit pointer.
  - S-17 raw str(e) in 500s: FIXED (uncommitted): 25 unexpected-error handlers in report/allotment/trade/license views now return the generic message via the existing core.utils.exceptions.api_error (logs the traceback). Left as is: 4xx domain/validation messages (item_pivot_intelligence, serializers, parse_pdf 400).
