# License Manager architecture diagrams

One HTML source (inline SVG, shared editorial style, shipped default skin) plus an exported SVG for each diagram. Facts come from the code index, the route/model/service files, and the existing docs in `docs/` and `docs/master-transformation/`. Nodes marked UNVERIFIED (dashed outline) or listed in a diagram's notes were not confirmed in code.

| # | Diagram | Source | Unverified / caveats |
|---|---|---|---|
| 1 | Enterprise application sitemap | `01-enterprise-sitemap.html` | none material; "any signed-in user" routes per `ProtectedRoute` |
| 2 | Frontend route architecture | `02-frontend-route-architecture.html` | `routes/config.js` nav consumer not traced |
| 3 | Backend API architecture | `03-backend-api-architecture.html` | lists are representative; `tasks` app usage unverified |
| 4 | PostgreSQL ER (18 principal models) | `04-postgresql-er.html` | FKs read from model source, not the live DB; `db_table` names not checked |
| 5 | Module dependency (arc diagram) | `05-module-dependency.html` | counts from `imports.tsv` (pairs >= 5); geometry checker reports arc overlaps, likely a limit of its arc approximation |
| 6 | Licence lifecycle | `06-licence-lifecycle.html` | expiry setter and transfer ordering unverified |
| 7 | Import and export workflows | `07-import-export-workflows.html` | parse-then-save step unverified |
| 8 | Planning and mapping decision flow | `08-planning-mapping-decision-flow.html` | ambiguous-target label; Not-verified re-entry |
| 9 | Financial transaction flow | `09-financial-transaction-flow.html` | allocation to `LicenseBalance` path unverified |
| 10 | Reconciliation workflow | `10-reconciliation-workflow.html` | auto-run of `boe_link_reconciler` unverified; notes a frontend/backend write-role mismatch |
| 11 | Superuser governance | `11-superuser-governance.html` | `/auth/me` role payload unverified |
| 12 | Agent orchestration | `12-agent-orchestration.html` | arrows follow the README typical flow, not enforced routing |

SVG exports sit beside each HTML file (`NN-name.svg`). PNG/PDF were not produced: Playwright is not installed in this environment, so the diagrams were not visually reviewed. They passed the skill's `self_check.py` and `verify_geometry.py` (except diagram 5, see above).

Diagrams 1, 3, 4 and 7 exceed the skill's 9-node budget on purpose (zoned "faithful" detail); each lists what was left out in its notes.
