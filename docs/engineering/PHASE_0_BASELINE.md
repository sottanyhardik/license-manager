# Phase 0 repository baseline

Initial branch `feature/v5`, HEAD `c13ca3c0634ad6206f7b8b899fcc36d0970bca87`.
Origin points to `sottanyhardik/license-manager`. Initial status contained 155 modified,
3 deleted and 100 untracked paths, with an empty index. The existing changes included
licence mapping, allocation, planning, reporting, migrations and deployment work. HEAD
advanced concurrently to `fa883c987e075b7f81bdb1ee3851ddc9c82c47d9` through the existing
mapping work. Baseline tests used the working tree during that transition.

## Architecture inventory

- React 19.2, TypeScript 5.9.3, Tailwind 4.3.1 and Rolldown-Vite 7.2.2. Routes in
  `frontend/src/routes/AppRoutes.tsx` call Django through `frontend/src/api/axios.js`.
  TanStack Query and Table support client fetching and table state.
- Django 6.0.4, DRF 3.17.1, SimpleJWT 5.5.1, psycopg 3.3.3, Celery 5.6.3 and Redis client
  7.4.0. The backend CI uses Python 3.14, PostgreSQL 16 and Redis 7.
- `backend/lmanagement/urls.py` wires accounts, core, licence, BOE, allotment, trade,
  reconciliation, tasks and accounting. Licence URLs fan out to plan, balance, ledger,
  import and report views. Accounting URLs cover entity books, posting, invoicing,
  payments, banking, reconciliation and accounting reports.
- `master-data-service/` is a separate Django service. `mds-client/` holds its Python
  client. CI covers both in separate jobs.
- The code index records 362 dependents of the licence models package, 316 of core
  models, and 96 of the licence balance calculator. These counts describe coupling.
  See the [existing architecture](../02-architecture.md) and
  [calculation ownership](../architecture/CALCULATION_OWNERSHIP.md) for service boundaries.
- Existing specialist roles, TDD and debugging skills, review commands, orchestration,
  database safeguards and checkpoints are catalogued under `.claude/` and `docs/claude/`.

## Baseline and confirmed defects

| Check | Observed result |
| --- | --- |
| Frontend lint | Exit 0, zero errors and 20 warnings. The historical ad-hoc browser helper is outside the frontend lint directory. |
| Frontend typecheck and build | Both passed. Vite reported 539 ms in this local build. The ExcelJS chunk was 942.99 kB raw and 272.75 kB gzip. These are build results, with page-load performance still unmeasured. |
| Backend system check and migration check | Both passed. |
| Backend canonical pytest | Exit 1, 246 total, 245 passed, one failed. All three historical ICEGATE CSV cases passed. The architecture ratchet rejected a private cross-app import of `condition_pool._parse_pct` by allotment. |
| Backend flake8 | Passed. |
| Backend Ruff | Exit 1, four F401 findings. Scoped unused import removals brought the full backend Ruff check to exit 0. |
| POSIX gate | `dash -n scripts/dev/quality-gate.sh` reproduced a syntax error, exit 2. Replacing Bash arrays with direct Ruff invocations brought Dash and ShellCheck to exit 0. |
| Clean CI SPA template | A Django filesystem loader probe masking the generated Vite entry reproduced `TemplateDoesNotExist`, exit 1. Existing local builds can hide this CI failure. The workflow now passes the real frontend build to the backend job. Hosted transfer remains unverified. |

CI currently covers frontend lint, typecheck, unit tests and build, backend migration state,
two pytest suites, flake8 and Ruff, MDS migrations/tests, and MDS client tests. Formatting,
dependency security checks and critical Playwright workflows are absent from this workflow.
The backend also exports `SECRET_KEY` while backend settings read `DJANGO_SECRET_KEY`;
MDS uses `SECRET_KEY`. Record the test configuration discrepancy for the CI follow-up.

The hosted backend job now waits for the frontend job to produce the SPA artifact.
A frontend failure therefore prevents hosted backend results from being generated in that
run. The local gate continues independent checks where the required tools are available.

## Additional local verification

- `cd frontend && npm test -- --reporter=dot` exited 0. It passed all 1,128 tests in
  159 files, with zero failures and zero skips. Output included React act, JSDOM CORS
  and Radix dialog accessibility warnings. Warning occurrences were not tallied.
- In the backend virtual environment with an isolated local test database,
  `python -m pytest -o addopts='' --import-mode=importlib -p no:cacheprovider -q tests/test_url_routing.py apps/license/tests/test_cross_surface_surfaces_de.py apps/license/tests/test_item_cap_characterisation_ws0.py`
  exited 0. All 31 tests passed in 21.60 seconds, with no reported warnings.
- `ruff check backend` exited 0 after commit `39c11229c2ea395bd82e7313ff9722adab48595c`.
- Commit `cfa6447ea780fbf03a6bf3f0e055ef6060e7584b` covers the portable gate and CI
  artifact handoff. `dash -n scripts/dev/quality-gate.sh`, ShellCheck, and scoped
  `git diff --check` exited 0. An independent reviewer also matched the workflow
  artifact names and paths and checked Django template lookup at that destination.
