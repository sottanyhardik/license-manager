# Design System Audit (Agent 02)

Scope: shell, nav, `components/ui/*`, PageHeader, StatCard, EmptyState, Skeleton against `/DESIGN.md`.

## Fixed
| Area | Finding | Change |
|---|---|---|
| AdminLayout | Footer "quick actions" (New License/Allotment/BOE/Reports) duplicated sidebar, list-page primary actions and command palette; used inline `style`; always occupied 44px | Removed; footer now renders only while a background parse is running (`role` label "Background task status"); TaskFAB offset adapts |
| AdminLayout | No skip link (DESIGN: skip link first) | Added "Skip to main content" -> `#main-content` |
| Input / Select | 40px height vs spec 36; shadow on controls; 3px ring | 36px (44 coarse), no shadow, 2px ring |
| Tabs | Pill/segmented style vs spec underline | Underline style, 2px focus ring, motion-reduce |
| Button | No `loading` state | Added optional `loading` (disabled + aria-busy); backward compatible |
| Card / PageHeader / StatCard | Shadow on non-overlay surfaces; `border-border/60` | Hairline only |
| EmptyState | Icon at 60% opacity (<3:1), `font-bold` (outside 400/500/600) | Full muted-foreground, semibold |
| Dialog | No max-height (overflow at small/zoomed viewports); 3px ring | `max-h-[calc(100dvh-2rem)] overflow-y-auto`, 2px ring |
| Skeleton / StatCard pulse | Ignored reduced motion | `motion-reduce:animate-none` |
| Switch | `bg-white` thumb (dark-mode contrast on light-blue primary) | `bg-background` |
| StatCard | Three identical branches in `valueTextSize` | Collapsed |

## Open (not done / needs owner or visual check)
- `theme/tabler.css` (2.5k lines, `!important` container padding, legacy `.app-shell__quick-actions`, `.footer-action-label` rules now dead) should be pruned; needs visual diff.
- Content container padding is set by tabler.css (`main > .container-fluid`, 1640px) rather than the 24/16 gutters and 1600px in DESIGN.md.
- DESIGN.md describes TopNav + Sheet menu; shipped shell is AppHeader + AppSidebar (DESIGN.md not updated).
- Sidebar (`components/AppSidebar.tsx`) breakpoint is 901px vs 1024 in DESIGN; dialog bottom-sheet at <=640px not implemented; overlay uses `bg-black/50` (acceptable scrim).
- Input height change and Tabs restyle will shift Playwright visual baselines; regenerate.
- 404 (`pages/errors/NotFound`, owned by Auth) is a standalone full-screen ErrorScreen, consistent enough; not touched.
- Not verified in a browser; contrast of `text-warning`/`text-info` tokens unchecked.
