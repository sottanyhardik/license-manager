# E126 / E132 oil split — actions required in production

Nothing below has been applied to production. Development-database changes are listed at the end.

## 1. Deploy order
1. Deploy the code.
2. `python manage.py migrate license` — applies
   - `0062_sion_rule_allow_excess_reallocation` (adds `SionPlanningRule.allow_excess_reallocation`, default **True**, so existing rules behave as before);
   - `0063_pivot_columns_palm_kernel_oil` (rewrites the stored pivot column order for **E126** and **E132**: E126 = YEAST, FOOD FLAVOUR, PALM KERNEL OIL, OLIVE OIL, then the rest; "PKO" → "PALM KERNEL OIL" in both). Any custom E126/E132 order set in *Pivot rules → Column order* is overwritten.
3. The pivot response cache key now includes `PIVOT_BUILDER_VERSION`, so stale pivot output is not served after deploy.

## 2. Workbench configuration (manual, owner)
*Planning → SION Workbench → E126 → rule "VEG OIL" (split by %)*: set the **PALM KERNEL OIL** row unit price from **1.70 to 1.80**
(E132's PKO row is already 1.80). New plans use the configured price; actual BOE/allotment qty, CIF and unit price are
always shown as recorded (BOE drill-down).

## 3. Re-plan
After 1–2, run **Plan All** for E126 and E132 (it queues one durable `LicenseReplanRequest` per licence).
Expected effect (see `plan-all-dryrun-before-after.json` for the development run): total planned CIF per licence is
unchanged and never exceeds the live balance; where PKO is already fully debited its plan goes to 0 and the
remaining oil entitlement moves to "Olive Oil and other" / "Cheese and rest" at that member's configured price, which
reduces lower-priority items (e.g. Aluminium Foil) in the CIF waterfall. Review the list before running in production.

## 4. Business rules now in force (owner-approved in this work)
* A BOE item / allotment text names its split member: PKO / PALM KERNEL / CRUDE → PKO; any other named product → the
  "other / rest" member; empty text or text naming both members stays unattributed.
* PKO debited beyond its % share is moved against the other member (`allow_excess_reallocation`; switch off per rule to
  report it as an exception instead).
* A SHORTAGE re-plan clears a stored plan that exceeds the live balance.

## Development database changes made
* Migrations 0062, 0063 applied.
* E126 VEG OIL PKO row (`SionPlanningPercentageRow` 12): 1.70 → 1.80.
* 16 stale over-balance plans cleared, then Plan All run for 34 licences (durable requests, all succeeded);
  rollback snapshot: `plan-all-rollback-snapshot.json`.
