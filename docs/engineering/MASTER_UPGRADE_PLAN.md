# License Manager V5 upgrade plan

Working branch `feature/v5`. Initial HEAD `c13ca3c0634ad6206f7b8b899fcc36d0970bca87`.
The existing mapping work advanced HEAD to `fa883c987e075b7f81bdb1ee3851ddc9c82c47d9`
during discovery. Use that commit as the application baseline for subsequent comparisons.

| ID | Priority | Owner role | Status | Dependencies, scope and acceptance evidence |
| --- | --- | --- | --- | --- |
| V5-00 | P0 | Architect, QA | IN PROGRESS | Inventory all four deliverables and run local gates. Record suite totals and separate clean CI from local results. See [baseline](PHASE_0_BASELINE.md). |
| V5-01 | P1 | Engineering lead | VERIFIED | Apply the existing orchestration workflow to one verified repair. See [Superpowers integration](SUPERPOWERS_INTEGRATION.md). |
| V5-02A | P0 | DevOps | IN PROGRESS | POSIX gate and local SPA verification passed. Commits `cfa6447e` and `39c11229` include these fixes and the Ruff cleanup. Hosted CI remains open. |
| V5-02B | P0 | Django architect | NEEDS APPROVAL | Document the public interface for the licence condition parser used by allotment. Pin equivalent parsing and allocation results and rerun the architecture ratchet. |
| V5-03 | P1 | Backend and database architects | NOT STARTED | Trace service, schema and job ownership. Verify API compatibility, migrations and query baselines before implementation. |
| V5-04 | P1 | Frontend architect | NOT STARTED | Inventory routes and measure load, accessibility and API behaviour. Scope changes against existing workflows and shared primitives. |
| V5-05 | P0 | DFIA and accounting specialists | IN PROGRESS | Initial [regression matrix](DOMAIN_REGRESSION_MATRIX.md) maps owner decisions to candidate suites. Compare live calculations to canonical fixtures and exports. |
| V5-06 | P0 | Security and performance reviewers | NOT STARTED | Audit role and object access against approved policy. Measure representative workloads on isolated infrastructure. |
| V5-07 | P0 | QA | NOT STARTED | Run mandatory suites, including browser workflows, against isolated synthetic data. |
| V5-08 | P0 | Architect and independent reviewer | NOT STARTED | Reconcile evidence, review the committed diff, and determine release readiness. |

## Owner decisions

- The architecture ratchet rejects the allotment import of `condition_pool._parse_pct`. Proposed scope is a documented public name for the existing parser, with identical Decimal handling and existing callers migrated. This crosses a protected calculation service boundary. Approval and targeted pool/allotment regression evidence are required before implementation.
- ADR-004 and OD-04 define accounting entities as a books dimension. Any change to entity access policy needs an approved role and entity access matrix, rollout plan and regression evidence.
- The current Item Report shared table and Excel column list puts ITEM NAME eighth. A later historical checkpoint describes position fourteen. Verify the authoritative specification for each report, including the separate Item Pivot, before changing columns.
- Licence-level balance methods inspected return signed Decimal values. The rules document separate item-level floors and allocation caps. Trace the remaining callers before proposing a change to negative balance behaviour.

The regression matrix records two direct conflicts to resolve before calculation changes. DEC-23 uses the greater linked BOE or invoice quantity, while the V5 brief specifies invoice-first. C-4 uses USD with a conditional high-priority exception, while the V5 brief specifies INR discrepancy bands. Confirm precedence and preserve the existing behaviour pending approval.

## Next checkpoint

Read the application-level pytest result and triage reproducible failures. Prioritize defects
that can be repaired independently of protected calculation, schema and access policy changes.
Capture command, exit status, suite totals, and applicable approval in each checkpoint.
