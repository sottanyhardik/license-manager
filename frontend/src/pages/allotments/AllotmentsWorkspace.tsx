import { useContext } from "react";
import { Navigate } from "react-router-dom";
import { AuthContext } from "../../context/AuthContext";
import { useWorkspaceRoute } from "@/components/workspace";
import MasterList from "../masters/MasterList";

/**
 * Allotments workspace for /allotments, /allotments/create and /allotments/:id/edit.
 * The list (with its existing create/edit drawer) stays mounted; the shared shell header gives it Refresh + KPI.
 * Create/edit need ALLOTMENT_MANAGER: viewers are bounced to /403 before the list mounts.
 * /allotments/:id/allocate is a separate route (AllotmentAction, mounted unchanged).
 */
export default function AllotmentsWorkspace() {
    const route = useWorkspaceRoute("/allotments");
    const { hasAnyRole } = useContext(AuthContext);
    if ((route.mode === "create" || route.mode === "edit") && !hasAnyRole(["ALLOTMENT_MANAGER"])) return <Navigate to="/403" replace />;
    // A bare /allotments/:id opens the read-only details drawer (MasterList); edit stays at /:id/edit.
    return <MasterList workspace={{ createHref: route.createHref, openEdit: route.openEdit, openView: route.openView, onOpenRecord: route.openView, mode: route.mode, recordId: route.recordId, close: route.close }} />;
}
