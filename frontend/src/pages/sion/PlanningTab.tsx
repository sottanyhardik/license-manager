import { useCallback, useContext, useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { AuthContext } from "@/context/AuthContext";
import { fetchLicenseList } from "@/services/api/licenseApi";
import { autoPlanLicense } from "@/services/api/planningRuleApi";
import { getImportItemDataset, getPlanOverview, getPlanViews, type ImportItemDataset, type PlanGroupBy, type PlanOverview, type PlanViews } from "./sionPlanApi";

type LicenceOption = { id: number; license_number: string };
const GROUPS: { key: PlanGroupBy; label: string }[] = [
    { key: "licence", label: "Licence" }, { key: "export_item", label: "Export item" },
    { key: "import_item", label: "Import item" }, { key: "rule", label: "Rule" },
];
const WARNINGS: Record<string, string> = {
    NO_EXPORT_MANIFEST: "This licence has no export items, so no SION can be resolved.",
    MULTI_SION: "This licence spans more than one SION; each is shown separately.",
    NO_SION_NORMS: "Export items exist but none is linked to a SION norm.",
};
const CMP_LABEL = { SAME: "Saved plan matches engine", DIFFERENT: "Saved plan differs from engine", NOT_SAVED: "No saved plan" } as const;

const errText = (e: unknown, fallback: string) =>
    (e as { response?: { status?: number; data?: { detail?: string } } })?.response?.status === 403
        ? "You do not have permission for this action." : (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail ?? fallback;

/** Licence-first planning: engine plan beside the saved plan. Read-only except Auto plan (existing API). */
export default function PlanningTab() {
    const { hasAnyRole } = useContext(AuthContext);
    const canPlan = hasAnyRole(["LICENSE_MANAGER"]);
    const [search, setSearch] = useState("");
    const [options, setOptions] = useState<LicenceOption[]>([]);
    const [params, setParams] = useSearchParams();
    // The chosen licence lives in ?licence= so the Item Mapping tab can reuse it.
    const licenceId = Number(params.get("licence")) || null;
    const [overview, setOverview] = useState<PlanOverview | null>(null);
    const [dataset, setDataset] = useState<ImportItemDataset | null>(null);
    const [error, setError] = useState("");
    const [busy, setBusy] = useState(false);
    const [groupBy, setGroupBy] = useState<PlanGroupBy>("licence");
    const [views, setViews] = useState<PlanViews | null>(null);
    const [confirm, setConfirm] = useState(false);
    const [planning, setPlanning] = useState(false);

    const find = async () => {
        setError("");
        try {
            const d = await fetchLicenseList({ search, page_size: 20 });
            setOptions((d.results ?? d) as LicenceOption[]);
        } catch (e) { setError(errText(e, "Could not search licences.")); }
    };

    const load = useCallback(async (id: number) => {
        setBusy(true); setError("");
        try { const [o, d] = await Promise.all([getPlanOverview(id), getImportItemDataset(id)]); setOverview(o); setDataset(d); }
        catch (e) { setOverview(null); setDataset(null); setError(errText(e, "Could not load the plan overview.")); }
        finally { setBusy(false); }
    }, []);

    const licenceNumber = overview?.license.license_number;
    useEffect(() => {
        if (!licenceNumber) { setViews(null); return; }
        let live = true;
        getPlanViews({ group_by: groupBy, license_number: licenceNumber })
            .then((v) => { if (live) setViews(v); }).catch(() => { if (live) setViews(null); });
        return () => { live = false; };
    }, [groupBy, licenceNumber, overview]);

    const pick = (v: string) => {
        setOverview(null); setDataset(null);
        setParams(v ? { licence: v } : {}, { replace: true });
    };
    useEffect(() => { if (licenceId) void load(licenceId); }, [licenceId, load]);

    const runAutoPlan = async () => {
        if (!licenceId) return;
        setPlanning(true);
        try {
            const r = await autoPlanLicense(licenceId);
            toast.success(r.message || "Licence planning has completed.");
            setConfirm(false);
            await load(licenceId);
        } catch (e) { toast.error(errText(e, "Failed to auto-plan licence.")); setConfirm(false); }
        finally { setPlanning(false); }
    };

    return <Card>
        <CardHeader className="pb-2"><h2 className="text-sm font-semibold">Licence plan</h2>
            <p className="text-xs text-muted-foreground">Pick a licence to compare what the planning engine proposes with the plan saved on it. Planning does not create an allotment or use licence balance.</p></CardHeader>
        <CardContent className="space-y-4">
            <div className="flex flex-wrap items-center gap-2">
                <Input aria-label="Search licences" className="w-56" placeholder="Licence number" value={search}
                    onChange={(e) => setSearch(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") void find(); }} />
                <Button variant="outline" onClick={() => void find()}>Find</Button>
                <select aria-label="Licence" className="h-9 rounded-md border bg-background px-2 text-sm" value={licenceId ?? ""} onChange={(e) => pick(e.target.value)}>
                    <option value="">Select licence</option>
                    {licenceId && !options.some((o) => o.id === licenceId) && <option value={licenceId}>{overview?.license.license_number ?? `Licence ${licenceId}`}</option>}
                    {options.map((o) => <option key={o.id} value={o.id}>{o.license_number}</option>)}
                </select>
                {canPlan && <Button disabled={!licenceId || planning} onClick={() => setConfirm(true)}>Auto plan</Button>}
            </div>
            {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
            {busy && <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="size-4 animate-spin" />Loading plan</p>}

            {overview && <>
                {overview.warnings.map((w) => <p key={w} role="status" className="rounded-md border px-3 py-2 text-sm">{WARNINGS[w] ?? w}</p>)}
                {overview.sions.map((s) => <section key={s.norm} aria-label={`SION ${s.norm}`} className="space-y-2">
                    <div className="flex flex-wrap items-center gap-2">
                        <h3 className="text-sm font-semibold">{s.norm}</h3>
                        <Badge variant="outline">{CMP_LABEL[s.engine_vs_saved]}</Badge>
                        {s.engine_error && <span role="alert" className="text-xs text-destructive">Engine unavailable: {s.engine_error}</span>}
                    </div>
                    <p className="text-xs text-muted-foreground">Rules: {s.rules.length ? s.rules.map((r) => `${r.name} (p${r.priority}, ${r.outcome.replace("_", " ").toLowerCase()})`).join("; ") : "none"}</p>
                    <div className="overflow-x-auto">
                        <table className="w-full text-left text-xs">
                            <caption className="sr-only">Import item dataset for {s.norm}</caption>
                            <thead><tr>{["Import item", "HSN", "Mapping", "Rule", "Target", "Eligible qty / CIF", "Planned qty / CIF", "Allotted qty", "Remaining qty", "Status"]
                                .map((h) => <th key={h} scope="col" className="p-1">{h}</th>)}</tr></thead>
                            <tbody>{(dataset?.rows ?? []).filter((r) => r.sion === s.norm).map((r, i) => <tr key={`${r.import_item_id}-${r.plan_id ?? `e${i}`}`} data-plan-id={r.plan_id ?? undefined} className="border-t align-top">
                                <td className="p-1">{r.import_item || `#${r.import_item_id}`}</td>
                                <td className="p-1">{r.import_hsn || "-"}</td>
                                <td className="p-1">{r.mapping_status && <Badge variant="outline">{r.mapping_status.replace("_", " ")}</Badge>}</td>
                                <td className="p-1">{r.rule_name ?? "-"}</td>
                                <td className="p-1">{r.target_item || "Unassigned"}</td>
                                <td className="p-1">{r.eligible_quantity} / {r.eligible_cif}</td>
                                <td className="p-1">{r.planned_quantity} / {r.planned_cif}</td>
                                <td className="p-1">{r.allotted_quantity}</td>
                                <td className="p-1">{r.remaining_quantity}</td>
                                <td className="p-1"><Badge variant="outline">{r.plan_status === "PLANNED" ? "Planned" : "Not saved"}</Badge></td>
                            </tr>)}</tbody>
                        </table>
                    </div>
                </section>)}
                <section aria-label="Plan views" className="space-y-2">
                    <div role="group" aria-label="Group saved plan by" className="flex flex-wrap gap-2">
                        {GROUPS.map((g) => <Button key={g.key} size="sm" variant={groupBy === g.key ? "default" : "outline"} aria-pressed={groupBy === g.key} onClick={() => setGroupBy(g.key)}>{g.label}</Button>)}
                    </div>
                    {views && <>
                        <p className="text-xs text-muted-foreground">Saved plan total: {views.summary.lines} lines, qty {views.summary.planned_quantity}, allotted {views.summary.allotted_quantity}, remaining {views.summary.remaining_quantity}, CIF {views.summary.planned_cif_fc}</p>
                        <ul className="space-y-0.5 text-xs">{views.results.map((r, i) => <li key={i}>
                            {String(r.license_number ?? r.name ?? r.description ?? r.sion_id ?? `Group ${i + 1}`)}: {String(r.lines)} lines, qty {String(r.planned_quantity)}, allotted {String(r.allotted_quantity)}, remaining {String(r.remaining_quantity)}, CIF {String(r.planned_cif_fc)}</li>)}</ul>
                    </>}
                </section>
            </>}
        </CardContent>
        <Dialog open={confirm} onOpenChange={(o) => { if (!planning) setConfirm(o); }}>
            <DialogContent>
                <DialogHeader><DialogTitle>Auto plan this licence?</DialogTitle>
                    <DialogDescription>This replaces the saved plan on this licence with the engine plan. It creates no allotment and uses no licence balance.</DialogDescription></DialogHeader>
                <DialogFooter>
                    <Button variant="outline" disabled={planning} onClick={() => setConfirm(false)}>Cancel</Button>
                    <Button disabled={planning} onClick={() => void runAutoPlan()}>{planning ? "Planning" : "Replace saved plan"}</Button>
                </DialogFooter>
            </DialogContent>
        </Dialog>
    </Card>;
}
