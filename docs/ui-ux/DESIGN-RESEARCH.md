# Design Research (Phase B)

Inputs: `EXISTING-DESIGN-AUDIT.md`, `ROUTE-INVENTORY.md`, installed skills (ui-ux-pro-max, impeccable; Anthropic `frontend-design` is **not installed**, so its guidance is covered by impeccable + ui-ux-pro-max).

## 1. Who uses this and how
Back-office trade-compliance staff (licence, allotment, BOE, trade, ledger, reconciliation) working all day in dense tables and long forms, desktop-first, occasional tablet/mobile checks. Numbers (licence no., CIF, qty, balances) are the product. This is an **operate** surface: scanability, consistency and trust beat decoration (impeccable). Dense dashboards use an 8-32 px scale (ui-ux-pro-max).

## 2. Findings that constrain the design (from the audit)
| Evidence | Consequence |
|---|---|
| 3 competing style layers, 4 token namespaces, 94 `!important` | One token source (CSS variables), shadcn semantic names as the public API; retire `--tb-*`/legacy aliases behind a compat layer, then delete |
| 79 raw `<table>` vs 11 `DataTable` | One table primitive family (sticky head, density, tabular numerals, scope, empty/loading/error) |
| 5 hand-rolled modals, z-index 1050/1060/9999 | Radix Dialog/Sheet only; one z-index scale |
| 234 native `title=` tooltips | Radix Tooltip + visible text for essentials |
| react-select (83 kB, 22 files) next to shadcn Select | Keep react-select for async/searchable needs, restyle once from tokens (replacing it is a behaviour risk) |
| 257 inline styles, 26 hex in TS | Move to token classes; hex only in the token file |
| Sub-12 px text (51), 36-40 px controls | 12 px floor, 44 px touch targets on coarse pointers, 32/36 px dense on fine pointers |
| Inter loaded twice (one render-blocking `@import`) | Self-host one family set |

## 3. Directions compared
| | A. "Ledger" (chosen) | B. Neutral SaaS (Linear/Stripe-like) | C. Dark-first terminal |
|---|---|---|---|
| Idea | Warm paper, ink navy, brass accent, mono numerals; reads as a trade ledger / customs document | Cool grey, blue accent, Inter | Near-black, neon accent |
| Distinct | High | Low (what every shadcn app looks like) | Medium |
| Long-session comfort | High (warm, low glare) | High | Medium for daylight office use |
| Data legibility | Tabular mono figures, ruled rows | Good | Good |
| Cost | Token swap + font swap | Minimal | Large (every report needs contrast re-check) |
| Risk | Brand colour change is visible to users | Looks generic | Rejected: office daytime use, print-like exports |

**Choice: A.** It is the only option that is both memorable and suits the domain (documents, ledgers, stamps). Dark mode is kept as a supported theme, not the default.

## 4. Skill-by-skill takeaways applied
- **ui-ux-pro-max:** 4.5:1 contrast, 44 px targets, no raw hex in components, semantic tokens, animate transform/opacity only, body ≥12 px. Contrast of the proposed palette was computed (DESIGN-DECISIONS §3), all pairs ≥ 5.1:1.
- **impeccable:** operate-surface rules; avoid saturated-pattern clichés (gradient hero cards, glass, icon-in-circle KPI rows); typeset and extract-tokens passes map to our Phase C steps.
- **Vercel web guidelines / React best practices / composition** (not installed as skills here; applied from known rules): `tabular-nums` for numbers, `<a>` for navigation and `<button>` for actions, visible focus, no `transition: all`, honour `prefers-reduced-motion`, lazy routes (already done), compound components over boolean-prop sprawl, `content-visibility`/virtualise long tables only after measuring.
- **AccessLint / WCAG 2.2 AA:** axe via `@axe-core/playwright` (already a devDependency); target size 2.5.8, focus not obscured 2.4.11, consistent help.
- **React Native:** no React Native code exists; not applicable.

## 5. Open questions needing the owner
1. Approve the brand colour change from `#0066CC` to Ink Blue `#0B4A6F` (DESIGN-DECISIONS §3).
2. Approve self-hosting IBM Plex via `@fontsource` (3 small new dependencies).
3. Confirm the visible sidebar vs TopNav model (audit could not establish whether `Sidebar.tsx` is rendered).
