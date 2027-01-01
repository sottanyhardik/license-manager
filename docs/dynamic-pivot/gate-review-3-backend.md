# Phase 2 Gate Review 3 - Backend/Architecture + cross-doc (docs 02/03/04/09)

Verdict: APPROVE WITH CONDITIONS (5 small remaining changes, all doc-only). Body text checked, appendices treated as unverified claims. Read-only.

## Second-pass remaining changes C1-C10
| # | Status | Evidence |
|---|---|---|
| C1 | RESOLVED | 09 s3.2 `cell.balance_qty` is `blocked_open_decision`, `usable: draft_only`, `export_allowed: false`, `unverified: true`; billed likewise; 09 s9 states examples no longer show a blocked field as active. |
| C2 | RESOLVED | 09 s3.2 qty fields `currency: "none"`. |
| C3 | RESOLVED | 03 s8.2 (two lines) and s17.2 F6: error cell EMPTY + status column; no "writes #DIV/0" text left in body. |
| C4 | RESOLVED | 03 s11 rate row: `report_preview` covers `formulas/validate` row 14, `POST inspect/` row 25, `?explain`; matches 09 rows 14/16/19/25. |
| C5 | RESOLVED | 03 s9 table + 09 s1.3: four classes RUN / BUILD / BUILDER (rows 19,20) / ADMIN (rows 21,24); 04 L338 conforms. (New gap N1.) |
| C6 | RESOLVED (new gaps N3-N5) | 03 s8.1/8.2: unit algebra for `*` `/`, function unit rules, explicit DivisionByZero trap, `''` escape, V10 every-save, s3.2 predicate (1)-(4), `expect` error object, `tests`/`result_unit` in s2. |
| C7 | RESOLVED | 09 s3.17 `data_version` is a uuid hex token. |
| C8 | RESOLVED | 02 s15 L353 (`head_version_id` + `published_version_id`, `DynamicReport*Permission`, cache_signals edit removed); 03 s4.3(i) no `additive`. Nit: 02 s3 row 103 / s14 L215 still name `ReportAuditLog` while the row text says `ReportDefinitionEvent` (N6). |
| C9 | RESOLVED | 03 s14 "OD numbering (ONE scheme)": OD-04 reserved; 04 s16 uses `04-OD-n`; OD-18..20 defined in 03 and cited in 09. |
| C10 | RESOLVED | 09 s3.4 filter `slug`; 04 `FieldType` = int/bool, `retired` in status; V4 + 09 s1.2: retired is 422 `field_retired` in every context. |

## Flagged table rows (fix-check)
- 02 line 37: NOT FIXED. The backticked grep regex contains 5 unescaped `|`; row has 9 pipes vs 4 in the 3-column table, so GFM renders extra cells. Escape as `\|` or reword.
- 04 line 20: NOT FIXED. `grep dnd|sortable` has 1 unescaped `|` (5 pipes vs 4). Same fix.

## Fresh sweep: new contradictions
N1. Role gap: RUN = `ReportPermission` roles (09 s1.3, 03 s9) and BUILD read = RUN roles, but `REPORT_BUILDER`/`REPORT_ADMIN` are not in that list. A user holding only REPORT_BUILDER gets 403 on rows 1-3, 5, 8, 9 (RUN) and BUILD GETs. Say RUN includes REPORT_BUILDER/REPORT_ADMIN, or require both groups.
N2. Throttle drift: 03 s11 puts publish/unarchive/restore on `report_publish` (30/h); 09 rows 10 (restore) and 12 (unarchive) show `user`, only row 11 shows `report_publish`; 09 s9 L332 and 02 s15 list only row 11. Align (rows 10, 12-unarchive -> `report_publish`).
N3. Comparison typing: `cmp` unit/currency rule is unspecified, yet 03 s8.1 example `cell.plan_qty != 0` needs a literal to adopt the unit. `null` as an `if`/`coalesce` argument is not covered by "a literal adopts" (number literals only).
N4. Arity clash: 8.1 says `min/max(a, b, ...)` >= 2 args; 8.3 says group-scope `min/max(field)` takes ONE arg. State disambiguation (1 arg = aggregate, group scope only).
N5. `pct(a, b)` defined as `safe_div(100*a, b, null)` which by the `/` rule gives `ratio`, but pct says result unit `pct`. Also `%` result unit unspecified.
N6. 09 s3.15 L247 JSON example `"download_url": null|"/api/media/..."` contradicts the same paragraph and row 26 (`/api/reports/dynamic/export-tasks/{task_id}/download/`). 02 table name drift `ReportAuditLog` vs `ReportDefinitionEvent`.

Checked and consistent: routes rows 1-26 (methods, success codes) between 09, 03 s9/s12, 04; row 26 throttle `export`, header-only JWT in 03 s12/09/04; cache key parts (03 s10 = 02 s14 = 09 s3.17 components); raw key `view:dynrep:raw:...:{data_version}:...`; head/published pointers (02 ER, 03 s13, 09); 409 body, 400 `row_version_required`, 413, 503; error-code tiers; throttle numbers (300/1,800/30/100, 1,500 ms debounce); OD numbering.

## Hand evaluation of 3 formulas (per 03 s8.2)
1. `round(cell.planned_cif / cell.plan_qty, 2)` (the s2 sample): cif / qty -> `price`; `200/4` = 50 -> quantized "50.00" OK; `0/0` -> DivisionUndefined caught first -> `div_zero` OK. Implementable.
2. `if(cell.plan_qty != 0, cell.planned_cif / cell.plan_qty, null)`: lazy branch, so plan_qty 0 -> null (no error). Branch types price vs `null`; comparison qty vs literal 0. Implementable only if N3 is decided.
3. `max(sum(cell.plan_qty))` / `(cell.planned_cif / cell.plan_qty) / cell.plan_qty`: the second is price / qty -> "any other pair" -> 422 `unit_mismatch` (deterministic, acceptable); the first collides with the >= 2 arg rule (N4). `pct(cell.plan_qty, cell.total_qty)`: ratio vs pct result unit is ambiguous (N5).

## Remaining required changes (numbered)
1. Fix the two table rows (02:37, 04:20) by escaping pipes.
2. Resolve N1 (RUN roles must include REPORT_BUILDER/REPORT_ADMIN or state both groups needed).
3. Align throttle scope for restore/unarchive (N2).
4. Grammar closure: cmp unit rule, `null` typing, min/max arity, pct unit, `%` unit (N3-N5).
5. Fix the 09 s3.15 `download_url` example and the 02 `ReportAuditLog` name (N6).
