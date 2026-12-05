# Management Command Removal Register

| File / command | Classification | Evidence | Decision |
|---|---|---|---|
| `backend/apps/core/management/commands/_item_linking.py` | Shared helper, not a Django command | Filename begins with `_`; provides `CommodityItemLinkCommand` used by `update_aluminium_foil_items` and `update_sugar_items`. | Keep. |
| `rqworker` | Uncertain removal candidate | Prior docs mention Celery is the queue and say to verify RQ usage first; command still exists and may be manually operated. | Do not delete without a dedicated dependency/reference audit. |
| `rebuild_migrations`, `reset_migration_history` | Business-risk/historical tooling | Migration history tooling is high risk; can alter migration files/history when flags are used. | Keep, fixture/source-test only, no live execution. |
| Duplicate-looking licence/planning commands | Uncertain removal | Source inspection shows distinct target models, authority rules or entry-point compatibility. | Keep or consolidate internals only. |

No files were removed in this pass.
