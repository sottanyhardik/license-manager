# 05 - API contracts (additions only)

Existing, unchanged: `/api/sion-planning-rules/*`, `/api/pivot-category-rules/*` (incl. `preview/ reorder/ meta/ test/`), `/api/pivot-column-orders/*`. No renames, no removed fields.

New read-side router, `basename="sion-rules"`, permission `LicensePermission` (same as pivot rules), views thin: parse query -> call `rule_catalog` -> serialize. No writes.

## GET /api/sion-rules/
Query: `norm` (optional, e.g. `E132`), `kind` (`planning|pivot`, repeatable), `active` (default `true`).
200:
```json
{"count": 2, "results": [
 {"kind":"planning","id":58,"norm":"E132","name":"VEG OIL","priority":5,"is_active":true,
  "strategy":"SPLIT_BY_PERCENTAGE","category":null,"version":2,
  "condition":{"op":"and","items":[]},
  "split_rows":[{"import_item_id":159,"item_name":"PALM KERNEL OIL","percentage":"40.000","unit_price":"1.80"},
                {"import_item_id":160,"item_name":"CHEESE ...","percentage":"60.000","unit_price":"7.00"}]},
 {"kind":"pivot","id":12,"norm":"A3627","name":"...","priority":10,"is_active":true,
  "strategy":null,"category":"NUTS","version":null,"condition":{},"split_rows":[]}]}
```
(illustrative values; `condition` is returned exactly as stored.) Decimals are strings. Ordering: norm, kind, priority. Unknown `kind` -> 400 `{"detail": "..."}`.

## POST /api/sion-rules/explain/
Body: `{"norm":"E132","hs_code":"15132110","description":"...","quantity":"100.000","cif":"550.00"}`; `quantity`/`cif` optional; quantity validated to 3dp, Decimal.
200:
```json
{"planning":[{"rule_id":58,"priority":5,"strategy":"SPLIT_BY_PERCENTAGE","matched":true}],
 "pivot":{"category":"...","rule_id":3,"stage":1,"outcome":"CONFIRMED"},
 "split_preview":[{"item":"PALM KERNEL OIL","percentage":"40.000","quantity":"40.000","cif":"72.00"},
                  {"item":"CHEESE ...","percentage":"60.000","quantity":"60.000","cif":"420.00"}]}
```
`pivot` is null when UNMATCHED or AMBIGUOUS (include `"outcome":"AMBIGUOUS"`). Errors: 400 bad decimal/missing norm; 403 no permission. No DB writes; idempotent.

## Additive change to existing responses
None required. Optional (BACKEND-API, low priority): `PivotCategoryRuleSerializer` gains read-only `last_modified_at` only if absent. Skip if not trivial.

## Audit
Pivot rule create/update/delete/reorder write an `ActivityLog` row (type `PIVOT_RULE`, object id, before/after condition JSON) in the viewset's existing save hooks. Planning already audits via version-append + `SION_PLANNING`. Logging failure must not fail the request (try/except + logger), matching planning behaviour (verify when implementing).

## Frontend typing
`frontend/src/services/api/sionRuleApi.ts` (new): `listRules`, `explainLine`; types mirror above; decimals as `string`.
