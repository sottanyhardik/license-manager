# Management Command Consolidation

## Confirmed Groups

| Group | Commands | Finding | Decision |
|---|---|---|---|
| Commodity item linking | `update_aluminium_foil_items`, `update_sugar_items` | Both already inherit `CommodityItemLinkCommand` from `apps.core.management.commands._item_linking`; only commodity label, HSN marker and item prefix differ. | Keep command names, keep shared base, add regression coverage around the shared base before changing behavior. |
| SION shadow comparison | `compare_sion_planner`, `compare_all_sion_planners` | Both load optional `SionPlanningProfile`, execute `compare_golden_norm`, count differences and report PASS/FAIL independently. | Extract profile lookup and result summarisation into a shared helper while preserving outputs and command names. |
| Planning actual-target backfills | `backfill_planning_actual_targets`, `backfill_parent_actual_targets`, `apply_entitlement_targets` | They touch the same planning-target fields but operate at different levels and use different authority rules. | Do not merge. Shared validation remains in `planning_actual_target_mapping`; keep command purposes separate. |
| Master-data sync | `audit_masters`, `diff_masters`, `reconcile_masters`, `auto_import_masters`, `merge_masters`, `export_masters_mds` | Related operational workflow, but each stage has different inputs and side effects. | Keep separate commands; document scripts that chain them. |
| Licence document/update commands | `sync_licenses`, `update_license_ownership`, `upload_dfia_copies`, `parse_existing_license_copies`, `update_license_expiry` | Same licence domain, distinct external sources and write models. | Keep separate. Prefer service extraction only where repeated parsing/reporting is found in implementation. |

## Current Recommendation

No command should be removed solely based on name overlap. The only immediate low-risk consolidation is shared SION comparison plumbing. Destructive or historical repair commands remain compatibility-preserved unless a reference search and fixture test proves a replacement.
