import { Suspense, lazy, useContext, useRef, useState } from "react";
import { Navigate } from "react-router-dom";
import { AuthContext } from "../../context/AuthContext";
import { RecordDrawer, useWorkspaceMutation, useWorkspaceRoute } from "@/components/workspace";
import { PageLoader } from "@/components/LoadingFallback";
import MasterList from "../masters/MasterList";

const MasterForm = lazy(() => import("../masters/MasterForm"));

const LICENSE_KEYS = [["entity-list", "licenses"]] as const;

/**
 * One Licenses workspace for /licenses, /licenses/create and /licenses/:id/edit. The list stays mounted; create/edit
 * open in a wide drawer hosting MasterForm. /licenses?id=<n>&tab=<t> opens that licence in the list; old /:id/overview links redirect there.
 */
export default function LicensesWorkspace() {
    const route = useWorkspaceRoute("/licenses");
    const { hasAnyRole } = useContext(AuthContext);
    const { invalidate } = useWorkspaceMutation(LICENSE_KEYS);
    const [dirty, setDirty] = useState(false);
    const saved = useRef(false); // after a save MasterForm calls onSuccess then onClose: onClose does the single close, without a discard prompt

    const editing = route.mode === "create" || route.mode === "edit";
    // Writers only, as the old /licenses/create and /:id/edit routes required LICENSE_MANAGER.
    if (editing && !hasAnyRole(["LICENSE_MANAGER"])) return <Navigate to="/403" replace />;
    // A bare /licenses/:id was never a route; the licence page is the overview.
    if (route.mode === "view") return <Navigate to={`/licenses?id=${route.recordId}${route.search ? `&${route.search.replace(/^\?/, "")}` : ""}`} replace />;

    return (
        <>
            <MasterList />
            <RecordDrawer
                open={editing}
                title={route.mode === "edit" ? "Edit License" : "New License"}
                description={route.mode === "edit" ? "Update license details" : "Create a new license"}
                className="sm:max-w-6xl"
                dirty={dirty}
                onClose={() => { setDirty(false); route.close(); }}
            >
                {(requestClose) => editing && (
                    <Suspense fallback={<PageLoader />}>
                        <MasterForm
                            key={route.recordId ?? "new"}
                            isModal
                            entityName="licenses"
                            recordId={route.recordId}
                            onClose={() => (saved.current ? (saved.current = false, setDirty(false), route.close()) : requestClose())}
                            onDirtyChange={(d) => { if (d) saved.current = false; setDirty(d); }}
                            onSuccess={() => { saved.current = true; void invalidate(); }}
                        />
                    </Suspense>
                )}
            </RecordDrawer>
        </>
    );
}
