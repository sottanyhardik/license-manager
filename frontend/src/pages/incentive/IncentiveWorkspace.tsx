import { useContext, useRef, useState } from "react";
import { Navigate } from "react-router-dom";
import { AuthContext } from "../../context/AuthContext";
import { RecordDrawer, useWorkspaceMutation, useWorkspaceRoute } from "@/components/workspace";
import MasterList from "../masters/MasterList";
import MasterForm from "../masters/MasterForm";

const KEYS = [["entity-list", "incentive-licenses"]] as const;

/**
 * One Incentive licences workspace for /incentive-licenses, /create and /:id/edit.
 * The list stays mounted (filters/pagination live in the query string); create/edit open in a drawer
 * hosting MasterForm. Viewers on create/edit are bounced to /403 before the list mounts.
 * Exports: no export view exists in the app today, so nothing is folded in (see workspace-architecture.md).
 */
export default function IncentiveWorkspace() {
    const route = useWorkspaceRoute("/incentive-licenses");
    const { hasAnyRole } = useContext(AuthContext);
    const { invalidate } = useWorkspaceMutation(KEYS);
    const [dirty, setDirty] = useState(false);
    const saved = useRef(false); // after a save MasterForm calls onSuccess then onClose: onClose does the single close, without a discard prompt
    // Bare /:id is the read-only details drawer (MasterList), edit stays at /:id/edit.
    const editing = route.mode === "create" || route.mode === "edit";
    if (editing && !hasAnyRole(["INCENTIVE_LICENSE_MANAGER"])) return <Navigate to="/403" replace />;

    const isCreate = route.mode === "create";
    return (
        <>
            <MasterList workspace={{ createHref: route.createHref, openEdit: route.openEdit, openView: route.openView, onOpenRecord: route.openView, mode: route.mode, recordId: route.recordId, close: route.close }} />
            <RecordDrawer
                open={editing}
                title={isCreate ? "New Incentive License" : "Edit Incentive License"}
                description={isCreate ? "Create a new incentive license" : "Update incentive license details"}
                dirty={dirty}
                onClose={route.close}
            >
                {(requestClose) => editing && (
                    <MasterForm
                        key={route.recordId ?? "new"}
                        isModal
                        entityName="incentive-licenses"
                        recordId={route.recordId}
                        onClose={() => (saved.current ? (saved.current = false, route.close()) : requestClose())}
                        onDirtyChange={(d) => { if (d) saved.current = false; setDirty(d); }}
                        onSuccess={() => { saved.current = true; void invalidate(); }}
                    />
                )}
            </RecordDrawer>
        </>
    );
}
