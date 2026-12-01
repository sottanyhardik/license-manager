# Norm-driven mapping, Planning and Item Pivot

## Repository and data audit

Work is on `feature/v5` at `c13ca3c0` with existing worktree changes. The confirmed Item Name workflow uses an exact original description and trimmed HSN. Previous Item Names used a nullable self-parent and Plans stored the import source and product. The original product, parent and historical mappings retain those identities.

The local `lmanagement` database was inspected in a read-only transaction. The norm membership schema was absent. The canonical calculators produced the following baseline totals over the distinct licences that recorded each norm. The two populations can overlap.

| Norm | Licences | Import rows | Original CIF | Canonical debit | Outstanding allotment | Billed term | Financial available CIF |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| E126 | 76 | 626 | 49,771,974.59 | 33,334,717.280 | 2,046,527.15 | 0 | 14,390,730.16 |
| E132 | 104 | 800 | 128,641,069.90 | 54,875,057.190 | 4,680,010.00 | 0 | 69,086,002.71 |

## Identity and migrations

The existing SION and Item Name masters supply the norm, parent and reusable product identities. A norm-parent and child membership record bind those identities without copying Item Names. Memberships are ERP-owned. Central master data remains authoritative for canonical Item Names. A locally confirmed source carries one norm-parent FK. A separate exact registry allows the same description and HSN to have independently approved parents in different norms. Manual licence-only decisions leave the reusable exact rule in place.

Migrations are additive. New references on import rows, plan rows, BOE debit rows and allotment rows are nullable so legacy records remain readable. The new catalogues and approval registry start empty. No historical membership or attribution is inferred. Legacy single-parent and standalone Planning remain available for sources that have not been confirmed into the norm workflow. Active norm-confirmed sources govern their own mapping and never fall back to a legacy child catalogue.

## Workflow and audit

Licence Overview → Import Items contains the SION and product mapping panel. The panel preselects an unambiguous recorded norm, lists applicable parents, and explains exact or existing-link suggestions. It allows up to 250 reviewed row decisions in one transaction. A conflict with an existing exact rule requires a deliberate licence-only decision or a separate resolution of the legacy approval. Future imports inherit only exact description and HSN matches in one verified applicable scope.

Planning expands active membership drafts with blank quantities. Saved scoped rows bind the source, norm parent and child membership. Rule-based replacements are blocked for licences with scoped allocations. Planning review preserves previous quantities and priorities. Actual usage follows the source and verified membership, with separate handling for unplanned and unresolved transactions.

Item Pivot shows the norm-specific parent and child alongside the transaction and Planning trace. Group details and workbook rows carry the SION explicitly. Existing canonical balance services supply financial values. Membership retirement uses a dependency preview, review flags and audit without deleting the reusable product or reassigning posted transactions.

No production or development migration was run. The representative production-shaped E126/E132 workflow and reconciliation are exercised on isolated PostgreSQL fixtures. The local baseline is available for a post-migration comparison once configured memberships are reviewed.
