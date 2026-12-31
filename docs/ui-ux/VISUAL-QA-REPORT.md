# Visual QA Report (running log)

## Round 1 — after tokens + Button (Phase C step 1-2)
Capture: `frontend/e2e/ledger.screenshots.spec.ts` (mocked API, empty data, no real data). Output: `docs/ui-ux/screenshots/*.png` + `axe-summary.json`. 10 routes × (light 1440, light 390, dark 1440) = 30 captures.
Axe serious/critical (WCAG 2.2 AA): first capture ~28 of 30 pages affected; after fixes 12 of 30.

Fixed this round: dark text on primary `<a>` buttons (unlayered `a{color}` + `color:inherit` hack replaced by a layered rule), unlabeled mobile quick-action buttons, brand link name, 10.5px/40%-opacity footer text, disabled-field text contrast, password-toggle target size.

Remaining (carry to Phase D/E): `label(1)` on /licenses/create (file input), `link-name(1)` at 390 on list pages, `color-contrast` on /allotments, /bill-of-entries, /trades, 404 page; empty-data only (tables with rows not yet captured; needs seeded dev data).
Not covered: tablet/other widths, hover/focus/open-menu states, forms with data.

## Round 2 — four-size typography + AppHeader (2026-12-31)
Capture: 31 routes x (light 1440, light 390, dark 1440) = 93 captures with computed-style metrics (`screenshots/metrics.json`).
- Distinct computed font sizes across all 93 pages: only 12/14/16/20 px (was 13+ distinct incl. 7-11px, 13px, 13.5px, 18px, 24px...).
- AppHeader height: 60 px on all 87 pages that render it (was 56 desktop / 48 mobile). The other 6 are login / 404 (no shell by design).
- No horizontal overflow on any captured page.
- Page title: h1 20 px at identical position (54,125) on all list/report/profile/admin pages; exceptions: /planning (own toolbar), /licenses/create (sticky variant, 8 px higher), login/404 (centred).
- Fixed: Search button label overflowing onto theme toggle in header.
