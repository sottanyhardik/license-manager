# Superpowers integration

Reviewed the upstream README and skill definitions at
[`22f0b463e7a5e579904dd6211a520321035526f7`](https://github.com/obra/superpowers/tree/22f0b463e7a5e579904dd6211a520321035526f7).
Project orchestration, specialists, skills, and approval rules remain the operating framework.
The [orchestration guide](../claude/ORCHESTRATION.md) is the entry point.

| Upstream practice | Decision and project implementation |
| --- | --- |
| Brainstorming | Adopt alternatives, trade-offs and an explicit design checkpoint through the product manager and architecture-review workflow. |
| Writing plans | Adapt the master plan and ADRs to record owned paths, acceptance criteria, commands and checkpoints. |
| Executing plans | Adapt the existing checkpoint tracker with commit, task state and a concrete next action. Continue independent authorized tasks when another is blocked. |
| Test-driven development | Retain existing TDD and regression skills with an observed red result for the intended failure, followed by green. |
| Systematic debugging | Retain the debugging specialist and skill. Reproduce, trace dependencies, test a hypothesis and fix the identified cause. |
| Verification before completion | Adapt the verification loop to retain exact commands, exits, counts, warnings and skipped checks. |
| Requesting review | Adapt the review-diff command and specialists to review a precise diff and its acceptance evidence. |
| Receiving review | Adopt explicit disposition of findings and retest accepted changes. |
| Subagent-driven development | Adapt existing specialists to bounded tasks. Use an independent acceptance and code review on sensitive work. |
| Parallel dispatch | Retain file ownership and parallel independent audits. Integrate and verify from the target branch. |
| Worktrees | Adapt the Git workflow with an explicit base SHA, clean baseline, full diff review and targeted checks before integration. |
| Finishing branches | Adapt to scoped local commits on `feature/v5` and documented release gates. Push, merge and deployment require separate authorization. |

The lifecycle is understand → brainstorm → requirements → design → owner approval where
required → plan → test first → implement → verify → independent review → regressions →
documentation → completion report. For small, low-risk changes, record the root cause or
acceptance condition, scoped edits, and test evidence in the existing task record. Architectural,
financial, security, database and data-integrity changes require a written design and approval.

The pilot reproduced the POSIX syntax failure, simulated a missing SPA artifact in
Django, recorded both causes, scoped the changes to the gate and CI, and obtained an independent
DevOps review. Dash, ShellCheck, YAML artifact wiring and actual Django template lookup from
the Vite build verified locally. Hosted artifact transfer remains open. Review accepted the
fix and identified the frontend-to-backend dependency as a trade-off.


## 2026-12-02 repository integration update

Pinned upstream Superpowers reference snapshot: `.claude/reference/superpowers/` at commit `22f0b463e7a5e579904dd6211a520321035526f7`. Official harness plugin installation remains a Claude/Codex/Cursor/etc. marketplace action and was not executed from this repository shell.

Added or extended 25 project-specific skills under `.claude/skills/` with `metadata.superpowers_integration: true`. They complement existing project skills and agents instead of replacing them. The active workflow remains `CLAUDE.md` + `/orchestrate` + `.claude/rules/` + project quality gates.

New documents:

- `docs/engineering/SUPERPOWERS_AUDIT.md`
- `docs/engineering/SUPERPOWERS_COMPATIBILITY.md`
- `docs/engineering/SUPERPOWERS_IMPLEMENTATION.md`
- `docs/engineering/SUPERPOWERS_SKILLS_CATALOG.md`
- `docs/engineering/SUPERPOWERS_AGENT_WORKFLOW.md`
