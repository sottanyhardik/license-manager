# Item Pivot, Canonical Mapping, and Optimization Audit

## Scope

This audit covers the current Item Pivot, canonical mapping, split planning, PlanningGroup, and balance integration state on branch `feature/v5` as of 2026-12-04. It is an audit and design checkpoint only. Product code changes are intentionally deferred until the unresolved split-by-percentage and split-by-rate policy decisions are approved.

## Existing architecture and data flow

1. Licence import entitlement starts in `LicenseImportItemsModel` with source description, HSN, quantity, CIF, stored available quantity/value cache fields, and a many-to-many `items` relationship to `ItemNameModel`.
2. Canonical item identity is represented by `ItemNameModel` and norm membership models in `backend/apps/core/models.py`. `LicenseImportItemsModel.confirmed_norm_parent`, mapping revision fields, import description approval models, source-name mapping models, and product intelligence services provide mapping provenance and reapproval workflows.
3. BOE and allotment rows carry planning target fields through their own models and use source-name mapping services. The existing tests cover that BOE/allotment mappings can inherit or apply canonical targets without HSN-only or description-only remapping.
4. Item Pivot backend is centered on `ItemPivotService.build()` and projections in `item_pivot_item_summary.py`, with API/report/export facade files under `backend/apps/license/api/views/item_pivot_*`. Current grouping already uses identity pieces and canonical item identity plus SION-like text keys in several projections.
5. Item Pivot frontend exists under `frontend/src/pages/reports/ItemPivotReport.tsx` with filters, sticky columns, export actions, item groups, and drill-down sections. The current visible fixed columns are licence-oriented and differ from the new requested canonical item workspace columns.
6. Mapping frontend exists under `frontend/src/pages/mapping/`, including product mapping, description mapping, approved mappings, mapping changes, and bulk mapping flows. These routes appear integrated as `/mapping` and related internal tabs.
7. Planning persistence uses `LicenseItemPlan`, including import item, canonical item, norm parent, child membership, planned quantity/CIF/rate, baseline used snapshots, rule provenance, and PlanningGroup provenance.
8. PlanningGroup models provide owner-configurable groups, members, modes, priorities, split percentage, fixed/flexible rate fields, active/approved flags, policy JSON, append-only versions, and idempotent confirmations.
9. Pure planning logic already exists in `split_planning_optimizer.py` and is adapted by `planning_group_optimizer.py`. Tests cover Decimal-only inputs, quantity split, fixed/flexible buckets, WPC/SWP value optimization, blocked products, duplicate keys, stale preview fingerprints, and idempotent confirmation.
10. Balance authority remains `balance_calculator.py` and related item-usage services. Stored values are caches and must reconcile to canonical transactions.

## Gaps against the new specification

1. The requested Item Pivot is item-centric with columns `Item Name`, `SION Norm`, HSN codes, licence count, entitlement/allotted/debited/planned/balance CIF and quantity, utilization percentage, mapping status, planning status, and exception status. The current frontend pivot remains primarily licence-row oriented with dynamic item columns and does not yet expose the requested canonical item control workspace as the primary layout.
2. The current Item Pivot backend has item-summary projections, but the audit did not verify a single API response that exactly matches the new 20-column item-centric contract and expandable breakdowns for licence, import item, HSN, BOE, allotment, and generated plans.
3. Universal search is present in mapping/report areas but needs a targeted contract check that every relevant endpoint searches product description with `icontains` and HSN with prefix `startswith`, preserving HSN strings.
4. Mapping workflows exist, but the new specification requires one canonical workflow spanning licence import item mapping, BOE inheritance, allotment inheritance, planning inheritance, exact-match propagation, future exact-match auto-mapping, conflict resolution, and history. Current pieces are distributed across multiple workspaces and services.
5. The optimization engine exists as a pure module, but the new objective is broader than existing PlanningGroup tests. It must choose across eligible licences and canonical item/SION groups to minimize residual CIF first and maximize quantity second, while respecting available CIF and quantity balances.
6. Existing split policy behavior is partially encoded before the owner has supplied the final split-by-percentage and split-by-rate rules. This must be reconciled before expanding allocation logic.
7. The plan generation workspace exists for PlanningGroups, but the requested workflow adds selection of canonical items, SION norms, eligible licences, split rules, before/after balances, manual adjustment, draft save, confirmation, and reservation ledger integration. The current UI appears narrower.
8. Export parity for the new item-centric pivot has not been verified. Existing Excel export code exists, but tests must inspect actual workbook cell types and totals for the new columns.
9. No evidence yet proves that generated plans from the optimizer reconcile back to the Item Pivot summary and licence-level ledgers across multiple licences, multiple SION norms, mappings, outstanding allotments, and existing BOE debits.
10. The current data model uses `LicenseImportItemsModel.items` as a many-to-many relation. The directive says Licence Import Item has canonical `item_name_id`. The existing implementation may intentionally support multiple names or parent/child norm memberships. This needs a compatibility design that preserves existing mapping history and does not destructively collapse many-to-many data.

## Business questions required before implementing split policy

### Q1. What does split percentage allocate?

Example: A licence has 1,000 kg and USD 2,000 CIF. Two products have 50% and 50%.

Options:

- Percentage of quantity gives each product 500 kg, then CIF follows rate.
- Percentage of CIF gives each product USD 1,000, then quantity follows rate.
- Percentage of the final planned portfolio applies after licence selection across multiple licences.

Recommendation: Use percentage as a quantity split only when the policy explicitly names quantity, because existing tests and prior split-planning code already validate quantity-based split behavior. Add a separate policy type for CIF percentage.

Effect: Quantity percentage preserves quantity entitlement intent. CIF percentage uses CIF more directly but can leave quantity residual when rates differ.

### Q2. What is the authoritative rate source?

Example: WPC can be USD 13/kg in the planning example, while a licence import item may have a different historical unit price.

Options:

- Licence unit price from entitlement.
- Historical BOE unit price.
- Invoice unit price.
- User-entered target rate on the planning group/member.
- Calculated CIF divided by quantity from current entitlement.

Recommendation: Treat user-entered PlanningGroup member rate as the optimization input when present, and show licence/historical rates only as reference until the owner approves automatic rate sourcing.

Effect: User-entered rates are auditable and configurable. Historical rates may improve realism but require a policy for which document wins.

### Q3. Can flexible rates be changed automatically to fit CIF?

Example: 500 kg at USD 1.70 plus 500 kg at USD 5.00 totals USD 3,350. Existing optimizer tests also cover reducing the flexible rate to USD 2.30 when total CIF budget is USD 2,000.

Options:

- Flexible rate is a proposed rate the optimizer may adjust within min/max, requiring confirmation.
- Flexible rate is fixed for a specific plan unless the user manually edits it.
- Flexible rate is adjusted only downward to avoid over-CIF.
- Flexible rate is adjusted both upward and downward to consume CIF as close to zero as possible.

Recommendation: Keep optimizer-generated flexible rate changes as proposals requiring explicit confirmation, matching current test naming `proposal_requires_confirmation`.

Effect: Automatic adjustment improves CIF utilization but changes commercial assumptions. Confirmation keeps the audit trail clear.

### Q4. What is the multi-licence selection priority?

Example: Two eligible licences can supply WPC. Licence A expires earlier with smaller CIF. Licence B has a better rate match.

Options:

- Earliest expiry first.
- Largest available CIF first.
- Best residual-CIF optimization regardless of expiry.
- Manual priority on licence or planning group.
- Hybrid policy with expiry as a hard tie-breaker after CIF minimization.

Recommendation: Use earliest expiry as the default tie-breaker after satisfying hard constraints and the primary residual-CIF objective, unless the owner wants FEFO to override optimization.

Effect: FEFO reduces expiry risk. Pure optimization may leave near-expiry entitlement unused.

### Q5. Does planned-but-not-allotted reduce availability during optimization?

Example: A saved plan has 200 kg WPC but no allotment yet.

Options:

- Draft plans do not reduce availability.
- Confirmed plans reserve operational availability.
- Only allotments reserve availability.

Recommendation: Preserve the approved lifecycle that plans remain separate from actual BOE debits. Treat only statuses explicitly approved as reservations as reducing operational free-to-plan.

Effect: Reserving confirmed plans prevents competing plans. Ignoring plans allows overbooking unless conflicts are surfaced.

### Q6. How should three-decimal quantity rounding residuals be assigned?

Example: 1 kg split three ways gives 0.333, 0.333, 0.333 and a 0.001 residual.

Options:

- Largest remainder.
- Highest priority item.
- Earliest expiry licence.
- Leave residual unallocated.

Recommendation: Largest remainder, then priority, then stable ID, because existing `apportion()` already uses deterministic largest-remainder rounding.

Effect: Deterministic rounding avoids hidden overutilization and keeps totals reproducible.

### Q7. What should happen when no feasible plan can consume all CIF?

Example: USD 100 remains but every eligible item has exhausted quantity.

Options:

- Leave residual visible with reason.
- Create an exception requiring manual override.
- Lower/raise flexible rates if policy permits.
- Search other canonical items or SIONs.

Recommendation: Return the best feasible plan and expose residual reason, matching the directive.

Effect: Prevents forced overutilization and makes stranded CIF actionable.

## Phased implementation plan

### Phase 1. Contract tests and item-centric pivot projection

- Add backend tests for an item-centric pivot API projection grouped by `canonical_item_id + normalized_sion`.
- Include multiple licences, multiple HSNs, mapped and unmapped items, allotment, BOE, and plan lines.
- Implement the smallest read-only projection using existing `ItemPivotService` and `item_pivot_item_summary.py` data.
- Add frontend rendering tests for the 20 requested columns, empty state, filters, and drill-down placeholders backed by real API fields.

### Phase 2. Canonical mapping workflow consolidation

- Add tests proving exact Product Description + HSN propagation, future exact-match auto-mapping, unmapped exception visibility, and conflict history.
- Reuse current product intelligence and mapping services.
- Add an API façade that presents one workflow over existing mapping services without rewriting history.
- Update mapping UI to present the unified workflow while preserving existing tabs where needed.

### Phase 3. Optimization policy framework

- Add pure tests for policy objects without changing the existing optimizer behavior.
- Represent percentage basis, rate source, licence priority, item priority, residual policy, and rounding policy explicitly.
- Validate that missing owner-only policy decisions are rejected with actionable errors instead of guessed.

### Phase 4. Multi-licence optimization engine

- Extend the pure optimizer to accept eligible licence/import-item candidates and return proposed allocations with residuals and explanations.
- Keep Decimal validation after any search/solver step.
- Do not add a solver dependency unless deterministic allocation fails a documented required case.

### Phase 5. Plan generation workspace

- Add backend preview endpoints using live balances and policy objects.
- Add stale fingerprint confirmation, draft save, and plan provenance using existing `LicenseItemPlan` fields.
- Add frontend selection, preview, before/after balances, errors, and manual adjustment screens.

### Phase 6. Exports and reconciliation

- Add Excel export tests for item-centric pivot cell types, HSN text, numeric quantities/CIF/rates/percentages, dates, and UI parity.
- Add reconciliation tests that generated plans match Item Pivot, licence balance, and ledger projections.

## Independent tasks that can safely begin immediately

1. Write characterization tests for the current Item Pivot API shape and frontend fixed columns. This changes only tests and documents the baseline.
2. Add a read-only backend test fixture proving current grouping behavior for `canonical_item_id + normalized_sion` across two licences. If it fails, keep it as the first RED test for Phase 1 after design approval.
3. Add pure policy validation tests that reject unresolved percentage/rate policies with explicit errors. This can be done without choosing the owner’s final rules.
4. Add frontend tests that the Item Pivot can display unmapped and conflict statuses if provided by the API.
5. Add documentation-only acceptance matrix rows for the new Item Pivot and optimization work in the existing audit documents.

## Approval gate

Implementation of product code should wait for approval of this design and answers to Q1-Q7. The only safe work before approval is characterization tests, documentation, and tests for rejecting unresolved policy configurations.
