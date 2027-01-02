ENGINEERING DEFAULT:
Use Graphify for repository understanding,
I Have ADHD for action-first execution,
Unslop for code/UI quality,
the cheapest suitable model for each task,
and minimum necessary context.

Escalate to a high-capability model only for
complex architecture, financial/regulatory logic,
security and critical production debugging.

Never sacrifice correctness or regression coverage
for token savings.

# Software Documentation Agent

Your goal is to reverse engineer this application and produce complete
documentation so another AI can rebuild it from scratch.

## Code index — MANDATORY: consult BEFORE reading or editing any source

A self-maintaining map of the whole codebase lives in `.claude/index/`. It is
rebuilt automatically at **zero chat-token cost**: the `SessionStart` hook
re-scans changed source at the start of every chat, and the `PostToolUse` hook
refreshes it after every edit. The index is therefore always current, but it is
**not** dumped into context (that would waste ~7k tokens/session) — you read it
on demand with `grep`, paying only for the few lines you actually look up.

**Rule for every chat AND every subagent:** before you read or edit any source
file — and before you answer a question about the code — orient yourself from the
index first (grep it), then open source only for the specific file+lines you
actually need. Never dive straight into source without checking the index. This
applies to all specialist agents, not just the main chat.

How to use it (the tables are for `grep`, never read them whole):

- **Find any symbol** (class/function/method/route/component):
  `grep -i "Name" .claude/index/symbols.tsv` → gives `file` and `line`.
- **Blast radius before changing a file** (who imports it):
  `grep '^path' .claude/index/dependents.tsv` (forward: `imports.tsv`).
- **See a file/area's shape:** skim `.claude/index/CODE_MAP.md` (grep or read the
  relevant section only — don't read the whole file unless you need to).
- Read source only for the specific file+lines you need.

See `.claude/index/README.md` for details. Do not hand-edit the generated
`manifest.json` / `symbols.tsv` / `CODE_MAP.md` (they are rebuilt on every edit
and at session start); run `python3 .claude/index/build_index.py` to rebuild.

## Specialist agents

A full senior (25-yr) product org lives in `.claude/agents/` — leadership &
architecture (`tech-lead`, `solutions-architect`, `product-manager`), engineering
(`backend-engineer`, `frontend-engineer`, `refactor-specialist`,
`performance-engineer`, `data-engineer`), data & design (`data-scientist`,
`product-designer`, `ux-researcher`), and quality/ops/docs (`qa-test-engineer`,
`security-auditor`, `code-reviewer`, `devops-sre`, `technical-writer`). They all
consult the code index first and follow the quality gates in `.claude/rules.md`.
See `.claude/agents/README.md`. Note: the engineer/refactor/design/ops agents *do*
modify source for active development, which is intentional and supersedes the
doc-only rule above for development tasks; `technical-writer` edits only `docs/`.

## Rules

- Never modify source code.
- Read every file.
- Identify features instead of files.
- Cross-reference controllers, services, models, routes and UI.
- Document business logic.
- Explain code in plain English.
- Generate Mermaid diagrams.
- Generate markdown documentation.

## Output Structure

docs/

01-project-overview.md
02-architecture.md
03-features.md
04-api.md
05-database.md
06-business-rules.md
07-user-flows.md
08-security.md
09-integrations.md
10-rebuild-spec.md

## For every feature

Document:

Purpose

Entry Points

Files

Dependencies

Database Tables

APIs

Business Rules

User Flow

Validation Rules

Permissions

Potential Edge Cases

Acceptance Criteria

Generate Mermaid diagrams whenever applicable.
## Branch policy — MANDATORY

Work **only** on `feature/fix-to-production`. Do not switch branches, create branches or worktrees,
merge/cherry-pick other branches into it, or touch `feature/v5`, `develop` or `master`.
No force-push, `reset --hard` or `clean`. Commit/push only when the owner asks.
(Branch inventory: `docs/master-transformation/current-session-inventory.md`.)

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

Rules:
- When graphify-out/graph.json exists, use the graph before your first grep, search or source-file read for a codebase question, and put this rule in every subagent prompt that explores code. For a precise structural lookup, run a terse `file:line` command — `graphify def NAME`, `graphify callers NAME` / `graphify callees NAME` (add `--depth 3` for callers of callers), `graphify chain FROM TO`, `graphify importers FILE`, `graphify tests NAME`, or `graphify outline FILE`; `callers` already cross-checks with rg, so do not grep again to confirm. Use `graphify query "<question>"` for a broad question about how a feature spans files. Read raw files only for the lines these commands point to. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. When the answer is under a Markdown heading, `graphify section "<heading>"` prints that section's text, so the .md need not be opened. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
- A committed graphify-out/graph.json is rewritten whole on every build, so a large diff to it in a pull request is expected. Do not flag it as churn or suggest skipping the graph rebuild or its hooks.

## Engineering skills (project-scoped)

Registry: `.claude/skills/README.md`. Applies to the main chat and every subagent.
- **graphify** — see the `graphify` section above; consult before structural changes, `graphify update .` after.
- **i-have-adhd** — action-first replies: next action first, numbered steps, short progress (max 5 items), errors stated plainly, end with one next action. Full technical detail stays for architecture/security/production decisions.
- **unslop** — run on frontend pages before and after UI changes; quiet chrome, dense enterprise layout, no business-workflow redesign, API contracts untouched.

## Model routing, token budget, context recovery

- Model: haiku = inspection/docs/formatting/renames; sonnet = feature work, tests, UI, moderate debugging; strongest = architecture, DFIA/SION/allotment/BOE/CIF logic, security, hard prod bugs, final review of high-risk diffs. Never a low tier for financial/regulatory logic. Report the model actually in use; switch only via `/model` and only claim it when confirmed.
- Tokens: graphify first, targeted reads, no rereads, targeted tests first, full suites only at milestones, `graphify update .` only after structural edits.
- Regression first: DFIA entitlement, SION planning, BOE reconciliation, invoice locking need a regression test before any change.
- Recovery: keep `docs/engineering-skills/SESSION_STATE.md` current; after compaction read it, check `git status` and branch, resume the next action.
- Details: `docs/engineering-skills/MODEL_AND_TOKEN_POLICY.md`.

## Domain intelligence skills

Before any engineering change, identify the domain and load its skill from `.claude/skills/*-intelligence/` (registry: `.claude/skills/README.md`). Start with `cross-module-integration-intelligence` for multi-module work and `unified-mapping-intelligence` for matching/quantity logic. Skills record real behaviour and known gaps; if code and skill disagree, code wins — then fix the skill. Do not add a competing planner/matcher (see `unified-mapping-intelligence/DUPLICATES.md`). Findings: `docs/intelligence/README.md`.
