# Protected Workspace Manifest

Recorded 2026-11-16. The original workspace is **read-only** for the ERP implementation programme.
Nothing in it is reset, cleaned, stashed, committed, reverted or overwritten. Implementation work happens only in the pinned worktrees below.

## Original workspace

| Field | Value |
|---|---|
| Path | `/Users/drushahardiksottany/PycharmProjects/license-manager` |
| Branch | `feature/version5` |
| HEAD (approved base) | `e6dfc9b7cd74e0cdd485e90bbaa4c87e73011a31` |
| Stash | empty |

### Staged (do not touch)
- `D backend/.env_dgft`: OD-06 untracking of the DGFT config. The file is **not read** by the programme.

### Unstaged modifications (OD-06 security remediation + owner edits; preserve)
`.DS_Store`, `.claude/hooks/guard_bash.py`, `.claude/hooks/test_guard_bash.py`, `.claude/memory/decisions.md`,
`.claude/settings.json`, `.gitignore`, `.idea/license-manager.iml`,
`D .idea/runConfigurations/Run_All__React___Beat__backend_worker_launchd_.xml`,
`audit_evidence/pass1/BL-EXP/01/query_result`, `backend/.env.example`, `backend/apps/core/apps.py`,
`backend/apps/core/tests/test_production_settings.py`, `backend/lmanagement/settings.py`,
`backend/setup/Backup & Restore Script`, `backend/setup/PostgreSQL Commands`, `backend/setup/reset_lmanagement.sql`,
`docs/erp-transformation/12-decisions-register.md`, `docs/guides/MANAGEMENT_COMMANDS.md`,
`docs/modules/PHASE_4E_B_TEST_ENVIRONMENT_AUDIT.md`, `master-data-service/.env.production.example`,
`scripts/database/db-tools.sh`, `scripts/dev/quality-gate.sh`, `scripts/diagnostics/server-health.sh`.

### Untracked (OD-06 deliverables + orchestration state; preserve)
`.claude/orchestration/bin/orch.py`, `.claude/state/queue.json`, `backend/.env_dgft.example`,
`backend/apps/accounts/management/commands/{force_password_reset,invalidate_all_sessions}.py`,
`backend/apps/accounts/security_actions.py`, `backend/lmanagement/{checks,security_config}.py`,
`backend/tests/test_od06_{credential_commands,security_config}.py`,
`docs/security/OD-06-{handover,history-remediation-assessment,remediation-manifest,rotation-runbook}.md`,
`frontend/tsconfig.tsbuildinfo`.

### Relevant ignored paths (never read or deleted)
Secrets: `.env`, `backend/.env_dgft` (names only; contents never read).
Local state: `.venv/`, `backend/.venv` (shared interpreter for all worktrees), `backend/media/`, `backups/`,
`backend/celerybeat-schedule*`, `backend/htmlcov/`, `.claude/index/*`, `.claude/settings.local.json`,
`.claude/memory/session-log.md`, `.idea/workspace.xml`, `.idea/dataSources*`.

## Consequences for implementation
- The approved base `e6dfc9b7` **does not contain OD-06**. In particular `backend/lmanagement/settings.py`,
  `backend/apps/core/apps.py`, `.gitignore` and `scripts/dev/quality-gate.sh` differ from the workspace.
  Worktree tasks must not edit these files. If a task needs one of them, stop and ask the owner first (risk of a merge conflict with OD-06).
- No commits and no pushes without explicit owner approval.

## Worktrees (all pinned to `e6dfc9b7`)

| Path | Branch | Purpose |
|---|---|---|
| `../license-manager-implementation` | `feature/erp-implementation` | **peer session c7's integration tree (do not write)** |
| `../lm-impl-integration-f4` | `feature/erp-integration-f4` | This session's integration + tracking docs |
| `.claude/worktrees/T-013` | `orch/T-013` | T-013 AUTHZ-02 (queue-managed) |
| `../lm-impl-od07-apiv1` | `feature/erp-impl-od07-apiv1` | T-05 `/api/v1/` aliases |
| `../lm-impl-boe-perf` | `feature/erp-impl-boe-perf` | peer c7: BOE perf |
| `../lm-impl-od21-labels` | `feature/erp-impl-od21-labels` | peer c7: OD-21 labels |
| `../lm-impl-od08-deadcode` | `feature/erp-impl-od08-deadcode` | T-03 OD-08 §A removal batch |
| `../lm-impl-od02-customs` | `feature/erp-impl-od02-customs` | peer c7: OD-02 customs |

## Test isolation
Every worktree test run sets a unique `TEST_DB_NAME` (e.g. `test_lm_t01`) against the **local** Postgres only.
Runs use the interpreter `/Users/drushahardiksottany/PycharmProjects/license-manager/backend/.venv/bin/python`.
