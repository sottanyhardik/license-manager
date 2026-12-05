# License Manager V5 upgrade plan

Working branch `feature/v5`. Current checkpoint HEAD `7cadaf38`.
Initial HEAD `c13ca3c0634ad6206f7b8b899fcc36d0970bca87`.
The existing mapping work advanced HEAD to `fa883c987e075b7f81bdb1ee3851ddc9c82c47d9`
during discovery. Use that commit as the application baseline for subsequent comparisons.

| ID | Priority | Owner role | Status | Dependencies, scope and acceptance evidence |
| --- | --- | --- | --- | --- |
| V5-00 | P0 | Architect, QA | VERIFIED | 2026-12-02 local gate refresh recorded for frontend, backend, MDS and mds-client. See [baseline](PHASE_0_BASELINE.md). |
| V5-01 | P1 | Engineering lead | VERIFIED | Upstream Superpowers reference pinned, compatibility documented, 25 project skills added/extended, and existing orchestration retained. See [Superpowers integration](SUPERPOWERS_INTEGRATION.md), [audit](SUPERPOWERS_AUDIT.md), and [skills catalog](SUPERPOWERS_SKILLS_CATALOG.md). |
| V5-02A | P0 | DevOps | IN PROGRESS | POSIX gate and local SPA verification passed. Commits `cfa6447e` and `39c11229` include these fixes and the Ruff cleanup. Hosted CI remains open. |
| V5-02B | P0 | Django architect | NEEDS APPROVAL | Document the public interface for the licence condition parser used by allotment. Pin equivalent parsing and allocation results and rerun the architecture ratchet. |
| V5-03 | P1 | Backend and database architects | IN PROGRESS | Backend root and app-level suites expose current regressions. BOE list query-budget regression repaired and verified locally on 2026-12-02. Stored available quantity remains owner-decision scoped because current tests and D-F documentation disagree on integer floor versus 3-decimal stored quantity. |
| V5-04 | P1 | Frontend architect | IN PROGRESS | Inventory routes and measure load, accessibility and API behaviour. Scope changes against existing workflows and shared primitives. |
| V5-05 | P0 | DFIA and accounting specialists | IN PROGRESS | Initial [regression matrix](DOMAIN_REGRESSION_MATRIX.md) maps owner decisions to candidate suites. Current failing app-level suites include CIF attribution, DEC-50 audit coalescing, hidden BOE stored quantity and mixed planning waterfall. |
| V5-06 | P0 | Security and performance reviewers | NOT STARTED | Audit role and object access against approved policy. Measure representative workloads on isolated infrastructure. |
| V5-07 | P0 | QA | NOT STARTED | Run mandatory suites, including browser workflows, against isolated synthetic data. |
| V5-08 | P0 | Architect and independent reviewer | NOT STARTED | Reconcile evidence, review the committed diff, and determine release readiness. |

The [owner decision register](OWNER_DECISIONS_REQUIRED.md) records the parser interface design and the open domain, report and access policies.

## Next checkpoint

Continue the 2026-12-02 backend app-failure triage by dependency cluster. The BOE list
query-budget pair is now fixed locally. Keep stored available quantity changes on hold
until the owner resolves the integer-floor versus 3-decimal stored-quantity conflict.
Next safe candidates are API/report contract failures that can be characterized without
changing protected calculation rules. Capture command, exit status, suite totals, changed
files, and approval scope in each checkpoint.
