import { useContext } from "react";
import { Link, useLocation } from "react-router-dom";

import { cn } from "@/lib/utils";
import { AuthContext } from "../../context/AuthContext";
import { REPORT_CATALOG } from "../../routes/reportCatalog";

/** Report switcher shown above every /reports/* page, so reports behave as one workspace without merging their heavy screens. */
export default function ReportsNav() {
    const { hasAnyRole } = useContext(AuthContext);
    const { pathname } = useLocation();
    const reports = REPORT_CATALOG.filter((r) => r.path.startsWith("/reports/") && hasAnyRole(r.roles));
    if (reports.length < 2) return null;
    return (
        <nav aria-label="Reports" className="mb-3 flex gap-1 overflow-x-auto border-b border-border pb-2">
            <Link to="/reports" className="shrink-0 rounded-md px-2.5 py-1 text-sm text-muted-foreground hover:bg-accent">All reports</Link>
            {reports.map((r) => (
                <Link key={r.path} to={r.path} aria-current={pathname === r.path ? "page" : undefined}
                    className={cn("shrink-0 rounded-md px-2.5 py-1 text-sm hover:bg-accent", pathname === r.path && "bg-accent font-medium")}>
                    {r.label}
                </Link>
            ))}
        </nav>
    );
}
