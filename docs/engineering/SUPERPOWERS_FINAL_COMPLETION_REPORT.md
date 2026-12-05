# Superpowers final completion report

Date: 2026-12-02

## Overall status

PARTIALLY COMPLETED.

Repository integration, official plugin installation, Claude Code runtime verification, skill validation, and documentation are complete. Codex CLI plugin installation is complete, but Codex runtime invocation is blocked by missing local Codex authentication.

## Official source and provenance

- Official upstream: `https://github.com/obra/superpowers`.
- Pinned repository reference commit: `22f0b463e7a5e579904dd6211a520321035526f7`.
- Pinned upstream manifest version: `7.0.2`.
- Upstream license: MIT.

## Installation results

| Component | Version | Status |
| --- | --- | --- |
| Codex CLI | `0.172.0` | Installed locally. `0.173.0` is available, but not required for this integration. |
| Superpowers Codex plugin | cache `981b02c0`, manifest `6.3.0` | Installed and enabled from `openai-api-curated`. Runtime blocked by missing Codex auth. |
| Claude Code | `2.1.330` | Installed locally. |
| Superpowers Claude Code plugin | `7.0.2` | Installed, enabled, and runtime-visible. |

## Version compatibility

The Codex curated marketplace package is official by repository identity, but older than the pinned upstream and Claude Code plugin. It contains 14 skills and lacks `diagnosing-superpowers`. The pinned reference and Claude Code plugin contain 15 skills.

| Skill | Pinned reference | Codex marketplace package | Compatible |
| --- | --- | --- | --- |
| `brainstorming` | Yes | Yes | Yes |
| `diagnosing-superpowers` | Yes | No | No |
| `dispatching-parallel-agents` | Yes | Yes | Yes |
| `executing-plans` | Yes | Yes | Yes |
| `finishing-a-development-branch` | Yes | Yes | Yes |
| `receiving-code-review` | Yes | Yes | Yes |
| `requesting-code-review` | Yes | Yes | Yes |
| `subagent-driven-development` | Yes | Yes | Yes |
| `systematic-debugging` | Yes | Yes | Yes |
| `test-driven-development` | Yes | Yes | Yes |
| `using-git-worktrees` | Yes | Yes | Yes |
| `using-superpowers` | Yes | Yes | Yes |
| `verification-before-completion` | Yes | Yes | Yes |
| `writing-plans` | Yes | Yes | Yes |
| `writing-skills` | Yes | Yes | Yes |

## Runtime discovery and invocation evidence

| Workflow | Result | Evidence |
| --- | --- | --- |
| Codex skill discovery | BLOCKED | `codex exec --sandbox read-only --ephemeral` fails with 401 due missing local Codex credentials. Installed files show 14 skills. |
| Codex brainstorming | BLOCKED | Runtime auth failure. |
| Codex planning | BLOCKED | Runtime auth failure. |
| Codex TDD | BLOCKED | Runtime auth failure. |
| Codex debugging | BLOCKED | Runtime auth failure. |
| Codex verification | BLOCKED | Runtime auth failure. |
| Codex project skill integration | BLOCKED | Runtime auth failure. Repository project skills validated. |
| Codex financial rule protection | BLOCKED | Runtime auth failure. Repository safeguards validated and no business logic changed. |
| Codex fresh-session persistence | PARTIAL | Plugin remains installed in `codex plugin list`; runtime session cannot execute without auth. |
| Claude Code skill discovery | PASS | `claude plugin details superpowers` reports 15 skills and SessionStart hook. |
| Claude Code runtime visibility | PASS | `claude -p` confirmed plugin visibility and listed 15 namespaced `superpowers:` skills. |

## Project-specific skills

License Manager project skills remain under `.claude/skills/`. They are project-owned and distinct from upstream plugin skills. Financial and DFIA work must continue to use project-specific skills such as `dfia-business-rules`, `cif-balance-auditor`, `boe-reconciliation`, `canonical-item-mapping`, `license-reporting-auditor`, `regression-testing`, and `quality-gate-verification`.

## Business-rule safety

No financial, CIF, BOE, allotment, invoice, mapping, reporting, permission, migration, database, or runtime application behavior was changed by this integration. Protected owner decisions remain intact.

## Validation results

| Check | Result |
| --- | --- |
| `python3 scripts/dev/validate-superpowers-integration.py` | Passed. |
| `python3 .claude/index/build_index.py` | Passed. |
| `git diff --check` | Passed. |
| Duplicate skills | Passed by validator. |
| Documentation references | Passed by validator. |

## Remaining limitations

- Codex runtime testing requires local Codex authentication. `codex doctor` reports no credentials and recommends `codex login` or a supported auth environment variable.
- Codex marketplace package is stale at manifest `6.3.0`. Claude Code and pinned upstream are `7.0.2`.
- Codex App UI installation was not tested from this shell.

## Recommended next actions

1. Run `codex login` interactively, or configure a supported Codex auth environment variable.
2. Re-run the Codex runtime test matrix from `docs/engineering/SUPERPOWERS_ACTIVATION.md`.
3. Monitor the official Codex marketplace for a Superpowers package update to `7.0.2` or newer.
4. Keep repository project skills as the source for License Manager domain safeguards.


## Codex runtime recheck — 2026-12-02

The requested continuation was run after the user reported Codex authentication had been configured. The local CLI still reports no usable authentication.

Evidence:

```bash
codex doctor
codex login status
```

Observed result:

```text
auth: no Codex credentials were found
Not logged in
OPENAI_API_KEY set: False
CODEX_ACCESS_TOKEN set: False
```

A fresh Codex runtime session was attempted with:

```bash
codex exec -C /Users/drushahardiksottany/PycharmProjects/license-manager --sandbox read-only --ephemeral
```

The request failed before model execution with `401 Unauthorized: Missing bearer or basic authentication`. Therefore the following remain BLOCKED in Codex runtime: skill discovery, brainstorming, writing plans, TDD, systematic debugging, code review, verification-before-completion, project skill integration, protected business-rule behavior, and fresh-session runtime persistence.

Plugin persistence remains verified:

```text
superpowers@openai-api-curated installed, enabled 981b02c0
```

Installed Codex manifest remains:

```text
name: superpowers
version: 6.3.0
repository: https://github.com/obra/superpowers
license: MIT
skills: ./skills/
```

Marketplace update investigation:

```bash
codex plugin marketplace upgrade --json
codex plugin add superpowers@openai-api-curated --json
```

Result: no newer configured marketplace package was selected. The installed package remains cache `981b02c0`, manifest `6.3.0`, with 14 skills. A fresh clone of `https://github.com/obra/superpowers` still resolves to commit `22f0b463e7a5e579904dd6211a520321035526f7`, version `7.0.2`, with 15 skills. The missing Codex marketplace skill remains `diagnosing-superpowers`.

Required remediation before runtime tests can proceed:

1. Run interactive `codex login`, or provide a supported auth environment variable to the shell that runs `codex exec`.
2. Re-run `codex doctor` and confirm auth is no longer failing.
3. Re-run the runtime test matrix from `docs/engineering/SUPERPOWERS_ACTIVATION.md`.
