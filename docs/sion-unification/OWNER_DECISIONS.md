# Owner decisions needed (SION unification)

## E132 rules 58 (VEG OIL 40/60) vs 69 (PALM KERNEL OIL) overlap (Audit D, 2027-01-01)
Fact: stored expressions overlap for lines with exactly one 0406 signal plus 1513 and no CHEESE (see SION_RULE_INVENTORY.md truth table). Today priority (58 p5 over 69 p7) decides. Not changed.
Options: (A) keep as is and pin priority order with a regression test; (B) change rule 69's first clause to "NOT (HSN 0406 OR desc 0406)" so 58/69 become exclusive (data edit via UI, new rule version); (C) make 69 the higher priority (changes which lines get the 40/60 split). Needs owner choice; no edit made. Also correct doc 08 line 59 claim.

## Decisions raised by the architecture pass (2027-01-01). None are built; no package depends on them.
Each item lists alternatives. Until decided, the named capability stays out of scope.

### OD-1 Plan approval stage (plan -> approve -> allot)
Today a saved plan row is active and is the allocation cap at once (EXISTING_SYSTEM_AUDIT A1.3).
Options: (a) keep no approval; planning and allotment stay separate by data type only. (b) additive `approval_status` column on `LicenseItemPlan` (DRAFT/APPROVED); allotment reads only APPROVED; replan must preserve approved rows instead of delete-all. (c) separate plan-header table. (a) is the current state. (b) and (c) touch allotment, pivot, planned report and the delete-all replan, so they need sign-off.

### OD-2 Multi-SION licences (one licence, many SIONs, one plan)
`save_plan_lines_for_license` deletes all plan rows of the licence per SION call and `resolve_plan_sion` returns AMBIGUOUS. Latent: 0 multi-norm licences in the dev DB.
Options: (a) keep single-SION, reject multi-SION licences explicitly. (b) scope the delete per SION. (c) licence-level plan header. Needs owner choice; (b) alters a shared save path.

### OD-3 Manual edit versus replan precedence
A signal-driven replan overwrites manual edits; `PlanningEditor.saveGroup` posts every group (full replace) and drops rule provenance on untouched rows.
Options: (a) manual edits always lose to replan (today). (b) manual rows flagged and preserved by replan. (c) manual edits pin the row until "Reset to engine plan". Changes what the owner sees after any BOE or allotment signal.

### OD-4 Import-item to ItemName mapping metadata (method, confidence, status, approved_by, history)
No storage exists (CONFLICTING_RULES.md). Options: (a) explicit through model on `items` (invasive). (b) additive side table `ImportItemMapping` keyed by (import_item, item_name). (c) derive status read-only and store nothing (this is what package BE-READ does). Approve action, confidence scale and history are excluded until (a) or (b) is chosen.

### OD-5 Multi-match policy
Today every matching filter auto-links. Options: (a) keep. (b) more than one candidate becomes "needs review", not linked. (b) changes behaviour that existing licences rely on, and also needs OD-4.

### OD-6 Synonyms (`SionInputAliasConfig`)
Options: (a) leave unused by the matcher. (b) add an approval flag and make approved synonyms matcher step 4. `alias_normalized` is globally UNIQUE, which conflicts with its scope fields.

### OD-7 Replan on rule save and on ItemNameModel.norms change
Import-item to ItemName M2M changes already enqueue a replan (`signals.py` L201). Rule saves and `ItemNameModel.norms` changes do not. Options: (a) leave. (b) enqueue replans for the SION's licences on rule save (can be thousands of licences; needs a throttle policy). (c) a "stale plan" flag shown in the UI only. Excluded.

### OD-8 Pivot stage filter and D2
The pivot shows every active plan line and falls back to whole-source usage, against D2 (NOT ATTRIBUTED). Fixing needs edits in `item_pivot_service.py`, which holds uncommitted owner changes. Deferred until the owner commits those. Also needs a choice of the stage vocabulary (depends on OD-1).

### OD-9 Spelling `SPLIT_BY_PERCENT` versus `SPLIT_BY_PERCENTAGE`
Both exist in `core.py`. Stored E132/E126 rules use `SPLIT_BY_PERCENT` (dev DB read). The planning write path compares `SPLIT_BY_PERCENTAGE`. Options: (a) accept both everywhere (code only, no data change). (b) data migration to one spelling. Needs the owner to confirm which spelling production stores before any change; excluded.
