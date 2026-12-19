# Architecture map
Authoritative: `docs/02-architecture.md`, `docs/architecture/CALCULATION_OWNERSHIP.md`, `.claude/index/CODE_MAP.md` (auto-built; grep it).
Backend apps: accounting, accounts, allotment, bill_of_entry, core, license, reconciliation, tasks, trade. Plus `master-data-service/`, `mds-client/`, React SPA in `frontend/`.
Coupling: license models 362 dependents, core models 316, balance calculator 96 (PHASE_0_BASELINE.md).
