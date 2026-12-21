import { useQuery } from "@tanstack/react-query";

import { fetchLicenseReconciliation } from "@/api/planningRuleApi";

const KPI_LABELS: Array<[string, string]> = [
    ["license_total_cif", "Licence total CIF"],
    ["actual_boe_cif", "Actual BOE CIF"],
    ["actual_allotment_cif", "Actual allotment CIF"],
    ["total_actual_used_cif", "Total actual used CIF"],
    ["actual_balance_cif", "Actual balance CIF"],
    ["new_planned_cif", "New planned CIF"],
    ["total_accounted_cif", "Total accounted CIF"],
    ["final_balance_cif", "Final balance CIF"],
    ["overdrawn_cif", "Overdrawn CIF"],
];

export function LicenseReconciliationPanel({ licenseId }: { licenseId: number | null }) {
    const query = useQuery({
        queryKey: ["license-reconciliation", licenseId],
        queryFn: () => fetchLicenseReconciliation(licenseId!),
        enabled: Boolean(licenseId),
    });
    if (!licenseId) return null;
    if (query.isLoading) return <p className="text-sm text-muted-foreground">Loading reconciliation…</p>;
    if (query.isError || !query.data) return <p role="alert" className="text-sm text-destructive">Unable to load licence reconciliation.</p>;
    const { kpis, items, exceptions } = query.data;
    return <section aria-label="Licence reconciliation" className="space-y-3 rounded-lg border border-border/70 bg-card p-3">
        <h3 className="font-semibold">Reconciliation · {query.data.license_number}</h3>
        <dl className="grid grid-cols-2 gap-3 text-sm md:grid-cols-3">
            {KPI_LABELS.map(([key, label]) => <div key={key} className={key === "overdrawn_cif" && Number(kpis[key as keyof typeof kpis]) > 0 ? "text-destructive" : ""}>
                <dt className="text-xs text-muted-foreground">{label}</dt><dd className="font-medium tabular-nums">{kpis[key as keyof typeof kpis]}</dd></div>)}
        </dl>
        <div className="overflow-x-auto">
            <table className="w-full min-w-[820px] text-xs">
                <thead><tr className="border-b text-left"><th className="p-2">Item</th><th>Rule (effective from)</th><th>Planned qty</th><th>Remaining qty</th><th>Rate</th><th>Planned CIF</th><th>BOE qty / CIF</th><th>Allotment qty / CIF</th></tr></thead>
                <tbody>
                    {items.map((item) => <tr key={item.plan_id} className="border-b">
                        <td className="p-2">{item.item_name ?? "—"}</td>
                        <td>{item.rule_name ?? "—"}{item.rule_effective_from ? ` (${item.rule_effective_from})` : ""}</td>
                        <td>{item.planned_quantity}</td><td>{item.remaining_quantity}</td><td>{item.unit_price}</td><td>{item.planned_cif_fc}</td>
                        <td>{item.actual_boe_quantity} / {item.actual_boe_cif}</td><td>{item.allotment_quantity} / {item.allotment_cif}</td>
                    </tr>)}
                    {!items.length && <tr><td colSpan={8} className="p-3 text-center text-muted-foreground">No persisted plan items.</td></tr>}
                </tbody>
            </table>
        </div>
        {!!exceptions.length && <div role="alert">
            <h4 className="text-sm font-semibold text-destructive">BOE attribution exceptions ({exceptions.length})</h4>
            <ul className="mt-1 max-h-40 overflow-auto text-xs">{exceptions.map((row) => <li key={`${row.source}-${row.record_id}-${row.source_item_id}`}>
                {row.source} {row.record_number ?? row.record_id} · qty {row.quantity} · CIF {row.cif_fc} · {row.mapping_status}</li>)}</ul>
        </div>}
    </section>;
}
