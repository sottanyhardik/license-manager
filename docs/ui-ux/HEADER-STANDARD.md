# Global Header Standard

Source: `frontend/src/components/AppHeader.tsx` (381 lines, untracked, replaces deleted `TopNav.tsx`), mounted by `layout/AdminLayout.tsx`. Spec status: **implemented in working tree, not committed, not approved.**

## Contract
| Property | Standard | Evidence |
|---|---|---|
| Height | 60 px desktop, token `--app-header-h` | VISUAL-QA-REPORT round 2: 60 px on 87/87 shell pages |
| Landmark | `<nav aria-label="Main navigation">`; skip target `#main-content` | AppHeader.tsx:187, AdminLayout |
| Brand | `Link to="/"` with `aria-label="License Manager home"` | :189 |
| Groups | Licenses, Operations (role-filtered), Reports, Masters, Dashboard link | NAV_GROUPS :14-36 |
| Utilities | search (opens lazy CommandPalette, Cmd/Ctrl+K), theme toggle, user menu | :257-300 |
| Type | 12 px meta, 14 px items; no other sizes | typographyScale test |
| Icons | lucide `size-4` plus `Icon` wrapper (Bootstrap-name map) | two icon systems; see gaps |
| Not in shell | `/login`, `/forgot-password`, `/401`, `/403`, `*`, `/pdf-viewer` | by design |

## Contextual actions
Page title and breadcrumb live in `PageHeader` below the header, not inside it. Page-specific actions (Create, Export) go in the `PageHeader` action slot. Header never carries page buttons, so it cannot shift between modules.

## Gaps (to fix at implementation, not now)
1. No breadcrumb slot in the header itself; the prompt expects a consistent breadcrumb position. Proposal: `PageHeader` renders breadcrumb at fixed position under the header.
2. Menus open on hover with a 150 ms close timer; arrow-key navigation unverified (ROUTE-INVENTORY §2). Use Radix `dropdown-menu` (already a dependency) for keyboard/touch parity.
3. Masters menu not role-filtered (create needs USER_MANAGER); SION/expiring/active/download-license reports have no nav entry.
4. Role lists duplicated in four places; build one manifest.
5. Inline styles (`style={{...}}` at :89) and `tb-*` classes remain; migrate to tokens.
6. Mobile (<768): drawer exists; widths 360/390/430 verified only at 390.
7. Sidebar: removed (D7). Prompt section 9 asks for one. **Owner decision pending.**
