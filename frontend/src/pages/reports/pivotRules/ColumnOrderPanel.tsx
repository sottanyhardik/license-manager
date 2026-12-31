import { useCallback, useEffect, useMemo, useState } from "react";
import { ArrowDown, ArrowUp, Loader2, Plus, X } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { listColumnOrders, updateColumnOrder, type PivotNormColumns, type PivotRule } from "@/services/api/pivotRuleApi";
import { addColumn, blockPositions, moveItem } from "./columnOrder";

function Block({ row, first, last, known, onMove, onSaved }: {
    row: PivotNormColumns; first: boolean; last: boolean; known: string[];
    onMove: (delta: number) => void; onSaved: () => void;
}) {
    const [columns, setColumns] = useState(row.categories);
    const [draft, setDraft] = useState("");
    const [saving, setSaving] = useState(false);
    useEffect(() => setColumns(row.categories), [row.categories]);
    const dirty = columns.join("\n") !== row.categories.join("\n");

    const save = async () => {
        setSaving(true);
        try { await updateColumnOrder(row.id, { categories: columns }); toast.success(`${row.norm_scope} column order saved.`); onSaved(); }
        catch { toast.error("Could not save the column order."); } finally { setSaving(false); }
    };
    return <Card>
        <CardHeader className="flex-row items-center gap-2 pb-2">
            <h3 className="text-sm font-semibold">{row.norm_scope}</h3>
            <span className="text-xs text-muted-foreground">{columns.length} listed columns</span>
            <div className="ml-auto flex gap-1">
                <Button size="icon" variant="ghost" aria-label={`Move ${row.norm_scope} block up`} disabled={first} onClick={() => onMove(-1)}><ArrowUp className="size-4" /></Button>
                <Button size="icon" variant="ghost" aria-label={`Move ${row.norm_scope} block down`} disabled={last} onClick={() => onMove(1)}><ArrowDown className="size-4" /></Button>
            </div>
        </CardHeader>
        <CardContent className="space-y-3">
            <ol className="space-y-1">
                {columns.map((name, i) => <li key={name} className="flex items-center gap-2 rounded-md bg-muted/40 px-2 py-1 text-sm">
                    <span className="w-6 tabular-nums text-muted-foreground">{i + 1}</span><span className="flex-1 font-medium">{name}</span>
                    <Button size="icon" variant="ghost" className="size-7" aria-label={`Move ${name} up in ${row.norm_scope}`} disabled={i === 0} onClick={() => setColumns(moveItem(columns, i, -1))}><ArrowUp className="size-3.5" /></Button>
                    <Button size="icon" variant="ghost" className="size-7" aria-label={`Move ${name} down in ${row.norm_scope}`} disabled={i === columns.length - 1} onClick={() => setColumns(moveItem(columns, i, 1))}><ArrowDown className="size-3.5" /></Button>
                    <Button size="icon" variant="ghost" className="size-7 text-muted-foreground hover:text-destructive" aria-label={`Remove ${name} from ${row.norm_scope}`} onClick={() => setColumns(columns.filter((c) => c !== name))}><X className="size-3.5" /></Button>
                </li>)}
                {!columns.length && <li className="text-xs text-muted-foreground">No leading columns: every column follows its fallback order.</li>}
            </ol>
            <div className="flex gap-2">
                <Input aria-label={`Add column to ${row.norm_scope}`} list={`known-${row.id}`} placeholder="Add a column…" value={draft} onChange={(e) => setDraft(e.target.value)} />
                <datalist id={`known-${row.id}`}>{known.filter((k) => !columns.includes(k)).map((k) => <option key={k} value={k} />)}</datalist>
                <Button type="button" variant="outline" aria-label={`Add to ${row.norm_scope}`} onClick={() => { setColumns(addColumn(columns, draft)); setDraft(""); }}><Plus className="size-4" />Add</Button>
                <Button type="button" onClick={save} disabled={!dirty || saving}>{saving && <Loader2 className="size-4 animate-spin" />}Save order</Button>
            </div>
        </CardContent>
    </Card>;
}

/** Display order of the pivot columns: norm blocks top to bottom, columns left to right inside a block. */
export default function ColumnOrderPanel({ rules }: { rules: PivotRule[] }) {
    const [rows, setRows] = useState<PivotNormColumns[]>([]);
    const [loading, setLoading] = useState(true);
    const load = useCallback(async () => {
        try { setRows(await listColumnOrders()); } catch { toast.error("Could not load the column order."); } finally { setLoading(false); }
    }, []);
    useEffect(() => { void load(); }, [load]);
    const known = useMemo(() => Array.from(new Set(rules.map((r) => r.category).filter(Boolean))).sort(), [rules]);

    const moveBlock = async (index: number, delta: number) => {
        const order = moveItem(rows, index, delta);
        const positions = blockPositions(order.length);
        try {
            await Promise.all(order.map((r, i) => r.position === positions[i] ? null : updateColumnOrder(r.id, { position: positions[i] })));
            await load();
        } catch { toast.error("Could not move the block."); }
    };

    if (loading) return <div className="flex items-center justify-center gap-2 p-8 text-sm text-muted-foreground"><Loader2 className="size-4 animate-spin" />Loading column order…</div>;
    return <div className="space-y-3">
        <p className="text-sm text-muted-foreground">Each norm is one block of columns, shown top to bottom here as left to right in the pivot. Listed columns come first, in this order; any other column of the norm follows. This changes only how the pivot is laid out, never where a line is classified.</p>
        {rows.map((row, i) => <Block key={row.id} row={row} first={i === 0} last={i === rows.length - 1} known={known} onMove={(d) => moveBlock(i, d)} onSaved={load} />)}
    </div>;
}
