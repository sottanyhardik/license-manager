import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { fetchItemPivotSnapshot } from "@/api/planningRuleApi";
import { displayDate } from "./normConfig";

const KPIS: Array<[string, string]> = [
    ["total_cif", "Total CIF"], ["actual_boe_cif", "Actual BOE CIF"], ["actual_allotment_cif", "Actual allotment CIF"],
    ["actual_balance_cif", "Actual balance CIF"], ["effective_planned_cif", "Planned CIF"], ["final_balance_cif", "Final balance CIF"],
];
const SOURCES: Record<string, string> = { SION_REPLAN: "SION replan", GLOBAL_JOB: "Global planning run", MANUAL: "Manual" };

/** Item Pivot totals stored when planning last finished for this norm (default report filters). */
export function PivotSnapshotPanel({ sionNorm }: { sionNorm: string | undefined }) {
    const query = useQuery({
        queryKey: ["item-pivot-snapshot", sionNorm],
        queryFn: () => fetchItemPivotSnapshot(sionNorm!),
        enabled: Boolean(sionNorm),
    });
    if (!sionNorm) return null;
    if (query.isLoading) return <p className="text-sm text-muted-foreground">Loading Item Pivot snapshot…</p>;
    if (query.isError) return <p role="alert" className="text-sm text-destructive">Unable to load the Item Pivot snapshot.</p>;
    const snap = query.data;
    return <section aria-label="Item Pivot snapshot" className="space-y-2 rounded-lg border border-border/70 bg-card p-3">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h3 className="font-semibold">Item Pivot snapshot · {sionNorm}</h3>
            <Link className="text-xs underline" to="/reports/item-pivot">Open live Item Pivot</Link>
        </div>
        {!snap ? <p className="text-sm text-muted-foreground">No snapshot yet. It is stored when planning finishes for this norm.</p> : <>
            <p className="text-xs text-muted-foreground">
                Generated {displayDate(snap.generated_at)} · {SOURCES[snap.source] ?? snap.source} · {snap.license_count} licences
            </p>
            <p className="text-xs text-muted-foreground">Snapshot, not live: it is stored when planning finishes and does not reflect BOE, allotment or invoice changes made since. Open the live Item Pivot for current figures.</p>
            <dl className="grid grid-cols-2 gap-3 text-sm md:grid-cols-3">
                {KPIS.map(([key, label]) => <div key={key}>
                    <dt className="text-xs text-muted-foreground">{label}</dt>
                    <dd className="font-medium tabular-nums">{snap.report.summary?.[key] ?? "—"}</dd></div>)}
            </dl>
        </>}
    </section>;
}
