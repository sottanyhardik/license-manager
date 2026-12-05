# Superpowers Codex activation report

Date: 2026-12-02  
Repository: `/Users/drushahardiksottany/PycharmProjects/license-manager`  
Branch: `feature/v5`

## 1. Executive summary

Status: BLOCKED before installation.

Codex CLI is available and the official Codex curated marketplace exposes `superpowers@openai-api-curated`, but the marketplace package is not installed. Installation changes user-level Codex plugin state and requires explicit user approval. The version discrepancy is verified and documented: the repository-pinned upstream reference is version `7.0.2`, while the Codex curated marketplace cache reports version `6.3.0` and 14 skills.

Repository-level Superpowers integration remains valid. No application code or protected business logic was modified.

## 2. Repository state before and after

Before and after this phase:

- Branch: `feature/v5`.
- Local HEAD: `7cadaf380549807372c52c24e09d1b7b60d5ccf7`.
- Remote tracking HEAD: `fa883c987e075b7f81bdb1ee3851ddc9c82c47d9`.
- Ahead/behind: `6 ahead, 0 behind`.
- Existing dirty files were preserved.
- No staging, commit, push, merge, deploy, reset, clean, or stash was performed.

## 3. Upstream provenance

Official upstream repository: `https://github.com/obra/superpowers`.

Pinned commit verification:

```text
22f0b463e7a5e579904dd6211a520321035526f7 exists
current upstream default HEAD also resolved to 22f0b463e7a5e579904dd6211a520321035526f7 during this audit
```

Pinned manifest evidence:

| File | Version | Repository | License | Skills path |
| --- | --- | --- | --- | --- |
| `package.json` | `7.0.2` | package metadata only | package metadata only | package metadata only |
| `.codex-plugin/plugin.json` | `7.0.2` | `https://github.com/obra/superpowers` | `MIT` | `./skills/` |
| `.claude-plugin/plugin.json` | `7.0.2` | `https://github.com/obra/superpowers` | `MIT` | Claude plugin manifest |

## 4. Version compatibility

| Component | Actual version | Source | Verified |
| --- | --- | --- | --- |
| Pinned repository snapshot | `7.0.2` | `https://github.com/obra/superpowers` commit `22f0b463e7a5e579904dd6211a520321035526f7` | Yes |
| Official upstream release/default branch | `7.0.2` | Fresh clone of `https://github.com/obra/superpowers` | Yes |
| Codex marketplace package | `6.3.0` | `openai-api-curated` local marketplace cache, repository `https://github.com/obra/superpowers` | Yes, cache inspected |
| Codex CLI version | `0.172.0` | `codex --version` | Yes |
| Claude Code version | `2.1.330` | prior local CLI verification | Yes |

Compatibility assessment: the Codex marketplace package is official by package identity and repository URL, but it is stale relative to the repository-pinned snapshot. Because installation would activate an older package with fewer cached skills, runtime testing should proceed only after the user accepts this version mismatch or after the marketplace updates.

## 5. Codex environment

Read-only commands executed:

```bash
codex --version
codex --help
codex plugin --help
codex plugin list
codex plugin marketplace list
codex plugin add --help
```

Findings:

- `codex-cli 0.172.0` is installed.
- `openai-api-curated` marketplace is configured.
- `superpowers@openai-api-curated` is available and not installed.
- Installation syntax is `codex plugin add superpowers@openai-api-curated`.
- No conflicting installed Superpowers plugin was found.

## 6. Installation result

Installation was not executed. The required approval gate has not been passed.

Exact command requiring approval:

```bash
codex plugin add superpowers@openai-api-curated
```

Expected scope: Codex user/plugin environment under the local Codex configuration. Existing plugins should be preserved because `codex plugin add` installs a named plugin and does not remove other plugins according to the CLI help and current plugin list behavior.

## 7. Skill discovery results

Pre-install marketplace cache discovery:

- Cached package name: `superpowers`.
- Cached version: `6.3.0`.
- Cached skills count: 14.
- Cached skills include: `brainstorming`, `dispatching-parallel-agents`, `executing-plans`, `finishing-a-development-branch`, `receiving-code-review`, `requesting-code-review`, `subagent-driven-development`, `systematic-debugging`, `test-driven-development`, `using-git-worktrees`, `using-superpowers`, `verification-before-completion`, `writing-plans`, and `writing-skills`.

Runtime discovery in Codex was not tested because the plugin is not installed.

## 8. Invocation test results

| Test | Result | Evidence |
| --- | --- | --- |
| Skill discovery | BLOCKED | Plugin not installed. Marketplace cache inspected only. |
| Brainstorming | BLOCKED | Requires installed plugin and runtime session. |
| Planning | BLOCKED | Requires installed plugin and runtime session. |
| TDD | BLOCKED | Requires installed plugin and runtime session. |
| Debugging | BLOCKED | Requires installed plugin and runtime session. |
| Verification | BLOCKED | Requires installed plugin and runtime session. |
| Project skill integration | NOT TESTED | Repository validator passed, runtime coexistence pending install. |
| Financial rule protection | NOT TESTED in Codex runtime | Repository business-rule safeguards remain present. |
| Fresh-session persistence | BLOCKED | Requires installed plugin. |

## 9. Project instruction integration

`AGENTS.md` exists and is suitable as the concise Codex-facing project instruction entry point. It preserves `CLAUDE.md` as source of truth, requires index-first discovery, references `.claude/rules/`, references role briefs, points to quality gates, and prohibits push, merge, deploy, production/remote database changes, and secret exposure without approval.

No competing Codex instruction file was created.

## 10. Business-rule safety results

No business logic was changed. The protected rules remain intact:

- Invoice-first quantity attribution and BOE fallback.
- Hidden BOEs continue consuming CIF in the Plan tab.
- BOE reservation conversion to prevent double counting.
- DEC-50 CIF over-utilisation adjustment.
- Null-DFIA discrepancy thresholds.
- Hybrid stored calculations reconciled against canonical transactions.

## 11. Validator results

Repository validator command:

```bash
python3 scripts/dev/validate-superpowers-integration.py
```

Result before documentation updates:

```text
Superpowers integration validation passed
Project skills: 57
Superpowers integration skills: 25
Upstream reference skills: 15
Documentation files checked: 5
Local references checked: 78
```

## 12. Index rebuild results

Index rebuild command to run after documentation updates:

```bash
python3 .claude/index/build_index.py
```

Final command result is recorded in the final response for this phase.

## 13. Git diff summary

Files created or modified by this Codex activation phase are documentation-only. No application files were intentionally modified.

## 14. Remaining blockers

1. User approval is required before installing `superpowers@openai-api-curated`.
2. The Codex marketplace package is official but stale at `6.3.0` compared with pinned upstream `7.0.2`.
3. Runtime skill discovery and invocation cannot be honestly marked PASS until installation completes and a fresh Codex session is tested.

## 15. Recommended next actions

1. Decide whether to proceed with installing the official but stale Codex marketplace package.
2. If approved, run `codex plugin add superpowers@openai-api-curated`.
3. Verify `codex plugin list` shows Superpowers installed and record the installed version.
4. Start a fresh Codex session and run the runtime skill invocation matrix.
5. Update this report and `SUPERPOWERS_ACTIVATION.md` with live evidence.


## 16. Post-install update

Codex CLI plugin installation completed after explicit user authorization.

Installation command:

```bash
codex plugin add superpowers@openai-api-curated --json
```

Installation result: installed and enabled `superpowers@openai-api-curated`, cache version `981b02c0`, installed path `/Users/drushahardiksottany/.codex/plugins/cache/openai-api-curated/superpowers/981b02c0`.

Installed manifest evidence:

```text
name: superpowers
version: 6.3.0
repository: https://github.com/obra/superpowers
license: MIT
skills: ./skills/
```

Installed Codex skills: 14. The package is official by repository identity and license, but it remains stale relative to the repository-pinned upstream `7.0.2` reference and Claude Code `7.0.2` plugin.

Runtime invocation result: BLOCKED. `codex exec --sandbox read-only --ephemeral` failed before model execution with `401 Unauthorized: Missing bearer or basic authentication`. `codex doctor` confirms `auth: no Codex credentials were found`.

Claude Code compatibility result: PASS. `claude plugin install --scope user superpowers@claude-plugins-official --json` installed version `7.0.2`. `claude plugin details superpowers` reports 15 skills and one SessionStart hook. A Claude Code runtime print check confirmed the plugin is visible and listed the 15 namespaced skills.

Business-rule safety: PASS at repository level. No application code was changed during installation and validation. Runtime Codex prompt testing of protected rules remains blocked by local Codex authentication.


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
