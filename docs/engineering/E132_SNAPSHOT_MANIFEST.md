# E132 Snapshot Manifest (read-only, 2026-12-21)

- File: `backups/snapshots/e132_snapshot_20261221.dump` (pg_dump -Fc, gitignored, mode 600, dir 700)
- SHA-256: `760b2cd3a4a16bc2d5e8f5a7be53da759356fbf10131ee23dd333bd3c132e143` (size 14,755,230 bytes)
- Source: local Postgres `lmanagement` (user drushahardiksottany). NOT production. Schema is stale (latest license migration 0083_incentivelicense_add_seis), so it is NOT production-shaped.
- Tables: `license_*`, `allotment_*`, `bill_of_entry_*`, `core_*`, `reconciliation_*` (122 table-data entries). Excludes accounts, trade, incentives.
- Contains company/licence data: keep protected. Do not commit or share.
- Scope counts: licences 2,261; export items 2,254; BOEs 14,774; allotments 6,789; allotment items 12,240; licence item plans 2,298; planning rules 78.
- E132 scope: 106 licences, 814 import items, 277 plans, 19 rules (11 active); E132 norm ids: 11 rows in `core_sionnormclassmodel`.
- Writes made: none (dump is a read only). Restore only into an isolated scratch DB (`TESTING=true`).
- Gap: a production-shaped snapshot still needs a production dump taken by the owner.
