# Engineering changelog


## 2026-12-02

- Optimized BOE list serialization by precomputing authoritative available CIF for the
  serialized page and preserving the existing single-row fallback. Verified with the BOE
  query-budget tests and BOE API contract suite.

- Reduced duplicate aggregate work in the license balance snapshot by reusing the
  purchase-credit map and sale-debit component map already computed in the composed
  financial-balance path. Updated the overview summary query-budget assertion to enforce
  the 48-query ceiling while allowing lower counts.

- Integrated the Superpowers engineering methodology as a pinned reference snapshot and License Manager-specific skill catalog. Added compatibility, implementation, audit, and agent workflow documentation.

## 2026-12-02 — Superpowers independent audit hardening

- Added `scripts/dev/validate-superpowers-integration.py` to validate Superpowers integration skill metadata, upstream provenance, docs, and literal local references.
- Verified upstream commit `22f0b463e7a5e579904dd6211a520321035526f7` exists and that copied upstream reference files match the commit for files present.
- Documented that `.claude/reference/superpowers/` is a partial reference snapshot containing skills, README, LICENSE, and provenance rather than a complete repository mirror.
- Added explicit CIF safeguards to BOE reconciliation, canonical item mapping, DFIA business-rule, and license reporting skills.
- Rebuilt the project index and ran scoped diff checks for integration files.


## 2026-12-02 — Superpowers Phase 2 activation runbook

- Added `docs/engineering/SUPERPOWERS_ACTIVATION.md` with current Claude Code and Codex CLI plugin status, official installation procedures, verification matrices, daily skill routing, rollback notes, and approval-required actions.
- Recorded that Claude Code `2.1.330` is available locally with `claude-plugins-official` configured, while Superpowers is not installed.
- Recorded that Codex CLI `0.172.0` is available locally and `superpowers@openai-api-curated` is available but not installed.
- Documented the Codex marketplace cache version discrepancy: Codex curated plugin `6.3.0` versus repository pinned upstream `7.0.2`.
- Preserved application code and protected business logic.


## 2026-12-02 — Superpowers Codex reconnaissance

- Added `docs/engineering/SUPERPOWERS_CODEX_RECONNAISSANCE.md` to record repository state, Codex instruction discovery, skill counts, missing activation components, and modification scope.
- Added `docs/engineering/SUPERPOWERS_CODEX_ACTIVATION_REPORT.md` to record Codex CLI version, marketplace status, version compatibility, blocked runtime tests, and required approval gate.
- Verified `codex plugin add superpowers@openai-api-curated` remains the installed CLI syntax.
- Documented that the Codex curated marketplace package is official by repository URL but stale at `6.3.0` compared with pinned upstream `7.0.2`.
- Preserved application code and protected business logic.


## 2026-12-02 — Superpowers official plugin installation

- Installed `superpowers@openai-api-curated` into Codex CLI. Installed package cache version is `981b02c0`; manifest version is `6.3.0`; repository is `https://github.com/obra/superpowers`.
- Installed `superpowers@claude-plugins-official` into Claude Code. Installed version is `7.0.2`.
- Verified Claude Code runtime visibility with `claude -p`; 15 namespaced `superpowers:` skills were visible.
- Confirmed Codex runtime invocation is blocked by missing local Codex authentication. `codex doctor` reports no credentials and `codex exec` returns 401 before model execution.
- Added `docs/engineering/SUPERPOWERS_FINAL_COMPLETION_REPORT.md`.
- Preserved application code and protected business logic.


## 2026-12-02 — Superpowers Codex runtime auth recheck

- Re-ran `codex doctor` and `codex login status`; local Codex runtime still reports no usable credentials.
- Attempted fresh `codex exec` runtime session; blocked by 401 before model execution.
- Verified `superpowers@openai-api-curated` remains installed and enabled at cache `981b02c0`, manifest `6.3.0`.
- Ran `codex plugin marketplace upgrade --json`; no newer configured marketplace package was selected.
- Reconfirmed upstream `obra/superpowers` is version `7.0.2` with 15 skills.
