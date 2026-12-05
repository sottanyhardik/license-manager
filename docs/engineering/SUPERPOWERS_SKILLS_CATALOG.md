# Superpowers skills catalog

## Official upstream core skills

Pinned reference location: `.claude/reference/superpowers/skills/`. These are not active duplicates in `.claude/skills/`.

| Skill | License Manager decision |
| --- | --- |
| `brainstorming` | Reference upstream skill. Use official plugin for active harness invocation; project equivalents remain active where already present. |
| `diagnosing-superpowers` | Reference upstream skill. Use official plugin for active harness invocation; project equivalents remain active where already present. |
| `dispatching-parallel-agents` | Reference upstream skill. Use official plugin for active harness invocation; project equivalents remain active where already present. |
| `executing-plans` | Reference upstream skill. Use official plugin for active harness invocation; project equivalents remain active where already present. |
| `finishing-a-development-branch` | Reference upstream skill. Use official plugin for active harness invocation; project equivalents remain active where already present. |
| `receiving-code-review` | Reference upstream skill. Use official plugin for active harness invocation; project equivalents remain active where already present. |
| `requesting-code-review` | Reference upstream skill. Use official plugin for active harness invocation; project equivalents remain active where already present. |
| `subagent-driven-development` | Reference upstream skill. Use official plugin for active harness invocation; project equivalents remain active where already present. |
| `systematic-debugging` | Reference upstream skill. Use official plugin for active harness invocation; project equivalents remain active where already present. |
| `test-driven-development` | Reference upstream skill. Use official plugin for active harness invocation; project equivalents remain active where already present. |
| `using-git-worktrees` | Reference upstream skill. Use official plugin for active harness invocation; project equivalents remain active where already present. |
| `using-superpowers` | Reference upstream skill. Use official plugin for active harness invocation; project equivalents remain active where already present. |
| `verification-before-completion` | Reference upstream skill. Use official plugin for active harness invocation; project equivalents remain active where already present. |
| `writing-plans` | Reference upstream skill. Use official plugin for active harness invocation; project equivalents remain active where already present. |
| `writing-skills` | Reference upstream skill. Use official plugin for active harness invocation; project equivalents remain active where already present. |

## License Manager project skills added or extended

| Skill | Purpose |
| --- | --- |
| `allotment-planning` | Review allotment reservations, planned quantities/CIF, remaining plan balances, BOE utilisation updates, and SAT decision conflicts. |
| `api-integration-review` | Review frontend/backend API integration, request shapes, error handling, auth, cache invalidation, and contract parity. |
| `backend-security-audit` | Audit backend authentication, authorization, object-level permissions, IDOR, uploads, secrets, CORS, logs, and multi-entity exposure. |
| `boe-reconciliation` | Audit Bill of Entry records, quantities, invoice attribution, hidden BOE effects, allotment conversion, duplicate utilisation, and reconciliation consistency. |
| `canonical-item-mapping` | Review canonical item-name mapping, import-item relationships, BOE/allotment propagation, HSN+description matching, and Item Pivot aggregation. |
| `celery-task-review` | Review Celery/Redis background jobs, retries, idempotency, imports, exports, and failure handling. |
| `cif-balance-auditor` | Audit CIF, licence balance, purchase credit, sale debit, import-item attribution, over-utilisation, and stored/calculated reconciliation. |
| `dfia-business-rules` | Audit DFIA licence, SION, import/export, BOE, allotment, transfer, expiry, and utilisation rules without changing formulas. |
| `django-api-contract-review` | Review DRF endpoint contracts, serializers, pagination, filtering, permissions, error shapes, and frontend compatibility. |
| `django-backend-engineering` | Implement or review Django backend changes using License Manager service-layer, DRF, Decimal, permission, and test conventions. |
| `django-migration-safety` | Review Django schema/data migrations for historical License Manager data safety. |
| `django-query-optimization` | Optimize Django query counts and SQL behavior with measured before/after evidence. |
| `frontend-accessibility-review` | Review frontend accessibility, keyboard navigation, focus, labels, dialogs, tables, errors, and responsive behavior. |
| `frontend-performance-audit` | Measure and improve frontend performance, bundle size, renders, route loading, and large data-table behavior. |
| `frontend-regression-testing` | Select and run frontend regression tests for changed routes, components, hooks, and API flows. |
| `integration-testing` | Plan and run cross-layer tests for workflows spanning frontend, API, services, database, tasks, and exports. |
| `license-manager-architecture` | Analyze License Manager Django/React architecture, service boundaries, API contracts, model dependencies, cross-app imports, and schema relationships before structural work. |
| `license-reporting-auditor` | Audit License Manager reports and exports, including Item Report, Item Pivot, Inventory Balance, License Overview, Excel parity, formatting, and response contracts. |
| `postgres-performance-review` | Review PostgreSQL schema, indexes, query plans, constraints, and large-table performance. |
| `quality-gate-verification` | Run and report License Manager quality gates with exact commands, counts, exit status, and pre-existing failure separation. |
| `react-frontend-engineering` | Implement or review React frontend changes using License Manager routing, API, shadcn/Radix, Tailwind, state, and test conventions. |
| `regression-testing` | Choose and run the right regression tests after a change (targeted → area → full), separating pre-existing failures. Use before reporting a change as done. |
| `repository-impact-analysis` | Trace blast radius for a proposed change using the project index before implementation or review. |
| `test-coverage-analysis` | Assess test coverage and risk for changed backend/frontend/domain areas without chasing arbitrary coverage percentages. |
| `test-fixture-analysis` | Analyze test fixtures, factories, seed data, and historical assumptions before changing tests or domain behavior. |

## Existing project skills retained

Existing non-duplicated skills such as `architecture-review`, `debugging`, `django-development`, `react-development`, `test-driven-development`, `migration-safety`, `performance-review`, and `verification-loop` remain active and are preferred for generic project work.


## Audit hardening changes

The independent audit added explicit CIF safeguards to these domain skills where the original integration wording was too narrow:

- `boe-reconciliation` now calls out BOE CIF debit while checking invoice attribution, hidden BOE consumption, and allotment conversion.
- `canonical-item-mapping` now calls out CIF-related totals that depend on item mapping and Item Pivot aggregation.
- `dfia-business-rules` now calls out CIF entitlement, utilisation, and balance impacts while tracing data flow.
- `license-reporting-auditor` now calls out CIF totals and balance totals in report and export review.

These changes affect skill instructions only. They do not change application code or financial formulas.
