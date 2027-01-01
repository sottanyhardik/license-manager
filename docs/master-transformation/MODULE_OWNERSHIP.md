# MODULE OWNERSHIP
Shared files (routing, `components/ui`, design tokens, migrations, `core` services) are controlled by `solutions-architect`/`tech-lead`; module agents must not edit them without a request.

| Module | Backend dir | Frontend area | Owner agent | QA |
|---|---|---|---|---|
| Auth/Admin | apps/accounts | pages/admin, Login | backend-engineer + security-auditor | qa-test-engineer |
| Dashboard | apps/core | pages/Dashboard | frontend-engineer | qa |
| License | apps/license | pages/license* | backend-engineer | qa |
| BOE | apps/bill_of_entry | pages/boe* | backend-engineer | qa |
| Allotment | apps/allotment | pages/allotment* | backend-engineer | qa |
| Trade | apps/trade | pages/Trade* | backend-engineer | qa |
| Mapping/Planning/E132 | license planning services | pages/planning | solutions-architect (single engine) | data-scientist |
| Item Pivot/Report | apps/license (pivot, item_report) | pages/reports | data-scientist + backend-engineer | qa |
| UDIN/DGFT | fetcher scripts, data pipelines | UDIN pages | data-engineer | qa |
| DFIA/incentives | license incentive views | incentive pages | data-scientist | qa |
| Reconciliation | reconciliation | pages/reconciliation | backend-engineer | qa |
| Reports/exports | apps/core/exporters | pages/reports | backend-engineer | qa |
| Design/a11y | — | components, DESIGN.md | product-designer + ux-researcher | code-reviewer |
| Playwright | — | frontend/e2e | qa-test-engineer | code-reviewer |
| Perf/Prod | — | — | performance-engineer, devops-sre | independent |

Directory names above are from the code index; confirm with `grep -i name .claude/index/symbols.tsv` before editing.
