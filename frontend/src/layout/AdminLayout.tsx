import { useNavigate } from "react-router-dom";
import { useContext, useState } from "react";
import { AuthContext } from "../context/AuthContext";
import { REPORT_ROLES } from "../routes/authorizationRoles";
import { usePageTitle } from "../hooks/usePageTitle";
import AppHeader from "../components/AppHeader";
import TaskFAB from "../components/TaskFAB";
import ParsingStatusDisplay from "../components/ParsingStatusDisplay";
import Icon from "@/components/Icon";

const QUICK_ACTIONS = [
    { to: "/licenses/create",        label: "New License",   icon: "plus-circle-fill",   primary: true, roles: ["LICENSE_MANAGER"] },
    { to: "/allotments/create",      label: "New Allotment", icon: "box-seam",           roles: ["ALLOTMENT_MANAGER"] },
    { to: "/bill-of-entries/create", label: "New BOE",       icon: "receipt",            roles: ["BOE_MANAGER"] },
    { to: "/reports/item-pivot",     label: "Reports",       icon: "graph-up-arrow",     roles: REPORT_ROLES },
];

export default function AdminLayout({ children }) {
    const navigate = useNavigate();
    const { hasAnyRole } = useContext(AuthContext);
    const quickActions = QUICK_ACTIONS.filter(a => hasAnyRole(a.roles));
    const [isInIframe] = useState(() => {
        if (typeof window === "undefined") return false;
        try { return window.self !== window.top; } catch { return true; }
    });
    usePageTitle();

    return (
        <div className="app-shell app-shell--admin flex min-h-screen flex-col bg-background">
            {!isInIframe && <AppHeader />}

            <main id="main-content" className="app-shell__main flex-1 overflow-y-auto" tabIndex={-1}>
                <div
                    className={[
                        "app-shell__content app-shell__content--admin page-enter mx-auto w-full max-w-[100%]",
                        isInIframe ? "px-5 py-4" : "container-fluid",
                    ].join(" ")}
                >
                    {/* ARIA live region for form validation announcements */}
                    <div
                        id="form-announcements"
                        role="status"
                        aria-live="polite"
                        aria-atomic="true"
                        className="visually-hidden"
                    />
                    {children}
                </div>
            </main>

            {!isInIframe && (
                <footer
                    className="app-shell__quick-actions sticky bottom-0 z-40 border-t border-border/60 bg-card/95 backdrop-blur-sm"
                    aria-label="Quick actions and status"
                    style={{ minHeight: 44 }}
                >
                    <div className="flex flex-col gap-2 px-4 py-2">
                        {/* Parsing status display */}
                        <ParsingStatusDisplay />

                        {/* Quick actions row */}
                        <div className="flex h-full items-center justify-between">
                            {/* Quick-create actions */}
                            <div className="flex items-center gap-1.5">
                                {quickActions.map(a => (
                                    <button
                                        key={a.to}
                                        type="button"
                                        aria-label={a.label}
                                        onClick={() => navigate(a.to)}
                                        className={[
                                            "inline-flex h-8 items-center gap-2 rounded-lg px-3 text-xs font-semibold transition-all duration-150 shadow-sm",
                                            a.primary
                                                ? "bg-primary text-primary-foreground hover:bg-primary/90 hover:shadow active:scale-[0.97]"
                                                : "border border-border bg-card text-foreground hover:bg-accent hover:text-accent-foreground hover:shadow",
                                        ].join(" ")}
                                    >
                                        <Icon name={a.icon} className="size-4" aria-hidden="true" />
                                        <span className="footer-action-label">{a.label}</span>
                                    </button>
                                ))}
                            </div>
                            {/* Subtle meta text */}
                            <span className="hidden text-xs text-muted-foreground sm:block">
                                License Manager
                            </span>
                        </div>
                    </div>
                </footer>
            )}

            {!isInIframe && <TaskFAB bottomOffset={44} />}
        </div>
    );
}
