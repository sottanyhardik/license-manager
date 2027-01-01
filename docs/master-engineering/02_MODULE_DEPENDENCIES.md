# 02 Module Dependencies

Snapshot 2027-01-01, `feature/fix-to-production`. Read-only. Edge counts come from grep of `^(from|import) apps.<dst>` over `backend/apps/<src>` (non-test, non-migration, non-management-command, non-`scripts/`), split into **top** (module-level) and **lazy** (indented, inside a function). Counts are import *statements*, not files. Whether any edge forms a real import-time cycle was **not executed** and is marked unverified. Companion: [00_PROJECT_INVENTORY.md](00_PROJECT_INVENTORY.md), [01_ARCHITECTURE_MAP.md](01_ARCHITECTURE_MAP.md), [../architecture/CALCULATION_OWNERSHIP.md](../architecture/CALCULATION_OWNERSHIP.md), [../architecture/BALANCE_CALCULATION_CONSOLIDATION.md](../architecture/BALANCE_CALCULATION_CONSOLIDATION.md), [../master-transformation/MODULE_OWNERSHIP.md](../master-transformation/MODULE_OWNERSHIP.md).

## 1. Import matrix (row imports column; top/lazy)

| src \ dst | accounts | core | license | allotment | bill_of_entry | trade | reconciliation |
|---|---|---|---|---|---|---|---|
| accounts | - | 2/0 | | | | | |
| core | 5/1 | - | 0/5 | 1/2 | 0/1 | 0/1 | |
| license | 23/0 | 106/35 | - | 10/16 | 9/16 | 8/28 | 0/26 |
| allotment | 2/1 | 17/9 | 4/38 | - | 0/1 | | |
| bill_of_entry | 2/0 | 12/1 | 2/5 | 1/2 | - | | 0/4 |
| trade | 2/1 | 2/4 | 2/7 | | 1/2 | - | |
| reconciliation | 1/0 | 7/0 | 1/1 | | 3/1 | 3/0 | - |
| tasks | | 1 stmt (all) | | | | | |

`tasks` row from an all-statements count (1 stmt incl. tests); not split. Index corroboration: `license/models/__init__.py` 323 dependents, `core/models.py` 257, `core/constants.py` 100, `trade/models.py` 85, `allotment/models/__init__.py` 78, `bill_of_entry/models.py` 76.

## 2. Reading the matrix

```mermaid
flowchart LR
  accounts --> core
  core -. lazy .-> license
  core -. lazy .-> allotment
  core -. lazy .-> bill_of_entry
  license ==>|106 top| core
  license --> accounts
  license <--> allotment
  license <--> bill_of_entry
  license <--> trade
  license -. 26 lazy .-> reconciliation
  reconciliation --> license
  reconciliation --> bill_of_entry
  reconciliation --> trade
  allotment --> bill_of_entry
  bill_of_entry --> allotment
  bill_of_entry -. lazy .-> reconciliation
  trade --> license
  trade --> bill_of_entry
```

Findings (all from the matrix; cycle reality unverified):

1. **Intended direction** is accounts -> core -> {license, allotment, bill_of_entry, trade, reconciliation}, with `core` a leaf of masters. That direction holds for models: `core/models.py` imports no domain app (grep of `apps.` imports in `core` models: none), and allotment/bill_of_entry models import only `core`.
2. **Reverse edges exist.** `core` -> `license` (5 lazy: `openapi.py:85`, `filtersets.py:192`, `cache_signals.py:423`, `views/media.py:64,85`), `core` -> `allotment` (`utils/transfer_letter.py:21` is a *top-level* `from apps.allotment.scripts.aro import convert_docx_to_pdf`), plus `core/management/commands` and `core/scripts` (18 lazy + several top-level command imports, e.g. `merge_item_name_duplicates.py`, `_item_linking.py`). Because `core` is imported by everything, the core->allotment top-level edge is the most fragile.
3. **license <-> allotment, license <-> bill_of_entry, license <-> trade** are bidirectional at module or function level. Model level is clean one-way except `license/models/core.py:22-23` importing `apps.allotment.models` and `apps.bill_of_entry.models` at top, while `trade/models.py` imports license (models-level count: license 1+1, trade 2 each to bill_of_entry/license). Order-sensitive import chain **(unverified at runtime)**.
4. **Laziness as cycle-breaker.** `allotment` -> `license` is 38 lazy vs 4 top; `license` -> `reconciliation` is 26 lazy vs 0 top; `license/models/core.py` calls `LicenseBalanceCalculator` via ~10 in-method imports (lines 319-368, 1106-1121). That is a deliberate workaround for the model <-> service cycle, not a boundary.
5. `license` is the hub: imports all 6 other apps (141 non-test statements to `core` alone across 77 files) and is imported by all of them.
6. `accounts/permissions.py` (37 dependents) is imported by `license` from 23 top-level sites; fine as a leaf, but `core` -> `accounts` (5 top) means `core` is not a true leaf.

## 3. Shared core services other apps must not fork

"Fork" = reimplement locally. Each is the registered or de facto owner; verify in code before changing.

| Concern | Owner (path) | Used by / evidence | Fork already seen |
|---|---|---|---|
| Decimal parsing/quantization | `core/utils/decimal_utils.py` (`to_decimal`), 25 dependents | license services (14 files), utils, scripts | **Yes**: `_to_decimal` in `bill_of_entry/models.py:31` and `allotment/models/core.py:28`; `_d`/`_q` in `license/services/{item_pivot_item_summary,scoped_sion_planning,e126_plan,e132_plan}.py`. Same rule, 7 copies; rounding divergence risk (decimal rules: [../architecture/GATE3_FINANCIAL_NUMBER_CONTRACT.md](../architecture/GATE3_FINANCIAL_NUMBER_CONTRACT.md)) |
| Licence balance (CIF, qty) | `license/services/balance_calculator.py` (`LicenseBalanceCalculator`, `ItemBalanceCalculator`), 69 dependents | allotment (`allocation_service.py`, `views_actions.py`), bill_of_entry `serializers.py`, core `filtersets.py`, `scripts/calculate_balance.py`, reconciliation tests; CALCULATION_OWNERSHIP | Consolidation doc exists; compliance of every consumer is unverified |
| Ledger running balance | `license/services/license_balance_ledger_builder.py`; canonical rule in `canonical_ledger_service.py` (34 dependents) | exporters, PDF/Excel | Parity harness in docs/architecture GATE3_*; root-level `parity_*.py` scripts compare by hand |
| Condition/restriction pools | `license/services/condition_pool.py` | item pivot, models | Registered owner |
| Planning engines (E1/E5/E126/E132, percentage, SION) | `license/services/{e5_plan,e126_plan,e132_plan,sion_planning_execution,percentage_group_solver,...}.py`; Item Pivot = canonical engine (owner decision) | views, tasks | Parallel planners (`norm_plan`, `milk_planner`, `database_driven_sion_planner`, `scoped_sion_planning`) - overlap unverified |
| Cache invalidation | `core/cache_signals.py` + `core/cache_utils.py` + `cached_views.py` | wired in `core/apps.py ready()` | New models need an entry; patterns map at `get_invalidation_patterns_for_model` (cache_signals.py:327). Any app adding its own `cache.delete` bypasses it (not searched) |
| Masters / MDS / peer sync | `core/models.py` (34 models), `core/sync/*`, `mds_payload.py`, `mds_write.py`; ADR-001 | outbox signals in `core/apps.py` | Domain apps must write masters through these, not direct mirror writes **(unverified enforcement)** |
| Auth, RBAC | `accounts/permissions.py`, `core/authentication.py`, `core/throttling.py`, `core/business_rules/policy.py` | views across apps | Role lists duplicated in `frontend/src/routes/authorizationRoles.ts`, `masterRoles.ts` |
| Protected media | `core/views/media.py` (`ProtectedMediaView`) | all uploaded documents, imports license/BOE/trade models lazily | Media gating decision; see [../media-security-cutover.md](../media-security-cutover.md) |
| Constants/choices | `core/constants.py`, 100 dependents | everywhere | Hardcoded literals elsewhere not searched |
| PDF/transfer letters | `core/utils/{pdf_helpers,pdf_utils,transfer_letter}.py`, `allotment/scripts/aro.py` | allotment, trade, license exporters | `transfer_letter.py` depends on allotment scripts (reverse edge, see 2.2) |
| Materialized views | `core/materialized_views.py`, `tasks_materialized_views.py`, `signals_materialized_views.py` | dashboard/balance views | Refresh-health task exists; scheduling not in beat (not found) |
| Activity/audit log | `core/middleware.py::ActivityLogMiddleware` | all requests | Single owner |
| Frontend HTTP + auth | `frontend/src/api/axios.js` (124), `context/AuthContext.tsx` (61), `api/queryClient.ts`, `lib/utils.ts` (71), `ui/*` primitives | all pages | Second client layer in `services/*.ts` may bypass interceptors; unverified |

## 4. Tight coupling hotspots (ranked by blast radius)

1. `license/models/__init__.py` (323) and `license/models/core.py` (2655 lines; the license app has 35 models in total; signals share the file per its docstring). Any change hits most of the repo.
2. `core/models.py` (257): masters shared by all apps; MDS mirror adds a second writer.
3. `license/services/balance_calculator.py` (2201 lines, 69 dependents) reached from models via in-method imports (model <-> service cycle).
4. `license/views/item_pivot_report.py` (2453 lines): view containing authoritative calculations.
5. `trade/models.py` (85) and `bill_of_entry/models.py` (76): both import license, license imports them: two-way cluster.
6. `allotment/views_actions.py` (1851 lines) calling license services (38 lazy imports from allotment).

## 5. Suggested guardrails (advice only; nothing implemented)

- Add an import-linter or a small pytest walking `ast` over `apps/*` to encode the allowed matrix above. `backend/tests/architecture/` exists but has no sources - natural home. Start in report-only mode listing current violations, then fail on *new* ones.
- Make `core` a true leaf: move `transfer_letter.py` (and its allotment import) into `allotment`, and turn core->license lazy imports into signal/registry hooks. Each step is reversible.
- Collapse the 7 decimal helpers onto `decimal_utils` after a characterization test per call site (CI currently does not run allotment/BOE tests, so add those apps to CI first).
- Pull view-embedded math out of `item_pivot_report.py` into `license/services/item_pivot_*` (services already exist: `item_pivot_service.py`, `item_pivot_aggregation.py`, `item_pivot_item_summary.py`); update CALCULATION_OWNERSHIP rows in the same change.
- Resolve the dangling beat entries first (cheap, high certainty).

## 6. Not verified

Runtime import order/cycle failures; which lazy imports are redundant; whether `mds_client` is installed; whether `lmanagement/tasks.py` tasks are registered by autodiscover; frontend `services/*` vs `api/*` convention; backend/frontend role drift; stray `cache.delete` calls outside `core`.
