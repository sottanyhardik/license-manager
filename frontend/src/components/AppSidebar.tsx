import { useContext, useEffect, useMemo, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { ChevronDown, Gauge, PanelLeftClose, PanelLeftOpen } from "lucide-react";

import Icon from "@/components/Icon";
import { cn } from "@/lib/utils";
import { AuthContext } from "../context/AuthContext";
import { activeNavPath, isAdminUser, visibleNavSections } from "../routes/navConfig";

const COLLAPSE_KEY = "sidebar-collapsed";

export default function AppSidebar() {
    const { hasAnyRole, isSuperAdmin } = useContext(AuthContext);
    const { pathname } = useLocation();
    const sections = useMemo(() => visibleNavSections(hasAnyRole, isAdminUser(isSuperAdmin, hasAnyRole)), [hasAnyRole, isSuperAdmin]);
    const activePath = activeNavPath(pathname, sections);
    const activeSection = sections.find((s) => s.items.some((i) => i.path === activePath))?.id;

    const [collapsed, setCollapsed] = useState(() => localStorage.getItem(COLLAPSE_KEY) === "1");
    const [open, setOpen] = useState<Set<string>>(() => new Set(activeSection ? [activeSection] : []));
    useEffect(() => { if (activeSection) setOpen((o) => (o.has(activeSection) ? o : new Set(o).add(activeSection))); }, [activeSection]);
    useEffect(() => { localStorage.setItem(COLLAPSE_KEY, collapsed ? "1" : "0"); }, [collapsed]);

    const link = "flex items-center gap-2 rounded-md px-2.5 py-1.5 text-sm hover:bg-accent focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-ring/40";
    return (
        <aside className={cn("hidden shrink-0 flex-col border-r border-border bg-card min-[901px]:flex", collapsed ? "w-14" : "w-60")} data-testid="app-sidebar">
            <nav aria-label="Sidebar" className="flex-1 space-y-1 overflow-y-auto p-2">
                <Link to="/dashboard" title="Dashboard" aria-current={pathname.startsWith("/dashboard") ? "page" : undefined}
                    className={cn(link, pathname.startsWith("/dashboard") && "bg-accent font-medium")}>
                    <Gauge className="size-4 shrink-0" aria-hidden="true" />{!collapsed && "Dashboard"}
                </Link>
                {sections.map((s) => {
                    const expanded = open.has(s.id);
                    // Collapsed rail: one icon per section linking to its first page; the full list returns on expand.
                    if (collapsed) {
                        return (
                            <Link key={s.id} to={s.items[0].href} title={s.label} aria-label={s.label}
                                className={cn(link, "justify-center", s.id === activeSection && "bg-accent")}>
                                <Icon name={s.icon} className="size-4" aria-hidden="true" />
                            </Link>
                        );
                    }
                    return (
                        <div key={s.id}>
                            <button type="button" aria-expanded={expanded} onClick={() => setOpen((o) => { const n = new Set(o); if (!n.delete(s.id)) n.add(s.id); return n; })}
                                className={cn(link, "w-full", s.id === activeSection && "font-medium")}>
                                <Icon name={s.icon} className="size-4 shrink-0" aria-hidden="true" />
                                <span className="flex-1 text-left">{s.label}</span>
                                <ChevronDown className={cn("size-3.5 opacity-60 transition-transform", expanded && "rotate-180")} aria-hidden="true" />
                            </button>
                            {expanded && (
                                <ul className="ml-4 mt-0.5 space-y-0.5 border-l border-border pl-2">
                                    {s.items.map((i) => (
                                        <li key={i.path}>
                                            <Link to={i.href} aria-current={i.path === activePath ? "page" : undefined}
                                                className={cn(link, i.path === activePath && "bg-accent font-medium")}>{i.label}</Link>
                                        </li>
                                    ))}
                                </ul>
                            )}
                        </div>
                    );
                })}
            </nav>
            <button type="button" onClick={() => setCollapsed((c) => !c)} aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
                className="m-2 flex items-center justify-center rounded-md p-2 text-muted-foreground hover:bg-accent">
                {collapsed ? <PanelLeftOpen className="size-4" /> : <PanelLeftClose className="size-4" />}
            </button>
        </aside>
    );
}
