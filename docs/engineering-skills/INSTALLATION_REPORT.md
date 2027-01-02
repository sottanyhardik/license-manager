# Engineering skills installation report (2027-01-02)

Branch `feature/fix-to-production`. No source, migration, DB or config changes were made for this install.

## Installed skills

| Skill | Version | Path | Status |
|---|---|---|---|
| graphify | graphifyy 0.9.140 (`uv tool`) | `.claude/skills/graphify/`, `graphify-out/` | installed, graph built |
| i-have-adhd | ayghri/i-have-adhd `658a9d0` (0.5.0, MIT) | `.claude/skills/i-have-adhd/` (SKILL.md, agents/, LICENSE) | installed |
| unslop | heydamir/unslop `86c7e48` (CC-BY-4.0) | `.claude/skills/unslop/` (SKILL.md, references/, scripts/, agents/, LICENSE) | installed |

Registry: `.claude/skills/README.md`. Project instructions: one short "Engineering skills" section appended to `CLAUDE.md`
(graphify's own section was added by `graphify install --project`; nothing overwritten). `.claude/settings.json` gained graphify
hooks (additive; existing SessionStart/PostToolUse index hooks kept).

Caveats:
- `.claude/skills/` is gitignored (pre-existing rule), so skills are per-checkout; reinstall steps are in the registry.
- `graphify-out/` (95 MB) is now gitignored; regenerate with `graphify update .`.
- `i-have-adhd` is `disable-model-invocation`: it is on when the user types `/i-have-adhd`, not auto-triggered. The reply rules are also written into `CLAUDE.md` so every agent follows them.
- graphify's PreToolUse hooks (`hook-guard`) nudge Bash/Grep/Read toward the graph; they do not block.

## Graphify summary

38,944 nodes, 67,086 edges, 2,135 communities (89% extracted, 11% inferred), built from commit `f7164aae`, 2,487 files, ~21 s, no API cost.
Outputs: `graphify-out/graph.json`, `GRAPH_REPORT.md`, `graph.html` (aggregated view; graph is above the 5,000-node limit).
Query check passed: `graphify query "how does BOE debit a license balance"`, `graphify def BillOfEntryModel` -> `backend/apps/bill_of_entry/models.py:185`.

God nodes: `ItemNameModel` (253), `CompanyModel` (235), `LicenseTrade` (168), `SionNormClassModel` (166), `LicenseBalanceCalculator` (165).
Largest modules: `license/models/core.py` (2,680 lines, 250 symbols), `license/views/item_pivot_report.py` (2,516 lines),
`core/models.py`, `license/services/balance_calculator.py`, `license/tables.py`.

Findings (from static import scan + graph; not yet human-verified):
- Backend app imports are heavily mutual: 11 app pairs import each other (license<->bill_of_entry, license<->trade, license<->reconciliation, core<->license, allotment<->bill_of_entry ...). Many are likely function-local imports; the scan counts them. High risk for import-order bugs.
- Duplicate definitions: `StandardPagination` (`core/pagination.py` and `core/views/master_view.py`), `SafeDateTimeField` (`core/serializers/fields.py` and `license/serializers/license.py`), `ColumnTotal` (`license/table_columns.py` and `license/tables.py`).
- Source-of-truth candidates (graph-indicated, confirm before relying): balances -> `LicenseBalanceCalculator`; planning -> `canonical_planning_service.py`; Item Pivot -> `item_pivot_service.py` (view `item_pivot_report.py` is the API layer); SION rules -> `SionNormClassModel` + planning rules. Existing audits to reconcile with: `docs/master-engineering/01..10`.
- Not done: unused-code sweep, full per-workflow dependency map, broken-relationship audit. Graph is ready for them (`graphify callers/importers`).

## Verification

| Check | Result |
|---|---|
| 3 skills present, SKILL.md readable | pass |
| Skill discovery | graphify and unslop listed in the harness skill list; i-have-adhd present, slash-only |
| Graph build + query | pass |
| Unslop script | `snapshot.mjs` ran on an example page (Playwright from `frontend/node_modules`): pass |
| Unslop audit of frontend (grep tells) | 2 files with gradients, 5 with big shadows/blur, 8 with pulse/bounce, 42 with `uppercase`, 0 emoji. Hotspots: `masters/tables/LedgerTab.tsx` (32 hits), `LicensesTable.tsx`, `planning/PlanningEditor.tsx`. Frontend is already close to clean; no UI edits made |
| Frontend typecheck (`tsc`) | pass |
| Frontend lint | 0 errors, 13 warnings |
| Frontend unit tests (vitest) | 132 files / 865 tests pass |
| Backend pytest (3,830 collected) | 3,828 passed, 2 xfailed, 0 failed (15 min, isolated test DB) |
| Playwright e2e | not run (needs live backend/seeded DB) |
| ADHD output rules | not separately tested; rules are in CLAUDE.md and the skill |

Backend pytest: a first run with `-x` stopped at `test_sync_transport.py::TestPushToAllPeers::test_one_bad_peer_does_not_stop_the_others` (peer-B/peer-C result swapped). The file passed alone (86 passed) and the full re-run without `-x` passed, so it is an order-dependent flake. Fixed: `push_to_all_peers` and the delete-check loop in `sync/push.py` now `order_by("server_id")` (unordered queryset was the cause).

## Outstanding

1. Unslop pass on the hotspot files, one PR each, with regression tests.
2. Cycle review and dedupe of the three duplicated definitions.
3. Decide whether `.claude/skills/` should be committed.
