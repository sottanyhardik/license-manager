import { useContext } from "react";

import LinkTabs from "@/components/workspace/LinkTabs";
import { AuthContext } from "../../context/AuthContext";
import { REPORT_CATALOG } from "../../routes/reportCatalog";

/** Report switcher shown above every /reports/* page, so reports behave as one workspace without merging their heavy screens. */
export default function ReportsNav() {
    const { hasAnyRole } = useContext(AuthContext);
    const reports = REPORT_CATALOG.filter((r) => r.path.startsWith("/reports/") && hasAnyRole(r.roles));
    if (reports.length < 2) return null;
    return <LinkTabs label="Reports" leading={{ path: "/reports", label: "All reports" }} tabs={reports} />;
}
