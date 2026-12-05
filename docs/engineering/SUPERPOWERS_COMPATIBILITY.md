# Superpowers compatibility

Upstream inspected at `obra/superpowers` commit `22f0b463e7a5e579904dd6211a520321035526f7`.

| Platform | Official installation | Discovery and invocation | Hook support | Subagents | Verification status | Limitations |
| --- | --- | --- | --- | --- | --- | --- |
| Claude Code | `/plugin install superpowers@claude-plugins-official` or marketplace `obra/superpowers-marketplace` then `/plugin install superpowers@superpowers-marketplace` | Plugin loads upstream `using-superpowers` and skills. Project skills live in `.claude/skills/` and are selected by description. | Yes, upstream SessionStart hooks plus project hooks in `.claude/settings.json`. | Project uses `.claude/agents/` and `/orchestrate`. | Repository reference verified; active plugin install not executed in this session. | Requires user to run Claude plugin commands in Claude Code. |
| OpenAI Codex App | Install `Superpowers` from official Codex plugin marketplace UI | Plugin supplies upstream skills. This repository also exposes tool-agnostic `AGENTS.md` and `.claude/skills/` as project reference. | Marketplace/plugin dependent. | Codex subagent support is environment-dependent. | Not installed from this shell. | Requires user action in Codex app. |
| Codex CLI | `/plugins`, search `superpowers`, install plugin | Plugin supplies upstream skills. Project skills are files for Codex to read when instructed by repo docs. | Plugin dependent. | Environment-dependent. | Not installed from this shell. | Requires interactive CLI plugin installation. |
| JetBrains AI Assistant / PyCharm | No official upstream Superpowers install path found in upstream README. | Use `AGENTS.md`, `CLAUDE.md`, and project `.claude/skills/` as documentation. PyCharm MCP tools can inspect project state. | No verified Superpowers hook support. | No verified Superpowers subagent support. | Documentation-only compatibility. | Do not claim active Superpowers integration for JetBrains. |
| Cursor | `/add-plugin superpowers` | Plugin marketplace supplies upstream skills. | Supported by upstream plugin. | Harness-dependent. | Documented, not installed here. | Requires Cursor agent plugin install. |
| Gemini, Qwen, Kimi, OpenCode, Pi, Hermes, Muse, Antigravity, Devin, Droid, Copilot CLI, Grok | See `.claude/reference/superpowers/README.md` for exact official commands. | Upstream plugin or extension provides skill discovery. | Varies by harness. | Varies by harness. | Documented only. | Requires each harness install and fresh-session verification. |

## Verification performed in this repository

- Pinned upstream reference files copied to `.claude/reference/superpowers/`.
- Project skill discovery verified by parsing `.claude/skills/*/SKILL.md`.
- Project custom skill invocation verified by loading representative `SKILL.md` files and validating required sections.

## Fresh-session acceptance test for active plugin installs

After installing the upstream plugin in a harness, start a new session and ask: `Let's make a react todo list`. A working upstream install should trigger `brainstorming` before implementation. Inside this repository, a License Manager task should also route to relevant project skills and safety rules from `CLAUDE.md`.


## Phase 2 live local status — 2026-12-02

- Claude Code CLI is available as `claude` version `2.1.330`. `claude plugin list` shows `superpowers` is not installed. `claude plugin marketplace list` shows `claude-plugins-official` is configured.
- Codex CLI is available as `codex-cli 0.172.0`. `codex plugin list` shows `superpowers@openai-api-curated` is available but not installed. The local marketplace cache reports Codex plugin version `6.3.0`.
- Codex App installation was not tested from this shell and remains a UI action.
- No user-level plugin installation was performed during this phase because that requires explicit approval.
- See `docs/engineering/SUPERPOWERS_ACTIVATION.md` for install commands, verification prompts, workflow routing, rollback notes, and outstanding approvals.


## Codex version discrepancy

The official upstream repository and pinned reference report Superpowers `7.0.2` at commit `22f0b463e7a5e579904dd6211a520321035526f7`. The local Codex curated marketplace cache reports `superpowers@openai-api-curated` version `6.3.0`, repository `https://github.com/obra/superpowers`, license `MIT`, and skills path `./skills/`. This confirms the package identity is official, while the Codex marketplace package is older than the pinned reference.

Treat Codex runtime activation as pending until either the user approves installing the official `6.3.0` marketplace package or the marketplace updates to match the pinned reference.


## Post-install compatibility results — 2026-12-02

| Environment | Installed package | Installed version | Discovery | Runtime invocation | Notes |
| --- | --- | --- | --- | --- | --- |
| Codex CLI | `superpowers@openai-api-curated` | package cache `981b02c0`, manifest `6.3.0` | Installed files and 14 skills verified | BLOCKED | `codex doctor` reports missing local credentials. `codex exec` fails with 401 before model execution. |
| Claude Code | `superpowers@claude-plugins-official` | `7.0.2` | 15 skills and SessionStart hook verified with `claude plugin details superpowers` | PASS | `claude -p` runtime check confirmed plugin visibility and namespaced `superpowers:` skills. |

Codex and Claude Code can coexist. Codex uses user-level plugin cache under `.codex/plugins/cache`; Claude Code uses user-scope plugin installation. Repository project skills remain under `.claude/skills/` and are not overwritten by either plugin.


## Codex runtime auth recheck — 2026-12-02

After the user reported Codex authentication was configured, `codex doctor` and `codex login status` still reported no usable local credentials. No `OPENAI_API_KEY` or `CODEX_ACCESS_TOKEN` was present in the shell environment. Codex runtime invocation remains blocked until auth is visible to the Codex CLI. Plugin installation persists and `superpowers@openai-api-curated` remains installed and enabled at cache `981b02c0`, manifest `6.3.0`.
