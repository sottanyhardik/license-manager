# Universal allocation acceptance

**Goal:** Verify a new configuration through the unified Planning workspace, saved runs, utilisation, reporting and Excel.

**Architecture:** Use committed details and their exact plan lines as planning authority. BOE rows remain the authority for BOE debits, and allotment rows remain the authority for reservations. Use additive schema changes and exercise migrations against a disposable database.

- [ ] BOE create, update, partial debit, duplicate, reversal, deletion, over-debit and source/target/relationship protection. Cover the public write path and exact historical identity.
- [ ] Allotment partial and multiple reservations, group members, reversal, duplicate prevention and independent quantity and CIF reconciliation.
- [ ] Searchable source, group, target, norm and licence selectors in Planning. Validate mappings, bases, prices, priorities and shortfall configuration.
- [ ] Item Report complete test file and published results, planned/unplanned rows, identity, debit, filters, search, drilldown and export.
- [ ] Item Pivot tabs, quantity/CIF, attribution, balance, formatting and same-fixture UI/Excel comparison.
- [ ] Real Playwright runs through two configurations and verify saved DB results, BOEs, allotments, reports and Excel.
- [ ] Record disposable forward, preservation, provenance, rollback and reapply evidence.
- [ ] Run backend and frontend suites, Playwright, Django checks, migration drift, typecheck, lint and build. Resolve introduced defects.
- [ ] Record commands, exit codes, test counts, modified files and every remaining gap.
