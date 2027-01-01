# DATABASE INTEGRITY
Authoritative: `database-audit.md`, `/docs/05-database.md`, `financial-validation.md`. Migration check and FK/orphan scan NOT re-run this pass (T-Q01).
Rules: local `lmanagement` is re-synced by other sessions; integrity scans run on a disposable copy. Historical BOE reconciliation counts (1,043 / 317 / 2 / 53 / 1,699 / 109) are unverified until T-E03.
Balance rule: overdrawn licences report negative balance; new-allotment availability clamps at 0 (DEF-007).
