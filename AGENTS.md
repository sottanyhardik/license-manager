# AGENTS.md — License Manager (tool-agnostic agent instructions)

This file is for non-Claude coding agents (Codex, Cursor, etc.). **`CLAUDE.md` is the source of
truth.** Read it first; everything below just points into it. The previous version referenced a
non-existent `.Codex/` directory. Backup: `.claude/backups/2026-11-15-pre-ecc/AGENTS.md`.

- **Index first:** `grep -i "Name" .claude/index/symbols.tsv`, `grep '^path' .claude/index/dependents.tsv`,
  sections of `.claude/index/CODE_MAP.md`. Rebuild: `python3 .claude/index/build_index.py`.
- **Rules:** `.claude/rules/*.md`. Business-rule protection is in `business-rules.md`, safety boundaries in
  `safety.md`. The vendored ECC rules in `.claude/reference/ecc/` have lower precedence.
- **Role briefs:** `.claude/agents/*.md` (roster: `.claude/agents/README.md`).
- **Quality gates (mirror CI `.github/workflows/ci.yml`):** `sh scripts/dev/quality-gate.sh [frontend|backend|mds|mds-client|all]`.
- **Never:** push, merge, deploy, touch production/remote databases, or expose secrets without explicit human approval.
- **Docs generation mode:** `.claude/rules/documentation-mode.md`.


## Codex + Superpowers

- **Primary PyCharm agent:** JetBrains Codex (`acp.registry.codex-acp`) is the primary AI coding agent inside PyCharm. Claude Code remains installed as a secondary terminal agent.
- Official Codex plugin: `superpowers@openai-api-curated`. Project docs track installation and verification in `docs/engineering/SUPERPOWERS_CODEX_ACTIVATION_REPORT.md`.
- Native Codex discovery: official Superpowers 7.0.2 skills are exposed through `.agents/skills/*` symlinks to `.claude/reference/superpowers/skills/*`. Use bare Codex skill names such as `$brainstorming`, `$writing-plans`, `$test-driven-development`, `$systematic-debugging`, `$requesting-code-review`, and `$verification-before-completion`.
- Superpowers provides generic process skills. License Manager domain rules remain in `CLAUDE.md`, `.claude/rules/business-rules.md`, and project `.claude/skills/`.
- For financial, CIF, BOE, allotment, invoice, mapping, reporting, permission, or migration work, use the relevant project skill and owner-decision docs before applying generic Superpowers workflows.
- Evidence before completion: report exact commands, exit status, pass/fail counts when available, skipped checks, and unverified areas.
