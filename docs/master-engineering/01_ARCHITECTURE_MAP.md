# 01 Architecture Map

Snapshot 2027-01-01, `feature/fix-to-production`. Static reading only (index + grep + selected source); nothing executed. **(unverified)** marks anything not confirmed in code. Companion docs: [00_PROJECT_INVENTORY.md](00_PROJECT_INVENTORY.md), [02_MODULE_DEPENDENCIES.md](02_MODULE_DEPENDENCIES.md), [../02-architecture.md](../02-architecture.md), [../architecture/CALCULATION_OWNERSHIP.md](../architecture/CALCULATION_OWNERSHIP.md), [../architecture/ADR-001-master-data-service.md](../architecture/ADR-001-master-data-service.md), [../master-transformation/workspace-architecture.md](../master-transformation/workspace-architecture.md).

## 1. System context

```mermaid
flowchart LR
  U[Browser user] --> SPA[React 19 SPA<br/>Vite, TanStack Query, axios]
  SPA -->|JWT, /api/*| DJ[Django 6 + DRF<br/>lmanagement]
  DJ --> PG[(Postgres)]
  DJ --> RC[(Redis db1 cache)]
  DJ -->|enqueue| RB[(Redis db0 broker)]
  RB --> CW[Celery worker]
  CB[Celery beat] --> RB
  CW --> PG
  DJ -. optional .-> MDS[Master-Data Service<br/>mds_client, MDS_ENABLED]
  DJ -. optional .-> PEER[Peer servers<br/>core.sync, SYNC_ENABLED]
  CW -. gated .-> DGFT[DGFT portal<br/>DGFT_LIVE_DISPATCH_ENABLED]
  DJ --> MEDIA[/api/media ProtectedMediaView/]
```

Single deployable Django project serves the API and, via a catch-all `TemplateView` (urls.py:79), the built SPA; static via whitenoise. Single-org tenancy (owner decision, memory note) - no tenant column layer was looked for **(unverified absence)**.

## 2. Backend layers (as found)

```mermaid
flowchart TB
  subgraph HTTP[HTTP layer]
    URL[lmanagement/urls.py] --> V[views / viewsets / api/views]
    MW[middleware: DisableCSRFForAPI, ActivityLog] --> V
    AUTH[accounts: JWT + permissions.py] --> V
  end
  subgraph SVC[Service layer]
    LS[license/services ~80 modules<br/>ledger, balance, planning, pivot, exporters]
    OS[allotment/services, bill_of_entry/services,<br/>trade, reconciliation]
  end
  subgraph DOM[Domain / models]
    LM[license/models] 
    CM[core/models masters]
    OM[allotment, boe, trade, reconciliation models]
  end
  subgraph XC[Cross-cutting in core]
    CU[cache_utils, cache_signals, cached_views]
    UT[utils: decimal_utils, date_utils, validation, transfer_letter]
    BR[business_rules/policy.py, constants.py]
    SY[sync/* + mds_*]
    MV[materialized_views + tasks]
  end
  V --> LS & OS
  LS --> LM & CM & OM
  OS --> LM & CM
  LM --> CM
  LS --> XC
  SIG[signals.py per app] --> CU
  CEL[Celery tasks] --> LS
```

Layer evidence:
- **Views**: `license/views/` has 26 modules plus `license/api/views`, `views_actions.py`, `views_incentive.py`. Large view files exist: `license/views/item_pivot_report.py` 2453 lines, `allotment/views_actions.py` 1851 lines (wc -l). Per CALCULATION_OWNERSHIP, business calculations live **inside** `item_pivot_report.py` (e.g. `_build_notification_summary`, `generate_report`), so the "thin views" rule is not met for the pivot report.
- **Services**: concentrated in `license/services/` (~80 top-level modules). Largest: `balance_calculator.py` 2201, `license_balance_excel.py` 2006, `sion_planning_execution.py` 1741, `license_balance_ledger_builder.py` 1680, `canonical_ledger_service.py` 1367 lines. `core/services/` has no source files (only `__pycache__`), so "core services" means `core/utils`, `core/business_rules`, `core/*cache*`, `core/sync`.
- **Models**: `license/models/{core,invoice,pivot_rules}.py` (`core.py` 2655 lines, the largest file in the backend). Model-level imports are one-directional: license->core, license->allotment/bill_of_entry (1 each), trade->license/bill_of_entry/core; core models import no domain app.
- **Domain package**: `license/domain/transaction_semantics.py` is the only `domain/` module found.
- **Signals/cache**: `core/apps.py ready()` loads `openapi`, `cache_signals`, `sync.signals`; `allotment`, `license` (guarded by try/except, apps.py:11), `bill_of_entry` load their own signals. `cache_signals.py` registers post_save/post_delete receivers per model (`dispatch_uid` used) and an M2M hook connected lazily (`connect_m2m_signals`, cache_signals.py:417).
- **Auth/RBAC**: `accounts/permissions.py` (16 classes, 37 dependents); JWT with blacklist app. Frontend mirror in `routes/authorizationRoles.ts` and `ProtectedRoute.tsx`. Backend/frontend role-table drift **(unverified)**.
- **Middleware**: `ActivityLogMiddleware` after auth (settings.py:169-172) writes an audit log per request.
- **Background**: Celery, JSON only; replan and ledger-package jobs use recovery tasks every 5 min (self-healing polling) and `acks_late` for replans (settings.py:367).

## 3. Key request and data flows

```mermaid
sequenceDiagram
  participant UI as React page
  participant AX as api/axios.js
  participant V as DRF view
  participant S as license/services
  participant DB as Postgres
  participant C as Redis cache
  UI->>AX: useQuery(...)
  AX->>V: GET /api/... (JWT, refresh on 401)
  V->>C: cached_views / cache_utils lookup
  alt miss
    V->>S: LicenseBalanceCalculator / ledger builder
    S->>DB: ORM reads
  end
  V-->>UI: JSON (decimal strings)
  Note over DB,C: post_save -> cache_signals invalidates
```

Async flow for Auto Plan / replan (verified names): mapping change or user action -> `planning.dispatch_replan_requests` -> `planning.replan_license` (per request, queue `celery`) -> `planning.recover_pending_replan_requests` every 5 min. Ledger download: `license.enqueue_license_ledger_package` -> `build_..._item` -> `finalize_...`, recovered by `recover_license_ledger_package_jobs`.

## 4. Frontend layers

```mermaid
flowchart TB
  M[main.tsx / App.tsx] --> R[routes/AppRoutes.tsx<br/>35 routes, lazy pages]
  R --> PR[ProtectedRoute + authorizationRoles]
  R --> P[pages/* 132 tsx]
  P --> H[hooks/*] --> Q[TanStack Query<br/>api/queryClient.ts]
  P --> SV[services/*, api/*.js]
  Q --> AX[api/axios.js 124 dependents]
  SV --> AX
  P --> UI[components/ui shadcn primitives<br/>button 64, table 42, card 33 deps]
  P --> CTX[context/AuthContext 61 deps]
```

Dirs under `frontend/src`: `api, assets, components, context, hooks, layout, lib, pages, routes, services, styles, test, tests, theme, types, utils`. Two parallel client layers exist: `api/*.js` (+`tasks.js`, `users.js`) and `services/*.ts` (+`services/api/`). Convention for which to use is **unverified**.

## 5. Where the design is strong

1. Clear explicit ownership registry ([CALCULATION_OWNERSHIP.md](../architecture/CALCULATION_OWNERSHIP.md)) and ADR for masters.
2. Optional integrations are gated off by default and degrade safely (MDS self-disables, DGFT live dispatch closed by default, sync off).
3. Recovery-by-polling beat tasks make async jobs self-healing.
4. Migrations check and a canonical pytest suite are CI gates.

## 6. Architecture risks (details in 02)

- `license` is a hub: imports all five other domain apps and `core`; `core` imports back into `license`/`allotment`/`bill_of_entry` (mostly lazily or in commands) - a circular edge.
- Load-bearing god modules: `license/models/core.py` (2655 lines), `balance_calculator.py`, `item_pivot_report.py` (view holding business math).
- Dangling Celery beat entries (`license.tasks.sync_all_licenses`, `cleanup_old_task_records`) with no definition found.
- Four empty app directories and an empty `tests/architecture/` suggest intended guardrails that do not exist.
- CI runs only `tests/`, `apps/license/tests`, `apps/core/tests`; other apps' tests and e2e are ungated.
- DGFT tasks live in `lmanagement/tasks.py`, outside an installed app, and depend on module-level `lmanagement` imports **(whether autodiscover finds them is unverified; autodiscover is driven by INSTALLED_APPS)**.
