import { Link, useLocation } from "react-router-dom";

import { cn } from "@/lib/utils";

export interface LinkTab { path: string; label: string }

/** Tab-style strip of real links for sibling screens that keep their own routes (reports, master entities). */
export default function LinkTabs({ label, tabs, leading }: { label: string; tabs: LinkTab[]; leading?: LinkTab }) {
    const { pathname } = useLocation();
    const cls = "shrink-0 rounded-md px-2.5 py-1 text-sm hover:bg-accent";
    return (
        <nav aria-label={label} className="mb-3 flex gap-1 overflow-x-auto border-b border-border pb-2">
            {leading && <Link to={leading.path} className={cn(cls, "text-muted-foreground")}>{leading.label}</Link>}
            {tabs.map((t) => {
                const active = pathname === t.path || pathname.startsWith(t.path + "/");
                return <Link key={t.path} to={t.path} aria-current={active ? "page" : undefined} className={cn(cls, active && "bg-accent font-medium")}>{t.label}</Link>;
            })}
        </nav>
    );
}
