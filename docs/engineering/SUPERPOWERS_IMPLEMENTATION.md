# Superpowers implementation

## What was installed

A pinned upstream reference snapshot was added under `.claude/reference/superpowers/` from commit `22f0b463e7a5e579904dd6211a520321035526f7`. This is intentionally a reference snapshot, not an active duplicate skill source. Official harness plugin installation must still be completed through each platform’s marketplace or plugin command.

## What was created

Project-specific skills were added under `.claude/skills/` with `metadata.superpowers_integration: true`. They cover architecture impact, DFIA/CIF/BOE/allotment/mapping/reporting, backend, frontend, security, performance, testing, and quality-gate workflows.

## What was reused

- Existing `CLAUDE.md`, `AGENTS.md`, `.claude/rules/`, `.claude/agents/`, `.claude/commands/`, and quality gates.
- Existing project skills for Django, React, TDD, debugging, migration safety, performance, regression testing, and verification.
- Existing orchestration protocol in `docs/claude/ORCHESTRATION.md`.


## Local validation

Run the dependency-free integration validator after editing Superpowers skills, provenance, or compatibility documentation:

```bash
python3 scripts/dev/validate-superpowers-integration.py
```

The validator checks project skill metadata, duplicate skill names, required sections for the 25 Superpowers integration skills, domain safety wording for DFIA/CIF-related skills, the 15-skill upstream reference snapshot, the preserved upstream license, required Superpowers documentation files, and literal local references in integration skills and Superpowers docs.

Run the project index rebuild after adding or editing skills:

```bash
python3 .claude/index/build_index.py
```

The validator is scoped to the Superpowers integration. It does not certify active marketplace plugin installation in Claude Code, Codex, Cursor, or other harnesses. Those remain harness-level checks after plugin installation.

## Upgrade procedure

1. Inspect upstream release notes and commit.
2. Install or update the harness plugin using official upstream instructions.
3. Refresh `.claude/reference/superpowers/` only after reviewing upstream diffs.
4. Do not copy upstream core skills into active `.claude/skills/` unless the project intentionally replaces an existing local equivalent.
5. Run skill validation and update compatibility docs with the new commit.

## Limitations

- Active Claude/Codex marketplace install was not executed in this repository session.
- JetBrains AI Assistant has documentation-only compatibility because no official upstream install path was found.
- No application code or protected financial logic was intentionally modified for this integration. Existing dirty application files predated this prompt.


## Activation runbook

Live harness activation evidence and pending install approvals are tracked in `docs/engineering/SUPERPOWERS_ACTIVATION.md`. Update that document after installing Claude Code, Codex CLI, or Codex App plugins and after running explicit and automatic invocation tests.
