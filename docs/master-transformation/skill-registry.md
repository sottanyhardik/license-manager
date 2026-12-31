# Specialist skill registry (Part 23) — verified 2026-12-31

Method: checked the Skill listing and `~/.claude/plugins/cache`, `~/.claude/skills`, `.claude/skills`, `.claude/agents`.

| Skill | Status | Actual capabilities (per installed skill) | Assigned agent / use |
| --- | --- | --- | --- |
| Ponytail | INSTALLED (`ponytail:*`) | Minimal-diff coding mode; `ponytail-review`, `-audit`, `-debt` | React Engineer; lean-diff rule on all edits |
| Hallmark | INSTALLED (`hallmark:hallmark`) | Design skill for new pages; per its own rule it is NOT applied to existing designs unless explicitly named (`/hallmark redesign <path>`) | Visual QA / Browser QA, explicit-path use only |
| Impeccable | INSTALLED (`impeccable:impeccable` + finish-reviewer, documenter, motion-reviewer agents) | Design, critique, audit, polish; DESIGN.md | Design System Architect, React Engineer, Visual QA |
| UI UX Pro Max | INSTALLED (`ui-ux-pro-max:*`) | Style/palette/font/UX-guideline data, design-system tokens, ui-styling (shadcn/Tailwind) | Product Designer, Design System Architect, Browser QA |
| Diagram Design | INSTALLED (`diagram-design:*`) | HTML/SVG diagrams incl. ER, architecture, flow, swimlane, sequence; import-mermaid; export to SVG/PNG | Architecture Specialist → `docs/master-transformation/diagrams/` |
| Humanizer | **NOT INSTALLED** | — | Not used. No substitute claimed. Copy/anti-"AI look" review done through Impeccable critique instead, labelled as such. |
| Onyx | **NOT INSTALLED** | — | Not used. Orchestration stays with the Principal Orchestrator. |

Single design direction: the existing shadcn + Tabler-token system in `frontend/` (Tailwind v4). Skills advise within it; none may introduce a second visual style.
