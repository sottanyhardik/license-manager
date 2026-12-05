# Superpowers audit

Branch `feature/v5`, checkpoint HEAD `7cadaf38`. The working tree was already dirty before this integration work, including backend performance fixes, engineering docs, `.DS_Store`, and a frontend accessibility spec. Existing user/WIP changes were preserved.

## Upstream inspected

- Official framework repository: `https://github.com/obra/superpowers` at `22f0b463e7a5e579904dd6211a520321035526f7`.
- Official standalone skills repository: `https://github.com/obra/superpowers-skills` at `cdcd624ad3fd8026deb692e565351854569798dd`.
- Upstream license: MIT, copied in `.claude/reference/superpowers/LICENSE`.
- Official install mechanism: per-harness plugin marketplace or harness plugin command. The repo cannot complete Claude Code or Codex app/CLI marketplace installs from a shell session, so active plugin installation remains a user/harness step.

## Existing License Manager ecosystem

- Source of truth: `CLAUDE.md`, with `AGENTS.md` pointing non-Claude agents back to it.
- Skills: `.claude/skills/` already had project skills for architecture review, debugging, Django, React, TDD, regression testing, migration safety, performance, API design, documentation, and verification.
- Agents: `.claude/agents/` already had 42 role briefs, including architect, engineering manager, backend, frontend, database, QA, security, performance, code review, and DFIA/CIF/BOE domain auditors.
- Commands: `.claude/commands/` already had `/orchestrate`, `/quality-gate`, `/cif-audit`, `/review-diff`, `/report`, `/remember`, and `/session-summary`.
- Hooks: `.claude/settings.json`, `.claude/hooks/`, and `.claude/index/` already provide session indexing, bash guards, post-edit validation, stop reminders, and permission policy.
- Quality gates: `.github/workflows/ci.yml` and `scripts/dev/quality-gate.sh` define frontend, backend, MDS, and mds-client checks.

## Existing Superpowers overlap

| Upstream capability | Existing project equivalent | Decision |
| --- | --- | --- |
| using-superpowers | `CLAUDE.md`, `AGENTS.md`, skill descriptions | Retain project instructions; document harness plugin install separately. |
| brainstorming | product-manager, tech-lead, lifecycle docs | Adopt concept through existing design/approval checkpoints. |
| writing-plans | `MASTER_UPGRADE_PLAN.md`, `/orchestrate`, ADRs | Adapt; use project trackers and docs. |
| test-driven-development | `test-driven-development`, `django-tdd`, `regression-testing` | Retain project-specific TDD commands and domain constraints. |
| systematic-debugging | `debugging`, `debugging-specialist` | Retain project-specific workflow. |
| requesting/receiving code review | `/review-diff`, code-reviewer and language reviewers | Retain and map to Superpowers lifecycle. |
| verification-before-completion | `verification-loop`, quality gates, `/report` | Retain project-specific evidence format. |
| subagent-driven-development and parallel agents | `/orchestrate`, engineering-manager, file ownership rules | Retain existing orchestration. |
| using-git-worktrees | `git-workflow`, orchestration worktree rules | Retain project safety rules. |
| finishing branch | `git-workflow`, release readiness docs | Retain, with no push/merge/deploy without approval. |

## Missing capabilities addressed

- Pinned upstream Superpowers reference snapshot under `.claude/reference/superpowers/`.
- Project-specific skills for DFIA, CIF, BOE, allotment, mapping, reporting, backend, frontend, testing, API, migration, query, security, and quality gate workflows.
- Compatibility and installation documentation for Claude Code, Codex, JetBrains/PyCharm, and other upstream-supported harnesses.
- A skills catalog and agent workflow document tying upstream Superpowers concepts to License Manager’s existing agents and safety rules.

## Conflicts and risks

- Official plugin installation is a harness-level action and was not executed from the repository. Active skill injection must be verified in each harness after the user installs the plugin.
- Upstream TDD skill has stricter generic rules than the project’s existing practical workflow. License Manager keeps project-specific commands and owner-decision safeguards.
- The project already has equivalent skills. The integration avoids making upstream core skills active duplicates in `.claude/skills/`; upstream files are a reference snapshot only.
- Protected business-rule conflicts remain in `OWNER_DECISIONS_REQUIRED.md`, especially stored available quantity precision and report behavior.

## Recommended architecture

Use the existing project ecosystem as the active system. Treat Superpowers as the methodology source and pinned reference. Use official plugins in each harness for automatic upstream skill triggering, then use project skills when working inside this repository. Domain-specific workflows live in `.claude/skills/` and route to `.claude/rules/`, owner decisions, and existing agents.

## Implementation sequence

1. Record upstream versions and create pinned reference snapshot.
2. Add project-specific skills that complement existing generic skills.
3. Document compatibility, invocation, and limitations per harness.
4. Document agent orchestration and automatic skill-selection routing.
5. Validate skill file structure and run diff checks.

## Independent audit status update — 2026-12-02

- Verified locally: branch `feature/v5`, local HEAD `7cadaf380549807372c52c24e09d1b7b60d5ccf7`, upstream `origin/feature/v5` at `fa883c987e075b7f81bdb1ee3851ddc9c82c47d9`, local branch 6 commits ahead and 0 behind after fetch.
- Verified locally: upstream commit `22f0b463e7a5e579904dd6211a520321035526f7` exists in `https://github.com/obra/superpowers`.
- Verified locally: copied upstream files in `.claude/reference/superpowers/` match that commit for the files present, with no modified copied upstream files found.
- Verified locally: the reference snapshot is partial. It contains the 15 upstream `skills/*/SKILL.md` files, `README.md`, and `LICENSE`, plus project provenance in `UPSTREAM_VERSION.md`. It omits upstream plugin packaging files, hooks, scripts, assets, and auxiliary references.
- Verified locally: `.claude/skills/` has 57 skill files, no duplicate skill names, and 25 skills with `metadata.superpowers_integration: true`.
- Pending external action: official Claude Code, Codex App, Codex CLI, Cursor, and other marketplace plugin installation was not executed from this repository shell. Active plugin discovery, automatic activation, and explicit upstream skill invocation must be verified inside each harness after installation.
- Not executed: user-level or global AI tool configuration changes, production operations, pushes, merges, and protected financial or DFIA business-rule changes.

## Skill quality scorecard — independent audit

The scorecard covers the 25 project skills marked with `metadata.superpowers_integration: true`.

| Category | Weight | Audit result |
| --- | ---: | --- |
| Correct metadata | 10 | 10/10. All 25 integration skills have frontmatter, unique names, descriptions, and integration metadata. |
| Clear activation | 15 | 13/15. Activation wording is consistent and safe, though several skills use a shared generic phrase rather than highly tailored trigger examples. |
| Actionable instructions | 20 | 18/20. Skills include concrete inspection steps and workflows. Four domain skills needed extra CIF-specific wording, now added. |
| Project integration | 15 | 15/15. Skills defer to `CLAUDE.md`, `.claude/rules/`, project index, agents, and quality gates. |
| Safety and business-rule protection | 20 | 18/20. Protected logic safeguards are present. The audit added explicit CIF safeguards to BOE, item mapping, DFIA, and reporting skills. |
| Verification and evidence | 15 | 14/15. Skills require focused tests, quality gates, and honest reporting. Active harness plugin invocation remains external to this repository shell. |
| Documentation and maintainability | 5 | 5/5. Skills are cataloged and covered by the new validator. |
| Total | 100 | 93/100. Ready for repository-level use with harness plugin installation pending per environment. |

## Validation evidence — independent audit

| Check | Command or evidence | Result |
| --- | --- | --- |
| Current upstream commit | Fresh clone of `https://github.com/obra/superpowers`, `git rev-parse HEAD` | `22f0b463e7a5e579904dd6211a520321035526f7`, matching the pinned reference. |
| Pinned commit exists | `git cat-file -e 22f0b463e7a5e579904dd6211a520321035526f7^{commit}` in fresh clone | Passed. |
| Vendored file integrity | Compared copied files in `.claude/reference/superpowers/` against upstream commit | 0 copied-file diffs. The snapshot is partial and intentionally omits upstream plugin packaging, hooks, scripts, assets, and auxiliary references. |
| Skill validation | `python3 scripts/dev/validate-superpowers-integration.py` | Passed. 57 project skills, 25 Superpowers integration skills, 15 upstream reference skills, 5 docs, 72 local references checked. |
| Index rebuild | `python3 .claude/index/build_index.py` | Passed. `index: 2220 files, 0 changed`. |
| Scoped whitespace check | `git diff --check -- .claude/skills .claude/reference/superpowers docs/engineering scripts/dev/validate-superpowers-integration.py` | Passed. |
| Application quality gates | Not run | No application code or application behavior was changed by this audit. Pre-existing dirty application files were preserved. |
