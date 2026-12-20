# Current blockers (owner / CA decisions)

Only items that need a human. Source of truth for workstream detail: `docs/ERP_AUTONOMOUS_EXECUTION_STATUS.md`.

| ID | Blocker | Needs | Impact |
|---|---|---|---|
| B1 | Customer, Supplier, Country, Currency, Category, Unit masters do **not** exist (Company is the single party master) | Owner: are these new features? field lists? | Cannot add without inventing requirements (CLAUDE.md §2a) |
| B2 | A-2 stored quantity; T5–T9 | Owner approval (frozen 2026-11-17) | Not implemented |
| B3 | GST on licence trades, TDS sections/rates, inventory costing | CA | Accounting incomplete |
| B4 | BOE list perf (~818 queries / 100 rows, per-row available CIF) | Owner: touches protected balance code | Deferred |
| B5 | System of record / Tally cut-over (D6/AD-02) | Owner + CA | Tally connector deferred |
| B6 | `git push` of `feature/v5` | Owner approval | Local-only commits |
