# TESTING_STRATEGY (Playwright browser suite, Agent 12)

## Layout
- `tests/e2e/playwright.config.ts` - projects `desktop` (1440x900), `tablet-768`, `mobile-390`; trace/video/screenshot retain-on-failure; 1 worker; `globalSetup` logs in once via the UI (credentials from `LM_USERNAME`/`LM_PASSWORD`, never logged; `.session.json` is git-excluded) because login is throttled to 10/min.
- `tests/e2e/fixtures.ts` - auto `monitor` fixture: fails any test with a console error / pageerror, a 5xx response or a failed request. HTTP 429 console lines (API throttle) are deliberately not counted as app errors. Also `visit()` (not blank, no error boundary), `firstId()` (GET only), `signIn()`.
- Specs: auth, dashboard, license, boe, allotment, trade, planning, reporting, navigation, responsive, smoke. `routes.ts` enumerates every path in ROUTE_INVENTORY.md (param routes resolved via GET at runtime).
- Read-only: only navigation, GET, and one deliberate invalid-login POST. Nothing is created/edited/deleted.
- `frontend/node_modules` must be reachable: `ln -s ../../frontend/node_modules tests/e2e/node_modules`.
- Run: `cd tests/e2e && LM_USERNAME=... LM_PASSWORD=... npx playwright test -c playwright.config.ts [--project=desktop]`

## Coverage per spec
Route loads / not blank / no console errors / no 5xx (all routes x 3 viewports); invalid login shows an error (desktop only); anonymous redirect; list renders table/cards/empty state (licenses, BOE, allotments, trades); create control opens a dialog or create page (Esc closes dialog); command palette opens/closes; sidebar/off-canvas nav navigates; 404 page; no page-level horizontal overflow on 7 key routes at each viewport; API 401 without token.

## Real results (main-checkout Vite :5173 / API :8000, current code of this branch, 2027-01-01)
- Final full run: **177 passed, 2 skipped (invalid-login on tablet/mobile by design), 4 failed** of 183 (10.5 min).
- The 4 failures (`/license-ledger`, `/incentive-licenses`, `/masters/companies`, `/settings`, desktop) were `net::ERR_CONNECTION_REFUSED` / login-redirect timeouts while the shared dev servers were restarting. Re-run of exactly those 4: **4 passed**. Classified as environment flakiness, not app defects.
- Earlier run of the same suite (after fixing test-side selectors): 178 passed, 3 failed (nav test on all viewports - test bug, fixed: groups start collapsed, off-canvas drawer `#mobile-navigation-drawer` on tablet/mobile; now 3/3 pass).

## Genuine app defects / observations
- No route returned 5xx and none threw a console error or hit the error boundary in a clean run; no horizontal overflow at 390/768/1440 on the key routes.
- Observation (not a UI defect): the API rate limit is easy to hit from automation - a first full run produced many HTTP 429 (login 10/min and general API). The login POST in particular made an initial per-test sign-in design unusable. Consider a documented test-user throttle exemption for CI.
- Observation: the desktop sidebar groups are collapsed unless the active route is in the group; the link is not reachable until the group is opened (expected, but tests must account for it).

## Gaps (not verified)
Data-mutating flows (create/edit/delete, allocation, BOE transfer), role-restricted routes with non-admin users, dark mode, a11y (existing `frontend/e2e/a11y-*.real.spec.ts` cover this separately), `/license-ledger/download-requests/:id`, `/license-ledger/package-readiness/:jobId`, and `/masters/:entity` other than `companies` were not exercised. `/pdf-viewer` only loaded without parameters.
