/**
 * CommandPalette — powered by cmdk (v1).
 *
 * Before: 170-line custom implementation with manual keyboard navigation,
 *         manual search filtering, manual focus management, manual ARIA.
 * After: cmdk handles all of that. We keep:
 *   - role-based command list building (domain logic)
 *   - existing CSS class names for visual styling
 *   - onClose / open API contract (unchanged)
 */

import { useCallback, useContext } from "react";
import { useNavigate } from "react-router-dom";
import { Command } from "cmdk";
import { AuthContext } from "../context/AuthContext";
import { masterEntities, reportEntities } from "../routes/config";
import { ALLOTMENT_ROLES, BOE_ROLES, LEDGER_ROLES, LICENSE_ROLES, RECONCILIATION_READ_ROLES, RECONCILIATION_WRITE_ROLES, REPORT_ROLES, TRADE_ROLES } from "../routes/authorizationRoles";
import { Search } from "lucide-react";
import Icon from "@/components/Icon";

// ── Command registry ──────────────────────────────────────────────────────────

interface CommandDef {
    id: string;
    label: string;
    icon: string;
    path: string;
    group: string;
    roles?: string[];
}

const BASE_COMMANDS: CommandDef[] = [
    { id: "dashboard",      label: "Dashboard",          icon: "speedometer2",          path: "/dashboard",              group: "Navigation" },
    { id: "licenses",       label: "Licenses",           icon: "file-earmark-text",     path: "/licenses",               group: "Navigation", roles: LICENSE_ROLES },
    { id: "allotments",     label: "Allotments",         icon: "box-seam",              path: "/allotments",             group: "Navigation", roles: ALLOTMENT_ROLES },
    { id: "boe",            label: "Bill of Entries",    icon: "receipt",               path: "/bill-of-entries",        group: "Navigation", roles: BOE_ROLES },
    { id: "trades",         label: "Trade In & Out",     icon: "arrow-left-right",      path: "/trades",                 group: "Navigation", roles: TRADE_ROLES },
    { id: "reconciliation",        label: "Reconciliation",        icon: "check2-square",        path: "/reconciliation",        group: "Navigation", roles: RECONCILIATION_WRITE_ROLES },
    { id: "reconciliation-issues", label: "Reconciliation Issues", icon: "exclamation-triangle", path: "/reconciliation-issues", group: "Navigation", roles: RECONCILIATION_READ_ROLES },
    { id: "ledger",         label: "License Ledger",     icon: "journal-text",          path: "/license-ledger",         group: "Navigation", roles: LEDGER_ROLES },
    { id: "new-boe",        label: "New Bill of Entry",  icon: "plus-circle",           path: "/bill-of-entries/create", group: "Quick Create", roles: ["BOE_MANAGER"] },
    { id: "new-allotment",  label: "New Allotment",      icon: "plus-circle",           path: "/allotments/create",      group: "Quick Create", roles: ["ALLOTMENT_MANAGER"] },
    { id: "new-license",    label: "New License",        icon: "plus-circle",           path: "/licenses/create",        group: "Quick Create", roles: ["LICENSE_MANAGER"] },
    { id: "profile",        label: "Profile",            icon: "person",                path: "/profile",                group: "Account" },
];

function buildAllCommands(): CommandDef[] {
    const cmds: CommandDef[] = [...BASE_COMMANDS];
    cmds.push({ id: "reports-hub", label: "All Reports", icon: "bar-chart", path: "/reports", group: "Reports", roles: REPORT_ROLES });
    reportEntities.forEach(r => {
        cmds.push({ id: "report-" + r.path, label: r.label, icon: r.icon || "bar-chart", path: r.path, group: "Reports", roles: r.roles ?? REPORT_ROLES });
    });
    masterEntities.forEach(m => {
        cmds.push({ id: "master-" + m.path, label: m.label, icon: m.icon || "database", path: m.path, group: "Masters" });
    });
    return cmds;
}

const ALL_COMMANDS = buildAllCommands();

// ── Component ─────────────────────────────────────────────────────────────────

interface CommandPaletteProps {
    open: boolean;
    onClose: () => void;
}

export default function CommandPalette({ open, onClose }: CommandPaletteProps) {
    const navigate = useNavigate();
    const { isSuperAdmin, canManageUsers, hasAnyRole } = useContext(AuthContext);

    // Build role-filtered command list (domain logic — stays in React)
    const commands = (() => {
        const base = ALL_COMMANDS.filter(cmd => {
            if (isSuperAdmin && isSuperAdmin()) return true;
            return !cmd.roles || hasAnyRole(cmd.roles);
        });
        const isSuper = Boolean(isSuperAdmin && isSuperAdmin());
        if (isSuper || (canManageUsers && canManageUsers())) {
            base.push({ id: "users", label: "Users & Roles", icon: "shield-lock", path: "/admin/users", group: "Admin" });
        }
        if (isSuper) {
            base.push({ id: "activity", label: "Activity Log", icon: "journal-text", path: "/admin/activity-log", group: "Admin" });
        }
        return base;
    })();

    // Derive unique groups preserving insertion order
    const groups = [...new Set(commands.map(c => c.group))];

    const execute = useCallback((path: string) => {
        navigate(path);
        onClose();
    }, [navigate, onClose]);

    if (!open) return null;

    return (
        // Backdrop — click outside to close
        <div
            className="cmd-backdrop"
            role="dialog"
            aria-modal="true"
            aria-label="Command palette"
            onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}
        >
            {/*
             * cmdk's Command handles:
             *   ↑ / ↓   keyboard navigation
             *   Enter    item selection
             *   search   fuzzy filtering against item `value` props
             *   ARIA     combobox roles, aria-selected, etc.
             * We only add Escape → onClose (cmdk doesn't know about our modal).
             */}
            <Command
                className="cmd-panel"
                label="Command palette"
                loop
                onKeyDown={(e) => { if (e.key === "Escape") onClose(); }}
            >
                {/* Search row */}
                <div className="cmd-search-row">
                    <Search className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                    <Command.Input
                        className="cmd-input"
                        placeholder="Search pages, reports, masters…"
                        autoFocus
                    />
                    <kbd className="cmd-hint">Esc</kbd>
                </div>

                {/* Results list — cmdk handles filtering and scroll-into-view */}
                <Command.List className="cmd-results">
                    <Command.Empty className="cmd-empty">
                        No results found.
                    </Command.Empty>

                    {groups.map(group => {
                        const groupCmds = commands.filter(c => c.group === group);
                        return (
                            <Command.Group
                                key={group}
                                heading={<span className="cmd-group-label">{group}</span>}
                            >
                                {groupCmds.map(cmd => (
                                    <Command.Item
                                        key={cmd.id}
                                        value={cmd.label}  // cmdk filters against this
                                        className="cmd-item"
                                        onSelect={() => execute(cmd.path)}
                                    >
                                        <span className="cmd-item-icon">
                                            <Icon name={cmd.icon} className="size-4" />
                                        </span>
                                        <span className="cmd-item-label">{cmd.label}</span>
                                    </Command.Item>
                                ))}
                            </Command.Group>
                        );
                    })}
                </Command.List>

                {/* Footer keyboard hints */}
                <div className="cmd-footer">
                    <div className="cmd-footer-hint">
                        <kbd className="cmd-key">↑↓</kbd> navigate
                    </div>
                    <div className="cmd-footer-hint">
                        <kbd className="cmd-key">↵</kbd> open
                    </div>
                    <div className="cmd-footer-hint">
                        <kbd className="cmd-key">Esc</kbd> close
                    </div>
                </div>
            </Command>
        </div>
    );
}
