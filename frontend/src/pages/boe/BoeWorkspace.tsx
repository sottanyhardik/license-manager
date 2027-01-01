import { Suspense, lazy, useContext, useRef, useState } from "react";
import { Navigate } from "react-router-dom";
import { AuthContext } from "../../context/AuthContext";
import { FilterTabs, RecordDrawer, useWorkspaceMutation, useWorkspaceRoute } from "@/components/workspace";
import { PageLoader } from "@/components/LoadingFallback";
import MasterList from "../masters/MasterList";

const MasterForm = lazy(() => import("../masters/MasterForm"));

// shortcut: not in shared workspaceKeys (frozen this pass); move there when the shell owner next edits it.
const BOE_KEYS = [["entity-list", "bill-of-entries"]] as const;

/**
 * One Bill of Entry workspace for /bill-of-entries, /create and /:id/edit. The list (which already is the
 * imports view: un-invoiced BOEs by default) stays mounted; create/edit open in a drawer hosting MasterForm.
 * /bill-of-entries/:id/generate-transfer-letter is a separate, more specific route.
 */
export default function BoeWorkspace() {
    const route = useWorkspaceRoute("/bill-of-entries");
    const { hasAnyRole } = useContext(AuthContext);
    const { invalidate } = useWorkspaceMutation(BOE_KEYS);
    const [dirty, setDirty] = useState(false);
    const saved = useRef(false); // after a save MasterForm calls onSuccess then onClose: onClose does the single close, without a discard prompt

    const editing = route.mode === "create" || route.mode === "edit";
    // Writers only, as the old /create and /:id/edit routes required BOE_MANAGER.
    if (editing && !hasAnyRole(["BOE_MANAGER"])) return <Navigate to="/403" replace />;

    return (
        <>
            <FilterTabs label="Bill of Entry view" param="is_invoice" defaultValue="False"
                tabs={[{ value: "False", label: "Without invoice" }, { value: "True", label: "With invoice" }, { value: "all", label: "All" }]} />
            <MasterList workspace={{ createHref: route.createHref, openEdit: route.openEdit, openView: route.openView, onOpenRecord: route.openView, mode: route.mode, recordId: route.recordId, close: route.close }} />
            <RecordDrawer
                open={editing}
                title={route.mode === "edit" ? "Edit Bill of Entry" : "New Bill of Entry"}
                description={route.mode === "edit" ? "Update bill of entry details" : "Create a new bill of entry"}
                dirty={dirty}
                onClose={route.close}
            >
                {(requestClose) => editing && (
                    <Suspense fallback={<PageLoader />}>
                        <MasterForm
                            key={route.recordId ?? "new"}
                            isModal
                            entityName="bill-of-entries"
                            recordId={route.recordId}
                            onClose={() => (saved.current ? (saved.current = false, route.close()) : requestClose())}
                            onDirtyChange={(d) => { if (d) saved.current = false; setDirty(d); }}
                            onSuccess={() => { saved.current = true; void invalidate(); }}
                        />
                    </Suspense>
                )}
            </RecordDrawer>
        </>
    );
}
