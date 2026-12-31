import { useContext } from "react";
import { useIsFetching, useQueryClient } from "@tanstack/react-query";
import { useLocation, useNavigate } from "react-router-dom";
import { WorkspaceShell } from "@/components/workspace";
import { AuthContext } from "@/context/AuthContext";
import { RECONCILIATION_READ_ROLES, RECONCILIATION_WRITE_ROLES } from "@/routes/authorizationRoles";
import ReconciliationPanel from "../ReconciliationPanel";
import ReconciliationIssues from "../ReconciliationIssues";

const PATHS = { queues: "/reconciliation", issues: "/reconciliation-issues" } as const;
type Tab = keyof typeof PATHS;

/**
 * One Reconciliation workspace for /reconciliation (work queues) and /reconciliation-issues (read-only issues).
 * Both URLs stay real routes and just preselect the tab; the shell owns the header and Refresh.
 */
export default function ReconciliationWorkspace() {
    const tab: Tab = useLocation().pathname.startsWith(PATHS.issues) ? "issues" : "queues";
    const { hasAnyRole } = useContext(AuthContext);
    const navigate = useNavigate();
    const queryClient = useQueryClient();
    const fetching = useIsFetching({ queryKey: ["reconciliation"] }) > 0;

    return (
        <WorkspaceShell
            title="Reconciliation"
            description="Find and fix mismatches between Bills of Entry and trade invoices."
            onRefresh={() => void queryClient.invalidateQueries({ queryKey: ["reconciliation"] })}
            refreshing={fetching}
            tabs={[
                { id: "queues", label: "Work queues", visible: hasAnyRole(RECONCILIATION_WRITE_ROLES) },
                { id: "issues", label: "Issues (read-only)", visible: hasAnyRole(RECONCILIATION_READ_ROLES) },
            ]}
            activeTab={tab}
            onTabChange={(id) => navigate(PATHS[id as Tab], { replace: true })}
        >
            {tab === "queues" ? <ReconciliationPanel embedded /> : <ReconciliationIssues embedded />}
        </WorkspaceShell>
    );
}
