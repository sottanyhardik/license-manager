import { Suspense, lazy, useContext, useMemo, useState } from "react";
import { Navigate } from "react-router-dom";
import { AuthContext } from "../../context/AuthContext";
import { FilterTabs, RecordDrawer, useWorkspaceMutation, useWorkspaceRoute, workspaceKeys } from "@/components/workspace";
import { PageLoader } from "@/components/LoadingFallback";
import MasterList from "../masters/MasterList";
import TradeViewDrawer from "../masters/TradeViewDrawer";

const TradeForm = lazy(() => import("../TradeForm"));

/**
 * One Trades workspace for /trades, /trades/create, /trades/:id/edit and /trades/:id.
 * The list stays mounted underneath (filters + pagination live in the query string, which every transition keeps);
 * create/edit open in a drawer, a plain /trades/:id opens the read-only TradeViewDrawer.
 */
export default function TradesWorkspace() {
    const base = useWorkspaceRoute("/trades");
    // useWorkspaceRoute returns a fresh object each render; keep a stable one for memoised consumers.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    const route = useMemo(() => base, [base.mode, base.recordId, base.search]);
    const { hasAnyRole } = useContext(AuthContext);
    const canWrite = hasAnyRole(["TRADE_MANAGER"]);
    const [dirty, setDirty] = useState(false);
    const { invalidate } = useWorkspaceMutation(workspaceKeys.trades);

    // Writers only: viewers are bounced before the list mounts (as AllotmentsRoute does).
    if ((route.mode === "create" || route.mode === "edit") && !canWrite) return <Navigate to="/403" replace />;

    // A non-numeric id (/trades/abc) is no record: back to the list instead of requesting trades/NaN/.
    if (route.mode === "view" && Number.isNaN(Number(route.recordId))) return <Navigate to={`/trades${route.search}`} replace />;

    const editing = route.mode === "create" || route.mode === "edit";
    return (
        <>
            <FilterTabs label="Trade direction" param="direction" defaultValue=""
                tabs={[{ value: "", label: "All" }, { value: "PURCHASE", label: "Purchase" }, { value: "SALE", label: "Sale" }]} />
            <MasterList workspace={route} />
            <RecordDrawer
                open={editing}
                title={route.mode === "edit" ? "Edit Trade" : "New Trade"}
                description={route.mode === "edit" ? "Update trade details" : "Create a new trade transaction"}
                dirty={dirty}
                onClose={() => { setDirty(false); route.close(); }}
            >
                {(requestClose) => editing && (
                    <Suspense fallback={<PageLoader />}>
                        <TradeForm
                            key={route.recordId ?? "new"}
                            recordId={route.recordId}
                            onClose={requestClose}
                            onDirtyChange={setDirty}
                            onOpenTrade={route.openEdit}
                            onSaved={() => { setDirty(false); void invalidate(); route.close(); }}
                        />
                    </Suspense>
                )}
            </RecordDrawer>
            <TradeViewDrawer
                tradeId={route.mode === "view" ? Number(route.recordId) : null}
                canWrite={canWrite}
                onClose={route.close}
                onEdit={route.openEdit}
            />
        </>
    );
}
