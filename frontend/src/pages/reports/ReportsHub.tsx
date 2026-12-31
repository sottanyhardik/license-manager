import { useContext } from "react";
import { Link } from "react-router-dom";

import PageHeader from "@/components/PageHeader";
import { AuthContext } from "../../context/AuthContext";
import { REPORT_CATALOG, type ReportEntry } from "../../routes/reportCatalog";

export default function ReportsHub() {
    const { hasAnyRole } = useContext(AuthContext);
    const groups = new Map<string, ReportEntry[]>();
    for (const report of REPORT_CATALOG) {
        if (!hasAnyRole(report.roles)) continue;
        groups.set(report.group, [...(groups.get(report.group) ?? []), report]);
    }

    return (
        <div>
            <PageHeader breadcrumbs={[{ label: "Reports" }]} title="Reports" description="Every report you have access to." />
            <div className="flex flex-col gap-6">
                {[...groups].map(([group, reports]) => (
                    <section key={group} aria-labelledby={`reports-${group}`}>
                        <h2 id={`reports-${group}`} className="mb-2 text-base font-semibold text-foreground">{group}</h2>
                        <ul className="divide-y divide-border rounded-md border border-border bg-card">
                            {reports.map(report => (
                                <li key={report.path}>
                                    <Link to={report.path} className="block px-4 py-3 hover:bg-muted/50 focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-ring/40">
                                        <span className="text-sm font-medium text-foreground">{report.label}</span>
                                        {report.description && <span className="mt-0.5 block text-xs text-muted-foreground">{report.description}</span>}
                                    </Link>
                                </li>
                            ))}
                        </ul>
                    </section>
                ))}
                {groups.size === 0 && <p className="text-sm text-muted-foreground">No reports are available for your role.</p>}
            </div>
        </div>
    );
}
