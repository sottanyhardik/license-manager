import { useCallback, useEffect, useState } from "react";
import { ArrowDown, ArrowUp } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { createColumnOrder, getEffectiveColumns, listColumnOrders, updateColumnOrder, type EffectiveColumn } from "@/services/api/pivotRuleApi";

/**
 * The norm's Item Pivot / Item Report column order as the report lays it out. Planning-rule outputs lead, in rule
 * priority (reorder them on the Rules tab); columns no rule outputs keep a stored order that is edited here.
 * `version` changes whenever the rules do, so this list follows a reorder without a reload.
 */
export default function PivotColumnsTab({ norm, version }: { norm: string; version: string }) {
    const [columns, setColumns] = useState<EffectiveColumn[]>([]);
    const [loading, setLoading] = useState(true);
    const [busy, setBusy] = useState(false);

    const load = useCallback(async () => {
        if (!norm) return;
        try { setColumns(await getEffectiveColumns(norm)); } catch { toast.error("Could not load the column order."); } finally { setLoading(false); }
    }, [norm]);
    useEffect(() => { setLoading(true); void load(); }, [load, version]);

    const loose = columns.filter((c) => c.source === "stored_column");
    const moveLoose = async (name: string, delta: number) => {
        const names = loose.map((c) => c.name), from = names.indexOf(name), to = from + delta;
        if (busy || to < 0 || to >= names.length) return;
        names.splice(to, 0, names.splice(from, 1)[0]);
        setBusy(true);
        try {
            const row = (await listColumnOrders()).find((r) => r.norm_scope === norm);
            const ruled = (row?.categories ?? []).filter((c) => !names.includes(c));
            const categories = [...ruled, ...names];
            if (row) await updateColumnOrder(row.id, { categories }); else await createColumnOrder({ norm_scope: norm, position: 1000, categories });
            toast.success("Column order saved. The Item Pivot and Item Report follow it.");
            await load();
        } catch { toast.error("Could not save the column order."); } finally { setBusy(false); }
    };

    return <section className="rounded-xl border bg-card p-4" aria-label={`${norm} pivot columns`}>
        <h3 className="font-semibold">{norm} columns <span className="text-sm font-normal text-muted-foreground">{columns.length} listed</span></h3>
        <p className="mt-1 text-sm text-muted-foreground">One order for the Item Pivot and Item Report. Columns set by a planning rule move when you reorder the rules; the others are ordered here, after them.</p>
        {loading ? <p className="mt-3 text-sm text-muted-foreground" role="status">Loading…</p> : !columns.length ? <p className="mt-3 text-sm text-muted-foreground">No columns are listed for this norm yet.</p> :
            <ol className="mt-3 space-y-1.5">{columns.map((c, i) => {
                const li = loose.findIndex((l) => l.name === c.name);
                return <li key={c.name} className="flex items-center gap-3 rounded-md bg-muted/40 px-3 py-2 text-sm">
                    <span className="w-5 text-muted-foreground">{i + 1}</span>
                    <span className="font-medium">{c.name}</span>
                    {c.source === "planning_rule"
                        ? <span className="rounded-full bg-primary/10 px-2 py-0.5 text-xs text-primary">Planning rule: {c.rule_name}</span>
                        : <span className="rounded-full bg-muted px-2 py-0.5 text-xs text-muted-foreground">No planning rule</span>}
                    {c.source === "stored_column" && <span className="ml-auto flex gap-1">
                        <Button size="icon" variant="ghost" aria-label={`Move ${c.name} up`} disabled={busy || li <= 0} onClick={() => void moveLoose(c.name, -1)}><ArrowUp className="size-4" /></Button>
                        <Button size="icon" variant="ghost" aria-label={`Move ${c.name} down`} disabled={busy || li >= loose.length - 1} onClick={() => void moveLoose(c.name, 1)}><ArrowDown className="size-4" /></Button>
                    </span>}
                </li>;
            })}</ol>}
    </section>;
}
