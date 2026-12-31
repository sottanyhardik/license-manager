import { LEDGER_ROLES, REPORT_ROLES } from "./authorizationRoles";

export interface ReportEntry {
    path: string;
    label: string;
    group: string;
    /** Only where the report page itself states what it does. */
    description?: string;
    roles: string[];
}

// Every report the app can open, with the roles its route requires (see AppRoutes REPORT_ROUTES).
// The /reports hub renders this list, so a report cannot exist without being discoverable.
export const REPORT_CATALOG: ReportEntry[] = [
    { group: "Licence analysis", path: "/reports/item-pivot", label: "Item Pivot Report", roles: REPORT_ROLES },
    { group: "Licence analysis", path: "/reports/item-report", label: "Item Report", roles: REPORT_ROLES },
    { group: "Licence analysis", path: "/reports/planned-report", label: "Planned Report", roles: REPORT_ROLES },
    { group: "Licence analysis", path: "/reports/license-purchase-profit", label: "Purchase & Profit Report", roles: REPORT_ROLES },
    { group: "Licence lists and exports", path: "/reports/expiring-licenses", label: "Expiring Licenses", description: "Export licenses expiring within the specified number of days", roles: REPORT_ROLES },
    { group: "Licence lists and exports", path: "/reports/active-licenses", label: "Active Licenses", description: "Export all active licenses from today minus the selected lookback period onward", roles: REPORT_ROLES },
    { group: "Licence lists and exports", path: "/reports/download-license", label: "Download License", description: "Export per-license balance summaries as Excel", roles: REPORT_ROLES },
    { group: "Licence lists and exports", path: "/license-ledger/download-requests", label: "License Downloads", roles: LEDGER_ROLES },
    { group: "SION norms (Parle)", path: "/reports/parle/sion-e1", label: "SION Norm E1", roles: REPORT_ROLES },
    { group: "SION norms (Parle)", path: "/reports/parle/sion-e5", label: "SION Norm E5", roles: REPORT_ROLES },
    { group: "SION norms (Parle)", path: "/reports/parle/sion-e126", label: "SION Norm E126", roles: REPORT_ROLES },
    { group: "SION norms (Parle)", path: "/reports/parle/sion-e132", label: "SION Norm E132", roles: REPORT_ROLES },
];
