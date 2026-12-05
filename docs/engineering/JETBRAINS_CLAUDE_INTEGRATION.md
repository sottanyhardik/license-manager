# JetBrains PyCharm, Claude Code, Codex, and Superpowers integration

Date: 2026-12-02

Repository: `/Users/drushahardiksottany/PycharmProjects/license-manager`

Branch: `feature/v5`

## Status

PARTIALLY COMPLETE.

Decision update: JetBrains Codex is now the primary AI coding agent inside PyCharm. Claude Code remains installed as a secondary terminal agent with verified Superpowers support.

PyCharm is installed, the project is open as a PyCharm project, JetBrains MCP Server is enabled, Claude Code is installed and authenticated enough for non-interactive runtime checks, Claude Code Superpowers is installed and runtime-visible, and Claude Code already has a connected `pycharm` MCP server.

JetBrains Codex is selected in PyCharm as `acp.registry.codex-acp` with JetBrains AI auth. Codex runtime checks passed for repository access, `CLAUDE.md`, `AGENTS.md`, PyCharm MCP, Codex review mode, native Superpowers discovery, and explicit Superpowers skill invocation through `.agents/skills`. See `docs/engineering/JETBRAINS_CODEX_INTEGRATION.md`.

This integration made no application behavior changes.

## Environment audit

| Area | Observed state |
| --- | --- |
| macOS | macOS 26.7.3, arm64 |
| PyCharm | `/Applications/PyCharm.app`, version `2026.3.0.2`, build `PY-263.7307.351`, bundle id `com.jetbrains.pycharm` |
| Repository | PyCharm project detected with modules `license-manager`, `mds-client@1`, and `mds-client` |
| Git | Current branch `feature/v5`; working tree already dirty before this document was added |
| Python | Shell `python3` is Python 3.14.10 from mise |
| PyCharm Python interpreter | `backend/.venv/bin/python`, Python 3.14, venv, pip |
| Root `.venv` | Present but resolves to Python 3.9.6; PyCharm is using `backend/.venv` for `backend/manage.py` |
| Node.js | Node v24.22.3 from mise |
| npm | npm 11.19.1 |
| pnpm / yarn | Not installed on PATH |
| Claude Code | `/Users/drushahardiksottany/.local/bin/claude`, version `2.1.330` |
| Claude Code plugins | `superpowers@claude-plugins-official` `7.0.2` enabled; JetBrains-provisioned `air@air` enabled; `context-mode@context-mode` disabled |
| Codex CLI | `/Users/drushahardiksottany/.local/bin/codex`, version `0.173.0` |
| Codex Superpowers | Official package cache found at `openai-api-curated/superpowers/981b02c0`, manifest version `6.3.0` |
| PyCharm run configurations | `Run All`, `BACKEND`, `React: Vite dev`, `Celery: beat`, `Celery: worker` |
| PyCharm MCP Server | Enabled with consent granted in `mcpServer.xml`; Claude Code reports `pycharm` connected at `http://127.0.0.1:64462/stream` |
| JetBrains AI / ACP | PyCharm config lists registry ACP agents for Claude, Codex, GitHub Copilot, Junie, and OpenCode; Codex ACP is selected as the PyCharm code agent |

## Existing project instructions

Claude Code must treat `CLAUDE.md` as the source of truth. `AGENTS.md` points non-Claude agents back to `CLAUDE.md`.

Protected License Manager business decisions remain unchanged:

- Invoice quantity is authoritative when available.
- Matching BOE quantity is used when invoice quantity is missing or zero.
- Hidden BOEs continue consuming CIF in the Plan tab.
- Recording a BOE converts outstanding allotment reservation into BOE consumption.
- DEC-50 adjusts import-item CIF overutilisation against unused CIF entitlement of another import item.
- Approved graduated null-DFIA discrepancy thresholds remain in force.
- Hybrid stored calculations remain reconciled against canonical transactions.

Any future work touching CIF calculations, licence balance, BOE consumption, allotment reservation, invoice attribution, financial reconciliation, permissions, migrations, or existing API contracts must use the relevant project skills and regression gates from `CLAUDE.md` and `.claude/rules/business-rules.md`.

## JetBrains MCP Server

PyCharm MCP is already enabled in the IDE user configuration:

```text
McpServerSettings consent=GRANTED
enableMcpServer=true
enableBraveMode=true
```

Claude Code already has a user-scope MCP server:

```text
pycharm:
  Scope: User config
  Status: Connected
  Type: http
  URL: http://127.0.0.1:64462/stream
```

The project `.claude/settings.json` already allowlists PyCharm MCP tools such as diagnostics, modules, dependencies, run configurations, Git status, open files, symbol search, text search, regex search, and linting.

Verified PyCharm MCP tools:

| Tool | Result |
| --- | --- |
| `get_project_modules` | Returned project modules |
| `get_run_configurations` | Returned project run configurations |
| `git_status` | Returned branch and dirty worktree entries |
| `get_python_environment` | Returned `backend/.venv/bin/python` |
| `get_file_problems` | Analyzed `AGENTS.md` and returned no errors |

Do not hand-edit Claude MCP entries unless PyCharm's auto-configuration breaks. Prefer the JetBrains UI action for configuring clients so existing MCP servers are preserved.

## Claude Code in PyCharm

Use PyCharm's integrated terminal from the repository root:

```bash
cd /Users/drushahardiksottany/PycharmProjects/license-manager
claude
```

For a one-off non-interactive check:

```bash
claude -p "Do not edit files. Confirm the current repository instructions and available Superpowers skills."
```

Runtime verification on 2026-12-02 confirmed:

- `CLAUDE.md` was visible as project instructions.
- All 15 namespaced Superpowers skills were visible.
- PyCharm MCP tools were visible to Claude Code.
- `AGENTS.md` was not auto-loaded by Claude Code in the non-interactive check, which is expected for this repo because `CLAUDE.md` is the Claude source of truth. Non-Claude agents should read `AGENTS.md`.

## Superpowers

Claude Code has the official plugin installed:

```text
superpowers@claude-plugins-official
version 7.0.2
skills 15
hook SessionStart
```

Runtime-visible skill names:

- `superpowers:brainstorming`
- `superpowers:writing-plans`
- `superpowers:executing-plans`
- `superpowers:test-driven-development`
- `superpowers:systematic-debugging`
- `superpowers:requesting-code-review`
- `superpowers:receiving-code-review`
- `superpowers:verification-before-completion`
- `superpowers:using-superpowers`
- `superpowers:diagnosing-superpowers`
- `superpowers:dispatching-parallel-agents`
- `superpowers:finishing-a-development-branch`
- `superpowers:subagent-driven-development`
- `superpowers:using-git-worktrees`
- `superpowers:writing-skills`

Use Claude Code CLI for workflows that depend on Superpowers. JetBrains Claude Agent and ACP agents are separate runtimes and were not verified to load the Claude Code Superpowers plugin.

## Agent selection

| Agent environment | Use for | Superpowers status |
| --- | --- | --- |
| JetBrains Codex ACP in PyCharm | Primary AI coding agent in PyCharm, IDE-native agent work, PyCharm MCP-backed context, Codex review mode | Verified with native `.agents/skills` symlinks to upstream Superpowers `7.0.2` |
| Claude Code CLI in PyCharm terminal | Secondary autonomous agent and fallback for Claude-specific plugin behavior | Verified with `superpowers@claude-plugins-official` `7.0.2` |
| JetBrains Claude Agent | IDE-native agent work through JetBrains AI Assistant | Separate integration; Superpowers plugin access not verified |
| Claude Code through JetBrains ACP | Reusing external Claude CLI where supported by JetBrains ACP | Separate bridge; verify skill discovery in that agent before relying on Superpowers |
| Codex CLI | Runtime verification surface for Codex auth, repo access, PyCharm MCP, skills, and review mode | Auth works with default model; Superpowers invocation works with bare `$skill-name` syntax |
| JetBrains AI Assistant inline features | Inline completion, explanations, local IDE assistance | Use as IDE assistance; do not treat as proof of Claude Code Superpowers availability |

Do not enable multiple autonomous agents for the same task unless there is a specific reason. For protected License Manager workflows, prefer one primary agent path: JetBrains Codex in PyCharm. Switch to Claude Code when a task requires verified Superpowers invocation.

## Daily workflow

1. Open `/Users/drushahardiksottany/PycharmProjects/license-manager` in PyCharm.
2. Confirm the Git branch is `feature/v5` and inspect the PyCharm Git tool window before starting work.
3. Use JetBrains Codex from the PyCharm AI Assistant agent interface as the primary coding agent.
4. Ask Codex to read `CLAUDE.md`, `AGENTS.md`, `.claude/rules/business-rules.md`, and any relevant project skill before changing code.
5. Use PyCharm navigation, inspections, debugger, run configurations, and MCP-backed context while Codex handles the coding workflow.
6. For protected business areas, load the relevant project skill from `.claude/skills/` before implementation.
7. Use Codex Superpowers with bare skill names such as `$brainstorming`, `$writing-plans`, `$test-driven-development`, `$systematic-debugging`, `$requesting-code-review`, and `$verification-before-completion`.
8. Run targeted tests first, then the relevant `scripts/dev/quality-gate.sh` area when required.
9. Ask Codex for a diff review before completion, or use `codex exec review --uncommitted --skip-git-repo-check` as a read-only review smoke path.
10. Report exact commands, exit status, pass and fail counts, skipped checks, and unverified areas.

## Reviewing edits in PyCharm

Use PyCharm's Commit or Git tool window to review local changes before accepting work. The JetBrains MCP `git_status` tool can report the same dirty state to Claude, but the human review surface should remain PyCharm's diff UI.

For a docs-only integration change, useful checks are:

```bash
python3 scripts/dev/validate-superpowers-integration.py
python3 .claude/index/build_index.py
git diff --check -- docs/engineering/JETBRAINS_CLAUDE_INTEGRATION.md
```

Application gates are required when application code changes. This integration document alone does not require backend or frontend gates.

## Manual PyCharm steps

These require IDE interaction:

1. Open Settings, Tools, MCP Server, and confirm the server is enabled only for trusted local clients.
2. Use the JetBrains client auto-configuration action for Claude Code if the `pycharm` MCP server disappears from `claude mcp list`.
3. Open Settings, Plugins, and confirm JetBrains AI Assistant or AI Assistant plugin status if IDE-native AI features are desired.
4. Open the AI Assistant tool window and confirm whether Claude Agent, Claude Code ACP, Codex ACP, GitHub Copilot, or Junie are enabled. Verify skill discovery inside each agent before relying on it for Superpowers workflows.
5. Do not start a paid JetBrains AI subscription, activate trials, or enable duplicate autonomous agents unless the owner explicitly chooses that setup.

## Troubleshooting

| Symptom | Check | Fix |
| --- | --- | --- |
| Claude cannot see PyCharm tools | `claude mcp list` | Re-enable MCP Server in PyCharm and run JetBrains client auto-configuration for Claude Code |
| `pycharm` MCP disconnected | PyCharm may be closed or server port changed | Open the project in PyCharm, confirm MCP Server is enabled, then rerun `claude mcp list` |
| Claude Code does not show Superpowers | `claude plugin list` and `claude plugin details superpowers` | Install or enable `superpowers@claude-plugins-official`; restart the Claude session |
| Claude Code auth fails | `claude -p "ping"` | Run `claude login` interactively without printing tokens |
| Codex auth fails | `codex login status` or `codex doctor` | Run `codex login` interactively or configure a supported auth environment variable |
| PyCharm uses the wrong Python | PyCharm MCP `get_python_environment` for `backend/manage.py` | Set the interpreter to `backend/.venv/bin/python` in PyCharm project settings |
| Duplicate AI agents produce conflicting edits | Check PyCharm ACP and Claude Code sessions | Use JetBrains Codex as the primary PyCharm agent and keep Claude Code for verified Superpowers workflows |
| Business-rule work is requested | Read `.claude/rules/business-rules.md` and relevant project skills | Run characterization tests, domain review, and quality gates before completion |

## Verification log

| Command or tool | Result |
| --- | --- |
| `sw_vers && uname -m` | macOS 26.7.3, arm64 |
| `defaults read /Applications/PyCharm.app/Contents/Info ...` | PyCharm `2026.3.0.2`, build `PY-263.7307.351` |
| `claude --version` | `2.1.330 (Claude Code)` |
| `claude plugin details superpowers` | `7.0.2`, 15 skills, enabled |
| `claude mcp list` | `pycharm` connected |
| `claude mcp get pycharm` | User-scope HTTP server at `http://127.0.0.1:64462/stream` |
| `claude -p ...` | Fresh non-editing session saw `CLAUDE.md`, 15 `superpowers:` skills, and PyCharm MCP tool namespace |
| PyCharm MCP `get_project_modules` | Returned `license-manager`, `mds-client@1`, `mds-client` |
| PyCharm MCP `get_run_configurations` | Returned `Run All`, `BACKEND`, `React: Vite dev`, `Celery: beat`, `Celery: worker` |
| PyCharm MCP `git_status` | Confirmed `feature/v5`, dirty worktree preserved |
| PyCharm MCP `get_python_environment` | Confirmed `backend/.venv/bin/python`, Python 3.14 |
| PyCharm MCP `get_file_problems` | `AGENTS.md` returned no errors |
| `codex --version` | `codex-cli 0.173.0` |
| Codex plugin cache inspection | Official `superpowers` package cache `981b02c0`, manifest `6.3.0` |
| PyCharm ACP config inspection | `acp.registry.codex-acp` selected as the PyCharm code agent with JetBrains AI auth |
| `codex exec -C ... --sandbox read-only ...` | Confirmed Codex can read `CLAUDE.md`, `AGENTS.md`, and the repository |
| Codex PyCharm MCP runtime probe | Confirmed Codex can call PyCharm MCP modules and Git status tools |
| Codex native skills discovery | Confirmed 15 Superpowers `7.0.2` skills under `.agents/skills` |
| Codex Superpowers workflow probe | Confirmed `$brainstorming`, `$writing-plans`, `$executing-plans`, `$test-driven-development`, `$systematic-debugging`, `$requesting-code-review`, and `$verification-before-completion` load their upstream `SKILL.md` instructions |
| `codex exec review --uncommitted --skip-git-repo-check` | Confirmed Codex review mode can inspect the repository diff |

## Unverified items

- JetBrains AI Assistant subscription details were not printed or inspected beyond local ACP auth configuration.
- JetBrains Claude Agent and Claude Code ACP were not proven to load Claude Code Superpowers skills.
- No temporary application-code change was made because the repository already had substantial unrelated dirty changes and this task does not require application behavior changes.

