# Phase 2 Gate Review 2 - Backend/Architecture + cross-doc (docs 02/03/04/09)

Verdict: APPROVE WITH CONDITIONS. Body text checked, not appendices. Read-only; source claims re-verified.

## First-pass changes (1-8)
1 RESOLVED - 03 s10 raw key `view:dynrep:raw:{registry_version()}:{data_version}:{params_hash}`; 02 s14 matches.
2 RESOLVED - 03 s10 S1: random token, `cache.add` seed, `cache.set(uuid4)` in `transaction.on_commit`, no `incr`.
3 RESOLVED - S1 lists LicenseExportItemModel, PurchaseStatus, SionPlanning*, HSN/SION maps + bulk-writer inventory test. Source verified: license/signals.py:220 (docstring "bulk .update()"), :257/:326/:328 updates, :597 `LicenseDetailsModel...update` (cosmetic archived_exporter_name only).
4 RESOLVED in body - 04 s4/4.1/4.2/4.3 follow 09 (id not slug, PATCH, POST run/export, inspect BUILD, 409 body, 400/422, rows 22-25). New drift listed below.
5 RESOLVED - V10 every save (03 V10, 09 1.2, 3.3); `allow_retired` body-only (03 s13, 09 3.7); publish numbering stated once (03 s13, 09 3.8). Nit: mermaid still shows plain draft->published.
6 PARTIAL - identifier/dotted keys, `if`, `as_unit`, `%`, 0/0->div_zero, error propagation, min/max null are now specified. Gaps remain (see C6).
7 RESOLVED - 03 s14 item 2 (`build_registry(policy)`, transitive blocking, 403-before-422, p0_p1 blocks publish). But see C1 (09 examples contradict it).
8 RESOLVED as explicit DEFERRALS - 03 s17.4 + 09 s8.2. Directive A-E text is still unlocated; labels are assumed. Owner must confirm.

## Source re-checks
view:610,632 `str(e)` TRUE. `DATA_UPLOAD_MAX_MEMORY_SIZE` absent TRUE (settings.py:571 sets only DATA_UPLOAD_MAX_NUMBER_FIELDS). signals.py:220-328 and :597 TRUE. R-13 cites 610,633 (+-1, trivial).

## Remaining required changes
C1. 09 s3.2/3.3/3.12 examples show `cell.balance_qty` as `status active`, `usable true`, `export_allowed true`, `unverified false`. 03 s3.2 (default-deny) and s14 make balance fields `blocked_open_decision` while OD-01 is UNDECIDED. Fix the examples or mark them post-decision.
C2. 09 s3.2 gives a qty field `currency: "FC"`. 03 s3.2 requires `none` for qty. Fix the example.
C3. 03 s8.2 (line 238) says "export writes `#DIV/0` text". 09 s3.14 and 03 s17.2 F6 say error cells are written EMPTY. Delete the 03 line.
C4. 03 s11 puts formula validate under scope `report_run`. 09 rows 14/16/25 and 09 s8.2 use `report_preview`. Align 03 s11.
C5. Inspector and execution permission. 09 s1.3 defines BUILD GET as any RUN role. Rows 19/20 and 04 need REPORT_BUILDER (03 s12 says "REPORT_BUILDER+"). Row 24 says REPORT_ADMIN, but ADMIN read = REPORT_BUILDER. Define a BUILDER-read class, or state per row.
C6. Grammar, to make it implementable:
  - Unit of `*`/`/` with a unitless literal or scalar is unspecified (`qty*2` becomes "ratio" and then fails `+`).
  - Unit rules for `abs/floor/ceil/coalesce/if/pct` are unspecified.
  - `DivisionByZero` must be an explicit trap (8.2 lists only InvalidOperation/Overflow, so `x/0` would otherwise yield Infinity).
  - The STRING `''` escape is not expressible in `[^']{0,64}`.
  - 8.2 "mixed-type error at publish/test time" contradicts V10 (type-check on every save).
  - 03 s3.2 rule (a) on `summable_over` vs "group-by includes cell.key" is muddled.
  - How a test `expect` expresses an error: 09 shows "#DIV/0" but 03 uses the id `div_zero`.
  - `calculations[]` in 03 s2 lacks `tests`, `result_unit`.
C7. 09 s3.17 shows `data_version: 811` (integer). 03/02 define it as a uuid hex token. Fix the example.
C8. 02 s15 line 296 still lists "Edited: core/cache_signals.py:327 add view:dynrep:*". 03 S1 and s10 say that file is not edited. Also 03 s4.3(i) still says `additive`. 02 ER uses `current_version_id`, 03/09 use published pointer + head. 02 names `ReportBuilderPermission`, 03 `DynamicReportBuilderPermission`.
C9. OD numbering collision. 04 s16 has its own OD-1..OD-15 (04 OD-3 = formulas, OD-11 = preview cap). 03 uses OD-01..15 (03 OD-11 = formulas). OD-04 is absent in 02/03/09. Rename the 04-local ones (e.g. 04-OD-n) and state OD-04 is unused or reserved.
C10. 09 s8.1 / 04 say list lookup `GET definitions/?slug=`, but 09 s3.4 filters omit `slug`. 04 `FieldType` (integer/boolean/enum) vs 03 (int/bool); 04 `status: retired` is not in 03's status enum. 09 1.2 puts `field_retired` under 400 only, but 3.12 and V13 allow it at run time (422?). State one code.
