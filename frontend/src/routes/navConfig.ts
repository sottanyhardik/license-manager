import { masterEntities, reportEntities } from "./config";
import {
    ALLOTMENT_ROLES, BOE_ROLES, INCENTIVE_LICENSE_ROLES, LEDGER_ROLES, LEDGER_UPLOAD_ROLES, LICENSE_ROLES,
    RECONCILIATION_READ_ROLES, RECONCILIATION_WRITE_ROLES, REPORT_ROLES, TRADE_ROLES, USER_ADMIN_ROLES,
} from "./authorizationRoles";

export interface NavItem { path: string; label: string; icon: string; roles?: string[]; adminOnly?: boolean;
    /** One workspace, two URLs: link goes to `path` for `fullRoles`, else to `readOnlyPath`; both highlight the entry. */
    readOnlyPath?: string; fullRoles?: string[] }
export interface NavSection { id: string; label: string; icon: string; items: NavItem[]; roles?: string[] }

/** Single source for the sidebar and the mobile drawer. Only routes that exist; Exports / DGFT sections are deliberately absent. */
export const NAV_SECTIONS: NavSection[] = [
    { id: "licenses", label: "Licenses", icon: "file-earmark-text", items: [
        { path: "/licenses", label: "Licenses", icon: "file-earmark-text", roles: LICENSE_ROLES },
        { path: "/incentive-licenses", label: "Incentive Licenses", icon: "award", roles: INCENTIVE_LICENSE_ROLES },
        { path: "/allotments", label: "Allotments", icon: "box-seam", roles: ALLOTMENT_ROLES },
        { path: "/license-ledger", label: "License Ledger", icon: "journal-text", roles: LEDGER_ROLES },
        { path: "/ledger-upload", label: "Ledger Upload", icon: "cloud-upload", roles: LEDGER_UPLOAD_ROLES },
    ] },
    { id: "imports", label: "Imports", icon: "receipt", items: [
        { path: "/bill-of-entries", label: "Bill of Entry", icon: "receipt", roles: BOE_ROLES },
        { path: "/trades", label: "Trade In & Out", icon: "arrow-left-right", roles: TRADE_ROLES },
    ] },
    { id: "planning", label: "Mapping & Planning", icon: "diagram-3", items: [
        { path: "/planning", label: "Auto Plan", icon: "diagram-3", roles: ["LICENSE_MANAGER"] },
        { path: "/sion", label: "SION Workspace", icon: "diagram-2", roles: ["LICENSE_MANAGER"] },
    ] },
    { id: "reports", label: "Reports", icon: "bar-chart-line", roles: REPORT_ROLES, items: [
        { path: "/reports", label: "All reports", icon: "bar-chart-line" },
        ...reportEntities,
    ] },
    { id: "reconciliation", label: "Reconciliation", icon: "check2-square", items: [
        { path: "/reconciliation", label: "Reconciliation", icon: "check2-square", roles: RECONCILIATION_READ_ROLES,
            fullRoles: RECONCILIATION_WRITE_ROLES, readOnlyPath: "/reconciliation-issues" },
    ] },
    { id: "masters", label: "Masters", icon: "database", items: masterEntities.filter((m) => !(m as { deprecated?: boolean }).deprecated) },
    { id: "settings", label: "Settings", icon: "gear", items: [
        { path: "/admin/users", label: "Users & Roles", icon: "shield-lock", adminOnly: true },
        { path: "/admin/activity-log", label: "Activity Log", icon: "journal-text", adminOnly: true },
        { path: "/profile", label: "Profile", icon: "person" },
    ] },
];

export type VisibleNavItem = NavItem & { href: string };
export type VisibleNavSection = Omit<NavSection, "items"> & { items: VisibleNavItem[] };

export function visibleNavSections(hasAnyRole: (r: string[]) => boolean, isAdmin: boolean): VisibleNavSection[] {
    const ok = (i: NavItem) => (!i.roles || hasAnyRole(i.roles)) && (!i.adminOnly || isAdmin);
    return NAV_SECTIONS
        .filter((s) => !s.roles || hasAnyRole(s.roles))
        .map((s) => ({ ...s, items: s.items.filter(ok).map((i) => ({ ...i, href: i.readOnlyPath && !hasAnyRole(i.fullRoles ?? []) ? i.readOnlyPath : i.path })) }))
        .filter((s) => s.items.length > 0);
}

/** Longest matching path wins, so /license-ledger/download-requests doesn't also light up /license-ledger. */
export function activeNavPath(pathname: string, sections: VisibleNavSection[]): string | undefined {
    const hit = (p: string) => pathname === p || pathname.startsWith(p + "/");
    return sections.flatMap((s) => s.items)
        .flatMap((i) => [i.path, i.readOnlyPath].filter((p): p is string => !!p && hit(p)).map((p) => ({ p, key: i.path })))
        .sort((a, b) => b.p.length - a.p.length)[0]?.key;
}

export const isAdminUser = (isSuperAdmin: () => boolean, hasAnyRole: (r: string[]) => boolean) =>
    Boolean(isSuperAdmin?.()) || hasAnyRole(USER_ADMIN_ROLES);
