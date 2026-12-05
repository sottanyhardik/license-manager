# Superpowers agent workflow

License Manager uses the existing `.claude/agents/` roster and `/orchestrate` command as the active orchestration system. Superpowers concepts are mapped onto this system rather than replacing it.

## Standard lifecycle

UNDERSTAND → BRAINSTORM when needed → REQUIREMENTS → DESIGN → OWNER APPROVAL when required → IMPLEMENTATION PLAN → TEST FIRST → IMPLEMENT → VERIFY → INDEPENDENT CODE REVIEW → REGRESSION TESTING → DOCUMENTATION → COMPLETION REPORT.

Small, low-risk tasks use the lightweight version: index-first inspection, minimal change, focused tests, documentation when relevant, and final report.

## Agent responsibilities

| Responsibility | Existing agent(s) |
| --- | --- |
| Architecture and design | `solutions-architect`, `tech-lead`, `django-architect`, `react-architect` |
| Orchestration and file ownership | `engineering-manager` |
| Backend implementation | `backend-engineer`, `api-engineer`, `data-engineer` |
| Frontend implementation | `frontend-engineer`, `product-designer`, `a11y-architect` |
| Domain audit | `cif-balance-auditor`, `boe-reconciliation-auditor`, `dgft-dfia-rules-auditor`, `licence-domain-expert`, `invoice-auditor` |
| QA and regression | `qa-test-engineer`, `test-automation-engineer`, `pr-test-analyzer` |
| Independent review | `code-reviewer`, `django-reviewer`, `python-reviewer`, `typescript-reviewer`, `react-reviewer`, `database-reviewer` |
| Security and performance | `security-auditor`, `performance-engineer` |
| Documentation | `technical-writer`, `architecture-documenter` |

## File ownership rules

One owner per file per parallel round. Packages that share files, migrations, or imported symbols run sequentially or in isolated worktrees. The integrator reviews the complete diff and runs focused tests before combining work.

## Skill selection routing

| Task type | Minimum workflow |
| --- | --- |
| New feature | `repository-impact-analysis` → design/plan → `test-driven-development` → implementation → review |
| Bug fix | `debugging` → regression test → fix → `regression-testing` |
| Financial calculation | `dfia-business-rules` → `cif-balance-auditor` → owner approval if semantics change → TDD → domain review |
| API change | `django-api-contract-review` → API tests → implementation → frontend `api-integration-review` when consumed |
| Query/performance | `django-query-optimization` or `frontend-performance-audit` → before measurement → optimization → after measurement |
| Database change | `django-migration-safety` → migration tests → database review |
| UI change | `react-frontend-engineering` → `frontend-accessibility-review` → frontend regression |
| Release/readiness | `quality-gate-verification` → `/review-diff` → release docs |

## Protected business logic

Any change touching CIF, licence balances, BOE utilisation, invoice attribution, allotments, planned CIF, available quantities, stored balance reconciliation, import-item attribution, transfer status, expiry, SION mapping, or historical transactions requires owner-decision review and domain-auditor approval. Conflicts are recorded in `OWNER_DECISIONS_REQUIRED.md` and are not resolved unilaterally.
