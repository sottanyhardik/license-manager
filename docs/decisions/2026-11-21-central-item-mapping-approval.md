# Central Item Mapping Approval

The Product Mapping workspace uses the existing `ImportItemMappingApproval` registry and its append-only versions. The Licence Import Item queue groups records by exact original description and the existing HSN identity. Normalized and fuzzy comparisons suggest candidates for explicit review. The confirmation request includes the source IDs and revisions reviewed by the user, so an edit after loading the queue returns a conflict.

A confirmation locks the matching decision, affected licences and source rows. It validates HSN, protects row overrides, and replaces eligible Item Name links in a batch. Explicit confirmation also adds missing licence SION associations to the selected masters and preserves existing associations. Financial and allocation fields remain on their existing write paths. Existing replanning requests are coalesced once per affected licence and dispatched after commit.

A changed source loses its prior applicability. The source revision advances and the audit event records the prior and updated identity. When an approval already exists for the new identity, that decision stays in force for its other sources. The edited source remains pending until confirmed. Normal creates and bulk imports apply exact approvals after commit.

Earlier normalized approvals already covered some records whose original wording was different from the approval's representative wording. The migration preserves those existing links against the historical version. New rows with a variant wording require their own approval. A legacy approved clear is eligible for a named confirmation in the new pending queue. The existing blank-HSN identity remains a separate context under the HSN rules.

A BOE or allotment confirmation records the document, line, import item, source revision, approval identity and version, user and time. A changed relationship, source revision or approval version requires another confirmation. Normal reads and the operational queues use the same approved names from the licence source. Existing plan targets and row-level overrides retain their original behavior.

## Implementation files

| Area | Files |
| --- | --- |
| Licence write and mapping API | `backend/apps/license/api/serializers/{_license_write,license,operational_products}.py`, `backend/apps/license/api/views/item_pivot_intelligence.py`, `backend/apps/license/signals.py` |
| Approval and operational services | `backend/apps/license/services/product_intelligence/{consolidation,description_mapping,import_item_approval,import_item_override,item_name_mapping,mapping_workspace,operational_confirmation}.py`, `backend/apps/license/services/replan_requests.py` |
| Models and migrations | `backend/apps/license/models/{__init__,description_mapping,items,operational_confirmation}.py`, `backend/apps/license/migrations/0069_mapping_reapproval.py`, `0070_product_identification_confirmation.py`, `0071_preserve_legacy_approval_applicability.py` |
| Operational document reads | `backend/apps/allotment/api/serializers.py`, `backend/apps/bill_of_entry/api/serializers.py` |
| Mapping UI and navigation | `frontend/src/pages/mapping/CentralProductMappingWorkspace.tsx`, `CentralProductMappingWorkspace.test.tsx`, `frontend/src/routes/AppRoutes.tsx`, `AppRoutes.licenseRedirect.test.tsx` |
| Licence Import Items UI | `frontend/src/pages/license-overview/ImportItemNameCell.tsx`, `ItemsTab.itemName.test.tsx` |
| BOE UI | `frontend/src/features/bill-of-entry/BoeItemsTable.tsx`, `boeRecordTabs.tsx`, `types.ts`, `__tests__/BoeRecordWorkspace.test.tsx`, `__tests__/fixtures.tsx` |
| Allotment UI | `frontend/src/features/allotment/types.ts`, `tabs/AllotmentItemsTab.tsx`, `tabs/AllottedLicencesTab.tsx`, `__tests__/AllotmentRecordWorkspace.test.tsx`, `__tests__/fixtures.ts` |
| Regression tests | `backend/apps/license/tests/{test_central_mapping_workspace,test_description_mapping,test_import_item_mapping_approval,test_operational_confirmation,test_product_matching_migrations}.py`, `frontend/e2e/reports-menu.spec.ts` |

## Unified BOE and Allotment Planning Item Names

The combined workspace lists each BOE and Allotment document once. It groups exact
stored BOE Product Names and Allotment Item Names across both source types. A
document can be mapped before it has any licence allocations. A blank document
name requires correction on the source document.

Each document stores one current Planning Item Name through the latest document
confirmation. A zero row ID identifies document decisions in the shared audit
table. Prior line decisions remain in history, and document choices are confirmed
in the new workspace. Existing document targets are read for conflict detection.
An explicit correction appends a decision for the reviewed document.

The existing confirmation route serves group review and receives one bulk POST
for both sources. Document locks keep native names stable and serialize
confirmations. The response identifies each affected document by source kind and
ID so the client can update cached rows without reloading the workspace.

`/mapping` shows pending work. The BOE and Allotment bulk selection applies one
Planning Item Name to explicitly selected documents. Confirming an eligible BOE
also applies the name to its linked Allotments, including direct document links
and current active reconciliation allocations. A conflicting Allotment retains
its existing choice. Successfully approved documents leave the queue, and their
history remains available to the application.
