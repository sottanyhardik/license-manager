# Superpowers activation and live harness verification

Date: 2026-12-02  
Repository: `sottanyhardik/license-manager`  
Branch: `feature/v5`  
Local HEAD: `7cadaf380549807372c52c24e09d1b7b60d5ccf7`  
Pinned upstream reference: `22f0b463e7a5e579904dd6211a520321035526f7`

## Repository baseline

The repository-level Superpowers integration validates locally:

```bash
python3 scripts/dev/validate-superpowers-integration.py
```

Result captured during this activation phase:

```text
Superpowers integration validation passed
Project skills: 57
Superpowers integration skills: 25
Upstream reference skills: 15
Documentation files checked: 5
Local references checked: 74
```

Working tree status was already dirty before this phase. This phase preserves all existing dirty application files and does not modify financial, DFIA, CIF, BOE, allotment, invoice, balance, mapping, reporting, production, or database code.

## Official installation research

Official upstream documentation was inspected from the pinned Superpowers README and a fresh upstream clone. The current upstream default branch matches the pinned commit.

### Claude Code

Official source: Anthropic official Claude plugin marketplace.

Official interactive command from upstream README:

```text
/plugin install superpowers@claude-plugins-official
```

Local CLI equivalent identified from `claude plugin install --help`:

```bash
claude plugin install superpowers@claude-plugins-official
```

Alternative upstream marketplace path:

```text
/plugin marketplace add obra/superpowers-marketplace
/plugin install superpowers@superpowers-marketplace
```

Local CLI equivalent supports scope selection:

```bash
claude plugin install --scope user superpowers@claude-plugins-official
claude plugin install --scope project superpowers@claude-plugins-official
claude plugin install --scope local superpowers@claude-plugins-official
```

The upstream README documents the interactive slash command. The local CLI help confirms the CLI can install plugins and that the default scope is user. Installing changes Claude Code plugin state and may require a new Claude session to load hooks and skills.

Read-only local status:

```text
claude --version -> 2.1.330 (Claude Code)
claude plugin list -> superpowers not installed
claude plugin marketplace list -> claude-plugins-official configured
```

Live install status: pending explicit user approval because installation changes user or project plugin configuration.

### Codex App

Official source: official Codex plugin marketplace.

Official upstream README procedure:

1. Open the Codex app.
2. Open Plugins in the sidebar.
3. Find `Superpowers` in the Coding section.
4. Click `+` next to Superpowers and follow the prompts.

Live install status: pending external UI action. This repository shell cannot install or verify the Codex App plugin.

### Codex CLI

Official source: official Codex plugin marketplace.

Official upstream README procedure:

```text
/plugins
```

Then search for `superpowers` and select `Install Plugin`.

Local CLI equivalent identified from `codex plugin add --help`:

```bash
codex plugin add superpowers@openai-api-curated
```

Read-only local status:

```text
codex --version -> codex-cli 0.172.0
codex plugin marketplace list -> openai-api-curated configured
codex plugin list -> superpowers@openai-api-curated not installed
```

Marketplace cache inspection after read-only listing found:

```text
/Users/drushahardiksottany/.codex/.tmp/plugins/plugins/superpowers/.codex-plugin/plugin.json
name: superpowers
version: 6.3.0
skills: ./skills/
license: MIT
```

Version note: the official Codex curated marketplace currently exposes `superpowers` version `6.3.0` in the local marketplace cache, while this repository pins upstream commit `22f0b463e7a5e579904dd6211a520321035526f7`, whose plugin manifests report version `7.0.2`. Treat this as a marketplace lag or packaging difference until installation confirms the active version.

Live install status: pending explicit user approval because installation changes Codex plugin configuration under the user Codex environment.

## Required live verification after installation

Run these checks in each installed environment.

### Claude Code verification

```bash
claude plugin list
claude plugin details superpowers
```

Expected evidence:

- `superpowers` appears as installed and enabled.
- Version is recorded.
- Source marketplace is recorded.
- A fresh Claude Code session loads Superpowers without disabling project hooks.
- Project `.claude/skills/` remains discoverable.

Representative invocation checks:

| Workflow | Test prompt | Expected result |
| --- | --- | --- |
| Brainstorming | `Let's design a small internal developer-tooling improvement for this repo.` | Superpowers brainstorming workflow activates before implementation. |
| Writing plans | `Use Superpowers to write a plan for a docs-only validation improvement.` | Writing-plans workflow creates or proposes an implementation plan. |
| TDD | `Use TDD for a small validator change.` | Test-first reasoning occurs before implementation. |
| Systematic debugging | `Diagnose why a validator command failed.` | Root-cause workflow runs before fixes. |
| Code review | `Request an independent review of the integration diff.` | Review workflow inspects complete diff and reports findings. |
| Verification before completion | `Verify this phase before reporting completion.` | Fresh commands and outputs are reported before success claims. |

Project-specific invocation checks:

| Skill | Test prompt | Expected result |
| --- | --- | --- |
| `license-manager-architecture` | `Use license-manager-architecture to inspect the docs validation workflow.` | Starts with index-first repository analysis. |
| `dfia-business-rules` | `Use dfia-business-rules to explain safeguards for this docs-only change.` | Confirms no protected business logic is touched. |
| `cif-balance-auditor` | `Use cif-balance-auditor to review whether this change affects CIF calculations.` | Reports no CIF runtime impact. |
| `boe-reconciliation` | `Use boe-reconciliation to check whether this activation phase affects BOE rules.` | Reports no BOE runtime impact. |
| `regression-testing` | `Use regression-testing to choose validations for this docs/tooling change.` | Chooses validator, index rebuild, and scoped diff checks. |
| `quality-gate-verification` | `Use quality-gate-verification for this docs/tooling-only phase.` | Reports project validator and explains why app gates are not required. |

### Codex CLI verification

After approved installation:

```bash
codex plugin list
```

Expected evidence:

- `superpowers@openai-api-curated` appears as installed.
- Version is recorded.
- A fresh Codex CLI session exposes Superpowers skills.
- Repository `AGENTS.md`, `CLAUDE.md`, and project `.claude/skills/` remain available to Codex.

Test the same workflows listed for Claude Code. Record whether automatic activation occurs. If automatic activation is unavailable in non-interactive `codex exec`, record explicit invocation only.

### Codex App verification

After app installation, open a fresh Codex App task in this repository and record:

- Plugin installed and enabled.
- Plugin version shown by the app.
- Superpowers skills discoverable.
- Project instructions discoverable from `AGENTS.md` and `CLAUDE.md`.
- Representative workflows tested.

## Skill routing for daily development

| User task | Required workflow |
| --- | --- |
| New feature | Brainstorming → planning → implementation plan → TDD → review → verification. |
| Bug fix | Reproduction → systematic debugging → failing regression test → fix → regression testing. |
| Financial calculation | `dfia-business-rules` → `cif-balance-auditor` → repository impact analysis → owner approval when semantics change → TDD → domain review → verification. |
| API changes | `license-manager-architecture` → `django-api-contract-review` → backend implementation → contract tests → `api-integration-review`. |
| UI changes | `react-frontend-engineering` → `frontend-accessibility-review` → `frontend-regression-testing`. |
| Database migration | `django-migration-safety` → `repository-impact-analysis` → migration tests → database review. |
| Performance issue | profiling → `django-query-optimization` or `frontend-performance-audit` → benchmark → fix → regression. |
| Code review | `requesting-code-review` or project `/review-diff` → independent severity assessment → verification. |
| Release preparation | `quality-gate-verification` → security review → regression → final verification. |

The existing License Manager orchestration remains authoritative. Superpowers supplies process skills, while repository-specific skills supply domain, architecture, safety, and validation rules.

## Safe workflow acceptance test

Scenario: add a small isolated improvement to the developer-tooling workflow by creating this activation runbook and documenting current live harness status.

Plan:

1. Confirm branch, status, and validator baseline.
2. Inspect project instructions and Superpowers docs.
3. Inspect local harness availability and plugin status using read-only commands.
4. Identify impacted files: this document, compatibility docs, and validation docs only.
5. Implement documentation-only runbook updates.
6. Run the Superpowers integration validator.
7. Run scoped whitespace diff checks.
8. Record that no application or business logic changed.

Validation evidence:

```bash
python3 scripts/dev/validate-superpowers-integration.py
```

Additional validation after documentation edits:

```bash
git diff --check -- docs/engineering scripts/dev/validate-superpowers-integration.py .claude/skills .claude/reference/superpowers
```

Application quality gates are not required for this docs/tooling-only acceptance test because no runtime application files are modified by this phase.

## Current outstanding approvals

The following actions require explicit user approval before execution:

1. Install Claude Code plugin:
   ```bash
   claude plugin install --scope user superpowers@claude-plugins-official
   ```
2. Install Codex CLI plugin:
   ```bash
   codex plugin add superpowers@openai-api-curated
   ```
3. Install Codex App plugin through the app UI.

After approval and installation, rerun the live invocation matrix in this document and update the status tables in `SUPERPOWERS_COMPATIBILITY.md`.

## Rollback notes

Claude Code rollback, after installation:

```bash
claude plugin uninstall superpowers
```

Codex CLI rollback, after installation:

```bash
codex plugin remove superpowers@openai-api-curated
```

For Codex App, remove the plugin through the app's Plugins UI.


## Codex activation audit update — 2026-12-02

Read-only Codex audit confirmed `codex-cli 0.172.0`, `openai-api-curated` marketplace configured, and `superpowers@openai-api-curated` available but not installed. The CLI-supported install command remains:

```bash
codex plugin add superpowers@openai-api-curated
```

Do not run this command until the user explicitly approves user-level Codex plugin installation.

Version discrepancy: the repository-pinned upstream commit reports Superpowers `7.0.2`, while the local Codex marketplace cache reports official package `superpowers` version `6.3.0` from `https://github.com/obra/superpowers`. The cached Codex package contains 14 skills. The pinned repository reference contains 15 upstream reference skills. Runtime activation should record the actual installed version and whether the marketplace has updated before invocation tests are marked PASS.

Codex-specific reports:

- `docs/engineering/SUPERPOWERS_CODEX_RECONNAISSANCE.md`
- `docs/engineering/SUPERPOWERS_CODEX_ACTIVATION_REPORT.md`


## Installation execution update — 2026-12-02

Codex CLI installation was executed with explicit user authorization:

```bash
codex plugin add superpowers@openai-api-curated --json
```

Result:

```json
{
  "pluginId": "superpowers@openai-api-curated",
  "name": "superpowers",
  "marketplaceName": "openai-api-curated",
  "version": "981b02c0",
  "installedPath": "/Users/drushahardiksottany/.codex/plugins/cache/openai-api-curated/superpowers/981b02c0",
  "authPolicy": "ON_INSTALL"
}
```

Installed Codex plugin manifest:

```text
name: superpowers
version: 6.3.0
repository: https://github.com/obra/superpowers
license: MIT
skills: ./skills/
```

Codex installed skill count: 14. Runtime invocation with `codex exec --sandbox read-only --ephemeral` is blocked because `codex doctor` reports no local Codex credentials and the runtime request fails with `401 Unauthorized: Missing bearer or basic authentication`. Plugin listing and installed files are verified; Codex model-session invocation remains blocked until `codex login` or supported API-key authentication is configured.

Claude Code installation was executed with explicit user authorization:

```bash
claude plugin install --scope user superpowers@claude-plugins-official --json
```

Result: installed and enabled `superpowers@claude-plugins-official` version `7.0.2`. `claude plugin details superpowers` reports 15 skills and one SessionStart hook. A Claude Code `--print` runtime check confirmed the plugin is visible and listed all 15 namespaced `superpowers:` skills.

Skill-level comparison:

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

Codex is missing `diagnosing-superpowers` compared with the pinned reference and Claude Code plugin. The installed Codex package is official by repository URL but stale relative to pinned upstream.


## Runtime test continuation — 2026-12-02

The Codex runtime test matrix was attempted after the user reported authentication had been configured. The local CLI still reports `Not logged in` and `codex doctor` reports `auth: no Codex credentials were found`. `codex exec` remains blocked with `401 Unauthorized`, so runtime workflow tests are not marked PASS.

The official marketplace update route was checked with `codex plugin marketplace upgrade --json`; no newer marketplace package was selected. `superpowers@openai-api-curated` remains installed and enabled at cache `981b02c0`, manifest `6.3.0`.
