# ERP architecture

See [project architecture](../02-architecture.md), [calculation ownership](../architecture/CALCULATION_OWNERSHIP.md) and [accounting integration](../erp-accounting/04-accounting-integration-design.md).

- Django/DRF own permissions, validation and transactions. React/Vite owns workflows. PostgreSQL stores ledgers and provenance. Redis/Celery run scheduled and long operations. MDS owns master-data writes where enabled.
- Published configuration and source snapshots produce immutable allocation runs and exact per-source details. Every detail materialises a plan line. Planning, Allotment, BOE provenance and reports use those persisted identities.
- BOE RowDetails is the debit authority. Utilisation records preserve source, target, allocation, plan and BOE item identity for partial debits. Allotment reservations use the same plan FK and approved conversion rules.
- Existing customs and financial balance services own licence-level totals. Accounting posts immutable vouchers through EntityBooks on the Company master.
