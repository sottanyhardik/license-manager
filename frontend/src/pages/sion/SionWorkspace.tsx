import { lazy, Suspense, useContext, type ReactNode } from "react";
import { Link, Navigate, useNavigate, useParams, useSearchParams } from "react-router-dom";

import PageHeader from "@/components/PageHeader";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { AuthContext } from "@/context/AuthContext";
import { ALLOTMENT_ROLES, LICENSE_ROLES, USER_ADMIN_ROLES } from "@/routes/authorizationRoles";
import MappingReviewPanel from "./MappingReviewPanel";
import PlanningTab from "./PlanningTab";
import RuleCatalogPanel from "@/pages/reports/pivotRules/RuleCatalogPanel";

// Existing pages are reused as-is; their own routes stay reachable.
const LicensePlanningWorkspace = lazy(() => import("@/pages/planning/LicensePlanningWorkspace"));

const TABS = ["overview", "planning", "item-mapping", "allocations", "validation", "history"] as const;
type Tab = (typeof TABS)[number];
const LABELS: Record<Tab, string> = {
    overview: "Overview", planning: "Planning", "item-mapping": "Item Mapping",
    allocations: "Allocations", validation: "Validation", history: "History",
};

const Loading = () => <div className="space-y-2 p-2" role="status" aria-label="Loading"><Skeleton className="h-8 w-1/3" /><Skeleton className="h-40 w-full" /></div>;

function LinkCard({ title, body, to, note }: { title: string; body: string; to?: string; note?: string }) {
    return <Card><CardHeader className="pb-2"><h2 className="text-sm font-semibold">{title}</h2></CardHeader>
        <CardContent className="space-y-2 text-sm text-muted-foreground">
            <p>{body}</p>
            {to ? <Link className="font-medium text-primary underline-offset-2 hover:underline" to={to}>Open</Link>
                : <p className="text-xs">{note ?? "You do not have access to this area."}</p>}
        </CardContent></Card>;
}

export default function SionWorkspace() {
    const { tab } = useParams();
    const navigate = useNavigate();
    const [params] = useSearchParams();
    const licenceId = Number(params.get("licence")) || null;
    const { hasAnyRole } = useContext(AuthContext);
    if (!tab) return <Navigate to="/sion/overview" replace />;
    // The pivot classification rules now live inside Planning (one workspace); old /sion/rules links land there.
    if (tab === "rules") return <Navigate to="/sion/planning?view=pivot-rules" replace />;
    if (!(TABS as readonly string[]).includes(tab)) return <Navigate to="/sion/overview" replace />;

    const canAllot = hasAnyRole(ALLOTMENT_ROLES);
    const canLicences = hasAnyRole(LICENSE_ROLES);
    const canHistory = hasAnyRole(USER_ADMIN_ROLES);
    const panels: Record<Tab, ReactNode> = {
        overview: <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
            <LinkCard title="Planning" body="Allocation rules per SION norm: strategies, splits and CIF caps." to="/sion/planning" />
            <LinkCard title="Rules" body="Pivot classification rules: which report column each licence line falls under." to="/sion/planning?view=pivot-rules" />
            <LinkCard title="Item Mapping" body="Item names and the Item Pivot report." to="/sion/item-mapping" />
            <LinkCard title="Allocations" body="Allotments drawn from the planned quantities." to="/sion/allocations" />
            <LinkCard title="Validation" body="Explain a line: rule matches and split preview, read-only." to="/sion/validation" />
            <LinkCard title="History" body="Who changed which rule, and when." to="/sion/history" />
        </div>,
        planning: <div className="space-y-4"><PlanningTab />
            <Suspense fallback={<Loading />}><LicensePlanningWorkspace /></Suspense></div>,
        "item-mapping": <div className="space-y-4">
            {licenceId ? <MappingReviewPanel licenseId={licenceId} />
                : <p className="text-sm text-muted-foreground">Choose a licence on the <Link className="underline" to="/sion/planning">Planning tab</Link> to review its item mapping.</p>}
            <div className="grid gap-3 md:grid-cols-2">
            <LinkCard title="Item names" body="The canonical item identities that rules map to." to={canLicences ? "/masters/item-names" : undefined} />
            <LinkCard title="Item Pivot report" body="Licence lines grouped by item under the saved rules." to="/reports/item-pivot" />
            </div></div>,
        allocations: <div className="grid gap-3 md:grid-cols-2">
            <LinkCard title="Allotments" body="Create and review allotments." to={canAllot ? "/allotments" : undefined} />
        </div>,
        validation: <RuleCatalogPanel />,
        history: <div className="grid gap-3 md:grid-cols-2">
            <LinkCard title="Activity log" body="Rule changes are logged under the SION_PLANNING and PIVOT_RULE modules." to={canHistory ? "/admin/activity-log?module=PIVOT_RULE" : undefined}
                note="The activity log is limited to user administrators." />
        </div>,
    };

    return <div className="w-full space-y-4">
        <PageHeader breadcrumbs={[{ label: "Home", to: "/" }, { label: "SION" }]} title="SION workspace"
            description="Planning, rules, item mapping, allocations and validation for SION norms in one place." />
        <Tabs value={tab} onValueChange={(t) => navigate(`/sion/${t}${licenceId ? `?licence=${licenceId}` : ""}`)}>
            <TabsList aria-label="SION workspace sections">
                {TABS.map((t) => <TabsTrigger key={t} value={t}>{LABELS[t]}</TabsTrigger>)}
            </TabsList>
            <TabsContent value={tab} className="pt-4">{panels[tab as Tab]}</TabsContent>
        </Tabs>
    </div>;
}
