import { useContext } from "react";
import { Navigate, useMatch, useNavigate } from "react-router-dom";

import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import LicenseLedger from "./LicenseLedger";
import LicenseLedgerDetail from "./LicenseLedgerDetail";
import { AuthContext } from "@/context/AuthContext";
import { LEDGER_ROLES, LICENSE_OVERVIEW_ROLES } from "@/routes/authorizationRoles";

/**
 * Ledger list with the licence (or licence + company) statement in a wide drawer.
 * The URLs are unchanged (/license-ledger/:licenseId[/:itemId]); the list stays mounted
 * behind the drawer, so its filters and scroll position survive opening and closing a statement.
 */
export default function LicenseLedgerWorkspace() {
    const navigate = useNavigate();
    const match = useMatch("/license-ledger/:licenseId/:itemId?");
    const { hasAnyRole } = useContext(AuthContext);
    const open = Boolean(match);

    // Statements now live in the licence workspace's Ledger tab; keep the drawer for users who can't open that page.
    if (match && hasAnyRole(LEDGER_ROLES) && hasAnyRole(LICENSE_OVERVIEW_ROLES)) {
        const { licenseId, itemId } = match.params;
        return <Navigate replace to={`/licenses/${encodeURIComponent(licenseId ?? "")}/overview?tab=ledger${itemId ? `&company=${encodeURIComponent(itemId)}` : ""}`} />;
    }

    return (
        <>
            <LicenseLedger />
            <Sheet open={open} onOpenChange={(next) => { if (!next) navigate("/license-ledger"); }}>
                <SheetContent className="w-full overflow-y-auto p-0 sm:max-w-6xl">
                    <SheetHeader className="sr-only">
                        <SheetTitle>License ledger statement</SheetTitle>
                        <SheetDescription>Transactions and running balance for the selected licence.</SheetDescription>
                    </SheetHeader>
                    {match && (
                        <LicenseLedgerDetail
                            key={`${match.params.licenseId}/${match.params.itemId ?? ""}`}
                            licenseId={match.params.licenseId}
                            itemId={match.params.itemId}
                            onClose={() => navigate("/license-ledger")}
                        />
                    )}
                </SheetContent>
            </Sheet>
        </>
    );
}
