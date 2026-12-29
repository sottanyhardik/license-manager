# AGENT TASKS — ownership map (one owner per file; disjoint paths or worktree)

Model routing (repo rule): haiku = lookups/docs, sonnet = implementation/reviews, opus = architecture and financial/CIF/migration review. Max 3 concurrent agents.

| Agent | Phase(s) | Owns (create/modify) | Must not touch | Deliverable + evidence |
|---|---|---|---|---|
| Architect (opus) | P0, P4 design | `docs/master-loop/*`, `docs/decisions/*` | application code | updated plan, ADRs for D1-D6 |
| Backend/DB (sonnet) | P1a, P1b, P1c | new `backend/apps/automation/**`, `SourceDocument` model + migration, vault service | `apps/license/services/**` mapping/planning | migrations, tests, query counts |
| Browser automation (sonnet) | P1d | `backend/apps/automation/browser/**`, worker queue config | credentials code owned by Backend/DB | RAM/CPU measurements, session/hand-off tests |
| Extraction (sonnet) | P2 | `apps/license/parsers/**`, `apps/bill_of_entry/parsers/**`, classifier module | mapping engine | fixture tests, UNKNOWN preserved |
| Mapping (sonnet) | P3a, P3b | `product_intelligence/product_matching*.py`, alias reuse guard | planning services, stores' schemas | mapping tests green, guard tests |
| Planning/SION (opus review) | P4 | `canonical_planning_service.py` provenance addition only | rule tables, E132 rates | E132 + CIF auditor sign-off |
| Frontend (sonnet) | P5 | `frontend/src/pages/mapping/**`, new `pages/automation/**` | backend contracts (additive fields only) | vitest + Playwright |
| QA/Security (sonnet) | all | `backend/**/tests/**` new files, `frontend/**/*.test.*` new files | production code | gate counts, security report |
| Performance (haiku/sonnet) | P8 | measurement scripts under `scripts/dev/perf/**` | production code | numbers in tracker |

Hand-back must list: files inspected, files modified, decisions, tests added/run with results, limitations, blockers. The orchestrator verifies by reading the diff; a completion claim is not evidence.
