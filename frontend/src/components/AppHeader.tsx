import React, { lazy, Suspense, useCallback, useContext, useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { AuthContext } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";
import { activeNavPath, isAdminUser, visibleNavSections } from "../routes/navConfig";
import { ChevronDown, Gauge, Menu, Search, ShieldCheck, X } from "lucide-react";
import Icon from "@/components/Icon";
import { cn } from "@/lib/utils";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";

// cmdk and its dialog primitives are only useful after the user opens global
// search.  Keeping them out of the navigation chunk materially reduces the
// authenticated first-paint payload without changing the command workflow.
const CommandPalette = lazy(() => import("./CommandPalette"));

function NavMenu({ icon, label, items, isActive, end = false }: { icon: string; label: React.ReactNode; items: React.ReactNode; isActive?: boolean; end?: boolean }) {
    return (
        <DropdownMenu>
            <DropdownMenuTrigger asChild>
                <button type="button" className={`tb-nav-trigger${isActive ? " is-active" : ""}`}>
                    <Icon name={icon} className="size-4" />
                    {label}
                    <ChevronDown
                        className="size-3.5 opacity-60 transition-transform duration-200 [[data-state=open]>&]:rotate-180"
                        aria-hidden="true"
                    />
                </button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align={end ? "end" : "start"} className="min-w-52">
                {items}
            </DropdownMenuContent>
        </DropdownMenu>
    );
}


function MenuItem({ to, icon, label, active, onClick, danger = false }: { to?: string; icon?: string; label?: React.ReactNode; active?: boolean; onClick?: ((...args: unknown[]) => unknown); danger?: boolean }) {
    const className = cn("text-sm", active && "bg-accent/60 font-medium", danger && "text-destructive focus:text-destructive");
    const inner = (
        <>
            {icon && <Icon name={icon} className="size-4" />}
            <span className="flex-1">{label}</span>
        </>
    );
    if (onClick) {
        return <DropdownMenuItem className={className} onSelect={onClick}>{inner}</DropdownMenuItem>;
    }
    return (
        <DropdownMenuItem asChild className={className}>
            <Link to={to} aria-current={active ? "page" : undefined}>{inner}</Link>
        </DropdownMenuItem>
    );
}


export default function AppHeader() {
    const { user, logout, isSuperAdmin, hasAnyRole } = useContext(AuthContext);
    const { theme, toggleTheme } = useTheme();
    const location = useLocation();
    const [cmdOpen, setCmdOpen] = useState(false);
    const [mobileOpen, setMobileOpen] = useState(false);
    const mobileDrawerRef = useRef<HTMLDivElement | null>(null);
    const mobileTriggerRef = useRef<HTMLButtonElement | null>(null);

    const isPathActive = (path) =>
        location.pathname === path || location.pathname.startsWith(path + "/");

    const isDashActive = isPathActive("/dashboard");

    const openCmd = useCallback(() => setCmdOpen(true), []);
    const closeCmd = useCallback(() => setCmdOpen(false), []);
    const closeMobileNav = useCallback(() => {
        setMobileOpen(false);
        window.requestAnimationFrame(() => mobileTriggerRef.current?.focus());
    }, []);
    const sections = visibleNavSections(hasAnyRole, isAdminUser(isSuperAdmin, hasAnyRole));
    const activePath = activeNavPath(location.pathname, sections);

    useEffect(() => {
        const handler = (e) => {
            if ((e.metaKey || e.ctrlKey) && e.key === "k") {
                e.preventDefault();
                setCmdOpen(v => !v);
            }
        };
        document.addEventListener("keydown", handler);
        return () => document.removeEventListener("keydown", handler);
    }, []);

    useEffect(() => {
        if (!mobileOpen) return;
        document.body.classList.add("tb-mobile-nav-open");
        const onKeyDown = (event: KeyboardEvent) => {
            if (event.key === "Escape") { event.preventDefault(); closeMobileNav(); return; }
            if (event.key !== "Tab") return;
            const nodes = mobileDrawerRef.current?.querySelectorAll<HTMLElement>('a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])');
            if (!nodes?.length) return;
            const first = nodes[0];
            const last = nodes[nodes.length - 1];
            if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
            else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
        };
        document.addEventListener("keydown", onKeyDown);
        const frame = window.requestAnimationFrame(() => mobileDrawerRef.current?.querySelector<HTMLElement>("button, a[href]")?.focus());
        return () => {
            document.body.classList.remove("tb-mobile-nav-open");
            window.cancelAnimationFrame(frame);
            document.removeEventListener("keydown", onKeyDown);
        };
    }, [closeMobileNav, mobileOpen]);

    useEffect(() => setMobileOpen(false), [location.pathname]);

    return (
        <>
            <nav className="tb-nav top-nav top-nav--premium" aria-label="Main navigation">
                {/* Brand */}
                <Link to="/" className="tb-nav-brand" aria-label="License Manager home">
                    <span className="tb-nav-brand-mark" aria-hidden="true">
                        <ShieldCheck className="size-4" aria-hidden="true" />
                    </span>
                    <span className="tb-nav-brand-text">License Manager</span>
                </Link>

                <div className="flex-1" />

                {/* Right-side controls */}
                <div className="tb-nav__utilities flex items-center gap-1 ml-2 shrink-0" aria-label="Session controls">
                    {/* Command palette search trigger — pill style on wider viewports */}
                    <button
                        type="button"
                        className="tb-nav-theme-toggle w-auto gap-2 px-3 text-xs text-muted-foreground/70 transition-colors hover:bg-muted/50 rounded-lg"
                        onClick={openCmd}
                        aria-label="Search (⌘K)"
                        title="Search ⌘K"
                    >
                        <Search className="size-4" aria-hidden="true" />
                        <span className="hidden sm:inline text-xs">Search</span>
                        <kbd className="hidden rounded bg-muted/40 px-1.5 py-0.5 font-mono text-xs tracking-normal border border-border lg:inline-block">
                            ⌘K
                        </kbd>
                    </button>

                    {/* Dark mode toggle */}
                    <button
                        type="button"
                        className="tb-nav-theme-toggle"
                        onClick={toggleTheme}
                        aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
                        title={theme === "dark" ? "Light mode" : "Dark mode"}
                    >
                        <Icon name={theme === "dark" ? "sun" : "moon"} className="size-4" />
                    </button>

                    <div className="tb-nav-sep" />

                    {/* User menu */}
                    {user && (
                        <NavMenu
                            icon="person-circle"
                            label={<span style={{ maxWidth: 120, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", display: "block" }}>{user.username}</span>}
                            isActive={false}
                            end
                            items={[
                                <DropdownMenuLabel key="header" className="font-normal">
                                    <div className="text-xs text-muted-foreground">Signed in as</div>
                                    <div className="text-sm font-medium text-foreground">{user.username}</div>
                                </DropdownMenuLabel>,
                                <DropdownMenuSeparator key="div1" />,
                                <MenuItem key="profile" to="/profile" icon="person" label="Profile" active={isPathActive("/profile")} />,
                                ((isSuperAdmin && isSuperAdmin()) || (hasAnyRole && hasAnyRole(["USER_MANAGER"])))
                                    ? <MenuItem key="activity" to="/admin/activity-log" icon="journal-text" label="Activity Log" active={isPathActive("/admin/activity-log")} />
                                    : null,
                                ((isSuperAdmin && isSuperAdmin()) || (hasAnyRole && hasAnyRole(["USER_MANAGER"])))
                                    ? <MenuItem key="users" to="/admin/users" icon="shield-lock" label="Users & Roles" active={isPathActive("/admin/users")} />
                                    : null,
                                <DropdownMenuSeparator key="div2" />,
                                <MenuItem key="logout" icon="box-arrow-right" label="Sign out" danger onClick={logout} />,
                            ].filter(Boolean)}
                        />
                    )}
                    <button
                        ref={mobileTriggerRef}
                        type="button"
                        className="tb-nav-mobile-toggle"
                        aria-label={mobileOpen ? "Close navigation menu" : "Open navigation menu"}
                        aria-expanded={mobileOpen}
                        aria-controls="mobile-navigation-drawer"
                        onClick={() => setMobileOpen(open => !open)}
                        data-testid="mobile-nav-toggle"
                    >
                        <Menu className="size-5" aria-hidden="true" />
                    </button>
                </div>
            </nav>

            {mobileOpen && (
                <div className="tb-mobile-nav-layer" role="presentation">
                    <button type="button" className="tb-mobile-nav-backdrop" aria-label="Close navigation menu" onClick={closeMobileNav} />
                    <aside
                        id="mobile-navigation-drawer"
                        ref={mobileDrawerRef}
                        className="tb-mobile-nav-drawer"
                        role="dialog"
                        aria-modal="true"
                        aria-label="Main navigation"
                        data-testid="mobile-nav-drawer"
                    >
                        <div className="tb-mobile-nav-header">
                            <span className="tb-nav-brand-mark" aria-hidden="true"><ShieldCheck className="size-4" /></span>
                            <span className="tb-mobile-nav-title">License Manager</span>
                            <button type="button" className="tb-mobile-nav-close" onClick={closeMobileNav} aria-label="Close navigation menu"><X className="size-5" aria-hidden="true" /></button>
                        </div>
                        <div className="tb-mobile-nav-body">
                            <Link to="/dashboard" className={`tb-mobile-nav-link${isDashActive ? " is-active" : ""}`} onClick={closeMobileNav}><Gauge className="size-4" aria-hidden="true" /> Dashboard</Link>
                            {sections.map(group => (
                                <section className="tb-mobile-nav-group" key={group.id} aria-label={group.label}>
                                    <div className="tb-mobile-nav-group-label"><Icon name={group.icon} className="size-3.5" aria-hidden="true" />{group.label}</div>
                                    {group.items.map(item => (
                                        <Link key={item.path} to={item.href} className={`tb-mobile-nav-link${item.path === activePath ? " is-active" : ""}`} onClick={closeMobileNav}><Icon name={item.icon} className="size-4" aria-hidden="true" /> {item.label}</Link>
                                    ))}
                                </section>
                            ))}
                        </div>
                        <div className="tb-mobile-nav-footer">
                            <button type="button" className="tb-mobile-nav-utility" onClick={() => { closeMobileNav(); openCmd(); }}><Search className="size-4" aria-hidden="true" /> Search</button>
                            <Link to="/profile" className="tb-mobile-nav-utility" onClick={closeMobileNav}><Icon name="person" className="size-4" aria-hidden="true" /> Profile</Link>
                            <button type="button" className="tb-mobile-nav-utility" onClick={toggleTheme}><Icon name={theme === "dark" ? "sun" : "moon"} className="size-4" aria-hidden="true" />{theme === "dark" ? "Light mode" : "Dark mode"}</button>
                            <button type="button" className="tb-mobile-nav-utility is-danger" onClick={() => logout()}><Icon name="box-arrow-right" className="size-4" aria-hidden="true" /> Sign out</button>
                        </div>
                    </aside>
                </div>
            )}

            {cmdOpen && (
                <Suspense fallback={null}>
                    <CommandPalette open={cmdOpen} onClose={closeCmd} />
                </Suspense>
            )}
        </>
    );
}
