# Skill Integration Report (2026-12-31)

Method: listed `~/.claude/plugins/installed_plugins.json` and `marketplaces/*/**/SKILL.md`. No third-party script was executed.

## Requested vs installed
| # | Requested skill | Installed? | Evidence | Substitute used |
|---|---|---|---|---|
| 1 | Anthropic frontend-design (anthropics/skills) | No | not in installed_plugins | `impeccable`, `hallmark` (same role: distinctive, non-generic UI) |
| 2 | Vercel web-design-guidelines | No | absent | `ui-ux-pro-max:ui-ux-pro-max` (UX guidelines, a11y, responsive) |
| 3 | Vercel react-best-practices | No | absent | none; manual review in PERFORMANCE-REPORT.md |
| 4 | Vercel composition-patterns | No | absent | none; manual, see COMPONENT-INVENTORY.md |
| 5 | UI/UX Pro Max | **Yes** (`ui-ux-pro-max@ui-ux-pro-max-skill`) | skills: ui-ux-pro-max, design-system, ui-styling, design, brand, slides, banner-design | direct |
| 6 | Bencium UX designer | No | absent | `ux-researcher` agent + `impeccable` |
| 7 | AccessLint | No | absent | `@axe-core/playwright` already in devDependencies (used in VISUAL-QA-REPORT) |
| 8 | Vercel React Native | N/A | no React Native app in repo (Vite + React DOM) | not applied |

Also installed and relevant: `impeccable`, `hallmark` (new design only; the user must name it for redesigns), `superpowers`, `diagram-design`, `ponytail`.

## Overlaps and conflicts
- `impeccable` / `hallmark` / `ui-ux-pro-max` all prescribe visual direction. Resolution: one direction only, the owner-reviewed "Ledger" identity in `DESIGN-DECISIONS.md`. Skills inform, they do not override it.
- Generic skills favour many type sizes and tokens. Project rule wins: exactly 12/14/16/20 px.
- `ui-ux-pro-max` offers a palette/font generator. Do not run it to choose a brand. Colour/brand is an open owner decision.

## Not installing without approval
Requested repos would add third-party code and possibly shell scripts. Decision needed: install them (I'd read each SKILL.md and script first) or accept the substitutes above.
