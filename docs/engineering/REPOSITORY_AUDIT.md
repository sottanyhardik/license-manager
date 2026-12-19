# License Manager Repository Audit

**Audit date:** 2026-12-19  
**Repository:** `sottanyhardik/license-manager`  
**Branch reviewed:** `develop`  
**Status:** Initial remote-repository baseline; not a full source-code or runtime audit.

## Scope and evidence

This baseline was prepared from the connected GitHub repository and the following files on `develop`:

- `frontend/package.json`
- `frontend/package-lock.json`
- `frontend/tsconfig.json`
- `frontend/eslint.config.js`
- `.github/workflows/ci.yml`

The expected root `README.md`, `docs/superpowers/specs/2026-12-12-licence-intelligence-design.md`, and `docs/engineering/REPOSITORY_AUDIT.md` did not resolve at those paths on the reviewed branch. This is a path-level observation, not a claim that equivalent documentation does not exist elsewhere.

No application files, database, production environment, secrets, or local runtime were accessed. No migrations, data processing, or application-code changes were performed. Findings below distinguish confirmed configuration facts from items requiring source/runtime verification.

## Confirmed repository structure

The CI workflow defines four separately tested areas:

1. **Frontend** — React/Vite application under `frontend/`.
2. **Backend** — Django application under `backend/`, tested with PostgreSQL and Redis services.
3. **Master Data Service** — separate Django service under `master-data-service/`, with its own PostgreSQL service.
4. **MDS client** — Django test client under `mds-client/`.

The workflow is configured for pushes and pull requests and uses concurrency cancellation per ref.

## Frontend baseline

- React 19 and TypeScript 5.9.
- Vite (the `rolldown-vite` package alias).
- React Router 7 and TanStack Query 5.
- Tailwind CSS 4 and Radix UI primitives.
- Vitest, Testing Library, Playwright and axe-core dependencies.
- ESLint flat configuration.
- npm lockfile v3.

The TypeScript configuration currently has `strict: false`, `checkJs: false`, and `noUnusedLocals: false` / `noUnusedParameters: false`. These are confirmed configuration choices and should be treated as type-safety improvement opportunities, not proven application defects.

The CI frontend job runs, in order: `npm ci`, `npm run lint`, `npm run typecheck`, `npm test`, and `npm run build`, using Node 24. The package also exposes `format:check` (ESLint with zero warnings) and `test:e2e` (Playwright), but these are not currently invoked by the inspected CI workflow.

## Backend and service baseline

The inspected CI workflow uses Python 3.14. The backend job provisions PostgreSQL 16 and Redis 7, checks for missing Django migrations, runs the canonical `pytest tests/` suite, and runs additional app-level license/core tests.

The Master Data Service job provisions PostgreSQL 16, checks migrations, and runs pytest. The MDS client job installs Django and requests, then runs `python runtests.py`.

The CI file establishes these test boundaries; source-level ownership, API contracts, task queues, data flows, and deployment topology still need to be traced through the application code.

## Initial risk and verification notes

1. TypeScript strictness is disabled; measure current error volume before tightening it incrementally.
2. CI lint does not fail on warnings because it invokes `npm run lint`; the stricter `format:check` script is not part of the current frontend CI job.
3. Playwright is installed and a script exists, but the inspected CI workflow does not execute E2E tests.
4. No runtime test results are available from this remote-only baseline. A GitHub Actions run must be inspected after this documentation commit.
5. AI mapping, OCR, document extraction, licence calculations, reconciliation, multi-user isolation, and background task behavior require targeted source inspection and executable tests before any correctness claim.

## Next audit actions

- Trace frontend routes, API clients, state management, auth boundaries and feature modules.
- Trace Django apps, models, serializers, services, permissions, audit events and transaction boundaries.
- Trace PDF/UDIN processing and Celery task idempotency/retry behavior.
- Trace HSN/SION/item mapping sources, approval workflow and versioning.
- Trace licence debit/balance calculations and BOE/invoice reconciliation.
- Inventory existing tests and compare coverage with critical business invariants.
- Verify tenant/entity isolation at queryset, service and API layers.
- Inspect migrations and database constraints before proposing schema changes.

## Safety boundary

Do not run destructive migrations, bulk reprocessing, production fetches, or automated changes to approved financial/customs records as part of an audit. AI output must remain a suggestion until evidence and deterministic business rules validate it and the required user approves it.
