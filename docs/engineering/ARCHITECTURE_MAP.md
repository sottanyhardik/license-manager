# License Manager Architecture Map

**Last updated:** 2026-12-19  
**Map type:** CI- and configuration-derived baseline; source-level call graph pending.

## System boundary

```text
Browser
  |
  v
frontend/  (React 19, TypeScript, Vite)
  |
  | HTTP/API contracts — endpoints and auth flow to be traced
  v
backend/  (Django; PostgreSQL + Redis in CI)
  |
  +----> PostgreSQL
  |
  +----> Redis
  |
  +----> background processing / external integrations
          (implementation and task topology to be verified)

master-data-service/  (separate Django service; PostgreSQL in CI)
  ^
  |
mds-client/  (Django client/test package; integration path to be traced)
```

This is a boundary map, not a claim that every arrow or integration has been verified in source code.

## Frontend

**Location:** `frontend/`

- React 19, TypeScript 5.9, Vite.
- React Router 7.
- TanStack Query 5.
- Tailwind CSS 4 and Radix UI primitives.
- Vitest and Testing Library for unit/component tests.
- Playwright and axe-core dependencies for browser/accessibility testing.
- ESLint flat config.

**Current quality commands:**

| Purpose | Command |
|---|---|
| Install reproducibly | `npm ci` |
| Lint | `npm run lint` |
| Typecheck | `npm run typecheck` |
| Unit tests | `npm test` |
| Production build | `npm run build` |
| Strict lint (zero warnings) | `npm run format:check` |
| Browser tests | `npm run test:e2e` |

## Backend and supporting services

| Area | Location | CI evidence |
|---|---|---|
| Main API/application | `backend/` | Django tests; PostgreSQL 16 and Redis 7 |
| Master-data service | `master-data-service/` | Separate Django tests and PostgreSQL 16 |
| MDS client | `mds-client/` | Django runner with in-memory SQLite |

The backend CI checks migration drift with `makemigrations --check --dry-run`, runs `pytest tests/`, then runs app-level license/core tests. MDS runs its own migration check and pytest suite.

## Domain modules to trace next

The following are required domain areas for the target platform. Their exact current file/module ownership must be established by source inspection before implementation:

- Identity, organizations, business entities and role/permission boundaries.
- Licence registry and scheme classification (DFIA, MEIS, SEIS, OTHER, UNKNOWN).
- UDIN registry, PDF acquisition, validation, storage and parsing.
- Document extraction, OCR and source-page evidence.
- Product normalization, HSN classification and SION/norm relationships.
- Licence debit, CIF/FOB values, quantity and available-balance calculations.
- BOE, invoice and shipping-bill reconciliation.
- Audit events, mapping approval and historical versioning.
- Background jobs, retries, idempotency and operational monitoring.

## Target intelligence flow

```text
Source document
  -> file validation and immutable source retention
  -> text extraction / OCR
  -> document and scheme classification
  -> structured field extraction with page-level evidence
  -> product-description normalization
  -> deterministic mapping rules and master-data lookup
  -> AI semantic suggestions with calibrated confidence
  -> deterministic domain validation
  -> human approval for uncertain or consequential mappings
  -> versioned approved mapping knowledge
  -> reconciliation and exception reporting
```

AI suggestions must preserve the raw source description, normalized value, candidate mapping, evidence, confidence, model/rule version and approval history. A model must not silently post a financial debit, alter an approved licence, or override a human-approved mapping.

## Operational invariants

- Organization/entity authorization must be enforced server-side in every request and background task.
- Source PDFs and original extracted values must remain traceable.
- Reprocessing must be idempotent and versioned.
- Financial and customs calculations must be deterministic and regression-tested.
- Mapping corrections must create history, not erase prior decisions.
- Failed fetch/parse/reconciliation jobs must remain visible with actionable reasons.
- Existing sequential PDF-fetch constraints and authorization safeguards must be preserved.
