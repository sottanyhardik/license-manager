# JetBrains Codex integration

Date: 2026-12-02

Repository: `/Users/drushahardiksottany/PycharmProjects/license-manager`

Branch: `feature/v5`

## Status

COMPLETE for native Codex Superpowers skill discovery and explicit invocation.

JetBrains Codex is configured as the primary AI coding agent inside PyCharm. Claude Code remains installed as a secondary agent.

Runtime checks passed for JetBrains/PyCharm Codex access to the repository, project instructions, authentication, PyCharm MCP capabilities, Codex review mode, native Superpowers skill discovery, and explicit Superpowers skill invocation.

The installed Codex marketplace package remains `superpowers@openai-api-curated` version `6.3.0`. The active skills exposed to Codex for this repository are the repository-pinned upstream Superpowers `7.0.2` snapshot under `.claude/reference/superpowers/skills`, made discoverable through Codex's native `.agents/skills` mechanism.

## Installed JetBrains Codex integration

PyCharm user settings show Codex ACP selected as the IDE code agent:

```text
agent_id = acp.registry.codex-acp
chat_mode = AGENT
```

PyCharm ACP auth settings show:

```text
acp.registry.codex-acp = JETBRAINS_AI
```

Codex ACP capability discovery reports support for:

- agent file change reports
- async tasks
- Codex hooks
- custom instructions
- diff patch
- native subagent sessions
- plan content deltas
- raw input rendering
- recommended values
- session archive and index
- session rename
- session worktrees

Codex ACP configuration currently records:

```text
mode = agent-full-access
model = gpt-5.5
```

Review this setting inside PyCharm before using Codex on protected License Manager work. This repository still forbids push, merge, deploy, production database access, destructive data operations, secret exposure, and unapproved business-rule changes.

## Authentication

JetBrains Codex authentication is configured through JetBrains AI in PyCharm. This is separate from Codex CLI authentication.

Codex CLI also has local authentication material in `~/.codex/auth.json`. The audit only inspected key names and presence, never token values:

```text
auth.json exists
auth_mode present
tokens present
OPENAI_API_KEY null
```

The default Codex CLI runtime successfully started with model `gpt-6-luna`, which confirms CLI auth is usable from this shell. A forced `gpt-5.1-codex-mini` run failed because that model is unsupported for the current ChatGPT account, so runtime tests use the configured default model.

## Repository access

Codex runtime verification passed with read-only `codex exec`:

```bash
codex exec -C /Users/drushahardiksottany/PycharmProjects/license-manager --sandbox read-only --skip-git-repo-check -- "Return JSON only ..."
```

Observed result:

```json
{
  "cwd": "/Users/drushahardiksottany/PycharmProjects/license-manager",
  "claude_md_seen": true,
  "agents_md_seen": true,
  "superpowers_skills_seen": "Repository reference skills are visible under .claude/reference/superpowers/skills; Superpowers is not listed in the active skill catalog.",
  "pycharm_mcp_seen": true
}
```

This confirms Codex can access the License Manager repository and read both `CLAUDE.md` and `AGENTS.md`.

## PyCharm MCP

Codex CLI config includes the PyCharm MCP server:

```toml
[mcp_servers.pycharm]
url = "http://127.0.0.1:64462/stream"
```

`codex mcp list` reports:

```text
pycharm  http://127.0.0.1:64462/stream  enabled  Unsupported
```

The `Unsupported` auth label did not prevent runtime MCP usage. A read-only Codex runtime successfully invoked PyCharm MCP tools:

```json
{
  "pycharm_mcp_runtime": "available",
  "repo_access": true,
  "evidence": {
    "project_modules": [
      {"name": "license-manager", "type": "PYTHON_MODULE"},
      {"name": "mds-client@1"},
      {"name": "mds-client", "type": "PYTHON_MODULE"}
    ],
    "git_status": {
      "branch": "feature/v5",
      "clean": false,
      "changed": 81,
      "unstaged": 11,
      "untracked": 70,
      "staged": 0,
      "conflicted": 0
    },
    "files_edited": false
  }
}
```

## Superpowers status

Codex config enables the official package:

```toml
[plugins."superpowers@openai-api-curated"]
enabled = true
```

Installed plugin metadata:

```text
name: superpowers
version: 6.3.0
repository: https://github.com/obra/superpowers
license: MIT
skills: ./skills/
```

Installed Codex marketplace skills on disk:

- `brainstorming`
- `dispatching-parallel-agents`
- `executing-plans`
- `finishing-a-development-branch`
- `receiving-code-review`
- `requesting-code-review`
- `subagent-driven-development`
- `systematic-debugging`
- `test-driven-development`
- `using-git-worktrees`
- `using-superpowers`
- `verification-before-completion`
- `writing-plans`
- `writing-skills`

The installed package is official by repository identity, but it contains 14 skills and is older than the pinned upstream `7.0.2` snapshot. The repository-pinned snapshot contains 15 skills, including `diagnosing-superpowers`.

## Native Codex discovery

Codex's native Agent Skills discovery loads project skills from `.agents/skills`. This repository exposes the pinned upstream Superpowers `7.0.2` skill directories through symlinks:

```text
.agents/skills/brainstorming -> ../../.claude/reference/superpowers/skills/brainstorming
.agents/skills/diagnosing-superpowers -> ../../.claude/reference/superpowers/skills/diagnosing-superpowers
.agents/skills/dispatching-parallel-agents -> ../../.claude/reference/superpowers/skills/dispatching-parallel-agents
.agents/skills/executing-plans -> ../../.claude/reference/superpowers/skills/executing-plans
.agents/skills/finishing-a-development-branch -> ../../.claude/reference/superpowers/skills/finishing-a-development-branch
.agents/skills/receiving-code-review -> ../../.claude/reference/superpowers/skills/receiving-code-review
.agents/skills/requesting-code-review -> ../../.claude/reference/superpowers/skills/requesting-code-review
.agents/skills/subagent-driven-development -> ../../.claude/reference/superpowers/skills/subagent-driven-development
.agents/skills/systematic-debugging -> ../../.claude/reference/superpowers/skills/systematic-debugging
.agents/skills/test-driven-development -> ../../.claude/reference/superpowers/skills/test-driven-development
.agents/skills/using-git-worktrees -> ../../.claude/reference/superpowers/skills/using-git-worktrees
.agents/skills/using-superpowers -> ../../.claude/reference/superpowers/skills/using-superpowers
.agents/skills/verification-before-completion -> ../../.claude/reference/superpowers/skills/verification-before-completion
.agents/skills/writing-plans -> ../../.claude/reference/superpowers/skills/writing-plans
.agents/skills/writing-skills -> ../../.claude/reference/superpowers/skills/writing-skills
```

This avoids duplicating skill content and preserves upstream supporting resources, scripts, references, and provenance. To synchronize, update `.claude/reference/superpowers/` to the approved upstream snapshot, then verify the symlinks still resolve with:

```bash
find -L .agents/skills -maxdepth 2 -name SKILL.md | sort
```

## Invocation syntax

Use bare Codex skill names:

```text
$brainstorming
$writing-plans
$executing-plans
$test-driven-development
$systematic-debugging
$requesting-code-review
$verification-before-completion
```

Do not use the Claude Code namespaced form `superpowers:<skill>` in Codex unless a future Codex runtime explicitly advertises that namespace.

## Runtime invocation results

Discovery test result:

```json
{
  "discovered_superpowers_skills": [
    "brainstorming",
    "diagnosing-superpowers",
    "dispatching-parallel-agents",
    "executing-plans",
    "finishing-a-development-branch",
    "receiving-code-review",
    "requesting-code-review",
    "subagent-driven-development",
    "systematic-debugging",
    "test-driven-development",
    "using-git-worktrees",
    "using-superpowers",
    "verification-before-completion",
    "writing-plans",
    "writing-skills"
  ],
  "skill_location": "/Users/drushahardiksottany/PycharmProjects/license-manager/.agents/skills",
  "symlink_followed": true
}
```

Explicit invocation tests:

| Skill | Result | Evidence |
| --- | --- | --- |
| `$brainstorming` | PASS | Loaded the hard gate requiring approaches, design doc, approval, then `writing-plans` |
| `$writing-plans` | PASS | Loaded plan location `docs/superpowers/plans/YYYY-MM-DD-<feature-name>.md` |
| `$executing-plans` | PASS | Loaded inline execution rule and required TDD before Task 1 |
| `$test-driven-development` | PASS | Loaded RED-GREEN-REFACTOR and "NO PRODUCTION CODE WITHOUT A FAILING TEST FIRST" |
| `$systematic-debugging` | PASS | Loaded four debugging phases and root-cause-first rule |
| `$requesting-code-review` | PASS | Loaded reviewer dispatch inputs, including description, requirements, base SHA, and head SHA |
| `$verification-before-completion` | PASS | Loaded "NO COMPLETION CLAIMS WITHOUT FRESH VERIFICATION EVIDENCE" gate |

## Workflow tests

| Workflow | Codex runtime result | Evidence |
| --- | --- | --- |
| Repository access | PASS | `codex exec` read repository root and files |
| `CLAUDE.md` | PASS | Runtime reported `claude_md_seen: true` |
| `AGENTS.md` | PASS | Runtime reported `agents_md_seen: true` |
| PyCharm MCP | PASS | Runtime invoked `pycharm/get_project_modules` and `pycharm/git_status` |
| Brainstorming | PASS | `$brainstorming` loaded the upstream `SKILL.md` instructions |
| Planning | PASS | `$writing-plans` loaded the upstream `SKILL.md` instructions |
| Executing plans | PASS | `$executing-plans` loaded the upstream `SKILL.md` instructions |
| TDD | PASS | `$test-driven-development` loaded the upstream `SKILL.md` instructions |
| Debugging | PASS | `$systematic-debugging` loaded the upstream `SKILL.md` instructions |
| Superpowers code review | PASS | `$requesting-code-review` loaded the upstream `SKILL.md` instructions |
| Verification | PASS | `$verification-before-completion` loaded the upstream `SKILL.md` instructions |
| Codex review mode | PASS | `codex exec review --uncommitted --skip-git-repo-check` inspected the current diff and returned a review result |

The code-review smoke test inspected the full uncommitted diff, including unrelated application changes already present in the worktree. It found no definite actionable bug. Treat that as a capability check, not as approval of the unrelated dirty application changes.

## Primary daily workflow

1. Open License Manager in PyCharm.
2. Confirm PyCharm AI Assistant uses Codex ACP as the selected agent.
3. Keep the Git tool window visible and review all proposed edits through PyCharm diffs.
4. For a new task, ask JetBrains Codex to use the appropriate Superpowers workflow through `.agents/skills`, then read `CLAUDE.md`, `AGENTS.md`, `.claude/rules/business-rules.md`, and the relevant project `.claude/skills/` files before touching code.
5. Use PyCharm MCP-backed context where Codex supports it, including modules, Git status, inspections, symbols, and run configurations.
6. For protected business areas, require the relevant project skill and owner-decision documents before implementation.
7. Run focused tests first, then the relevant `scripts/dev/quality-gate.sh` target when required.
8. Use Codex review mode or PyCharm diff review before completion.
9. Report exact commands, exit status, pass and fail counts, skipped checks, and unverified areas.
10. Use Claude Code as the secondary agent when a task requires Claude-specific plugin behavior or when Codex ACP is unavailable.

## Claude Code secondary role

Claude Code remains installed:

```text
claude 2.1.330
superpowers@claude-plugins-official 7.0.2
```

Claude Code still has verified Superpowers skill visibility and a connected `pycharm` MCP server. Use it when the task specifically depends on confirmed Superpowers behavior.

## Safeguards

This integration task must not change financial application behavior. Future tasks must preserve:

- invoice quantity as authoritative when available
- matching BOE quantity fallback when invoice quantity is missing or zero
- hidden BOEs consuming CIF in Plan tab
- BOE-recorded allotment reservation conversion
- DEC-50 item CIF overutilisation adjustment
- approved graduated null-DFIA thresholds
- hybrid stored calculations reconciled against canonical transactions

Any change involving CIF calculations, licence balance, BOE consumption, allotment reservation, invoice attribution, financial reconciliation, permissions, migrations, or existing API contracts requires domain review and appropriate regression testing.

## Troubleshooting

| Symptom | Check | Action |
| --- | --- | --- |
| JetBrains Codex is not selected | PyCharm AI settings and `llm.for.code.xml` | Select Codex ACP in PyCharm |
| Codex cannot access the repo | Run `codex exec -C <repo> --sandbox read-only ...` | Confirm repository path and PyCharm project |
| Codex cannot use PyCharm MCP | `codex mcp list` and a runtime MCP probe | Re-enable PyCharm MCP Server and restart the agent session |
| Superpowers workflows do not invoke | Ask Codex to run `/skills` or invoke `$brainstorming` | Verify `.agents/skills/*` symlinks resolve to `.claude/reference/superpowers/skills/*` |
| Codex model fails | Avoid forcing unsupported models | Use the configured default model |
| Protected domain work is requested | Read business rules and relevant skills | Run characterization tests, domain review, and quality gates |

