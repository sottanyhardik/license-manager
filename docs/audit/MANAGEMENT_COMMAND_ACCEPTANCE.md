# Management Command Acceptance

## Current Evidence

- Focused SION regression after consolidation: `TEST_DB_NAME=test_lmanagement_mgmt_sion backend/.venv/bin/python -m pytest backend/apps/license/tests/test_sion_shadow_comparison.py -q --no-cov` exited 0 with 8 passed in 21.22s.
- Project command help registry regression: `TEST_DB_NAME=test_lmanagement_mgmt_help backend/.venv/bin/python -m pytest backend/apps/core/tests/test_management_command_audit.py -q --no-cov` exited 0 with 83 passed in 31.16s.
- Existing command-focused regression sweep: `TEST_DB_NAME=test_lmanagement_mgmt_commands backend/.venv/bin/python -m pytest <17 command test files> -q --no-cov` exited 0 with 184 passed in 62.38s.
- Repository path verified: `/Users/drushahardiksottany/PycharmProjects/license-manager`.
- Branch verified: `feature/v5`.
- Dirty worktree recorded before edits; no reset, clean, stash or revert was run.
- Project rules read: `CLAUDE.md`, `AGENTS.md`, `.claude/rules/*`, `.claude/index/*`, and `docs/ERP_AUTONOMOUS_EXECUTION_STATUS.md`.
- Project-owned command modules discovered: 84 Python files under `backend/apps/**/management/commands`, including one private helper.
- Project-owned executable commands with help captured: 83.
- `--help` result: 83/83 exited 0.

## Not Yet Complete

This audit is in progress. Several commands have existing direct tests, but many still need fixture-backed success, invalid input, empty data, duplicate data and side-effect assertions before the acceptance criteria can truthfully be marked complete. Destructive, external and migration-history commands remain source/help inspected only until a controlled fixture path is built.

## Required Next Verification

- Broaden fixture-backed execution to the remaining commands without direct tests.
- Run backend quality gate after code changes.
- Fill exact stdout/stderr excerpts for every directly executed command, using generated evidence files instead of fabricated summaries.
