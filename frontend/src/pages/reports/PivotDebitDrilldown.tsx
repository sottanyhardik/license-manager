import { useEffect, useState } from "react";
import api from "../../api/axios";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";

export type DebitDrill = { license_number: string; item_name: string; import_item_ids: number[]; target_item_id: number | null };
type DebitRow = { boe_id: number; bill_of_entry_number: string; bill_of_entry_date: string | null; company: string | null; port: string | null; serial_number: number; qty: string; cif_fc: string; unit_price: string | null; matched_by: string | null; planning_target: string };
type DebitResponse = { count: number; rows: DebitRow[]; total_qty: string; total_cif_fc: string };

const fmt = (value: string, digits: number) => Number(value).toLocaleString("en-IN", { minimumFractionDigits: digits, maximumFractionDigits: digits });

/** BOE debit records behind one pivot cell; the rows sum to the cell's DEBITED QTY. */
export default function PivotDebitDrilldown({ drill, onClose }: { drill: DebitDrill | null; onClose: () => void }) {
    const [data, setData] = useState<DebitResponse | null>(null);
    const [error, setError] = useState("");
    useEffect(() => {
        setData(null); setError("");
        if (!drill) return;
        const params = new URLSearchParams({ import_item_ids: drill.import_item_ids.join(",") });
        if (drill.target_item_id != null) params.set("target_item_id", String(drill.target_item_id));
        api.get(`item-pivot/debits/?${params}`).then((r) => setData(r.data)).catch(() => setError("Could not load BOE debits."));
    }, [drill]);
    return (
        <Dialog open={!!drill} onOpenChange={(open) => !open && onClose()}>
            <DialogContent className="max-w-4xl">
                <DialogHeader><DialogTitle>BOE debits — {drill?.license_number} · {drill?.item_name}</DialogTitle></DialogHeader>
                {error ? <p role="alert" className="text-sm text-destructive">{error}</p> : !data ? <p className="text-sm text-muted-foreground">Loading…</p> : data.count === 0 ? <p className="text-sm text-muted-foreground">No BOE debits.</p> : (
                    <div className="max-h-[60vh] overflow-auto">
                        <table className="w-full text-sm" aria-label="BOE debit records">
                            <thead className="sticky top-0 bg-muted"><tr>{["BOE No", "Date", "Company", "Port", "Sr", "Mapped to", "Qty", "CIF", "Unit price"].map((h, i) => <th key={h} className={`border p-2 ${i > 5 ? "text-right" : "text-left"}`}>{h}</th>)}</tr></thead>
                            <tbody>{data.rows.map((r, i) => (
                                <tr key={`${r.boe_id}-${i}`}>
                                    <td className="border p-2 font-mono">{r.bill_of_entry_number}</td><td className="border p-2">{r.bill_of_entry_date ?? "—"}</td>
                                    <td className="border p-2">{r.company ?? "—"}</td><td className="border p-2">{r.port ?? "—"}</td><td className="border p-2">{r.serial_number}</td>
                                    <td className="border p-2">{r.planning_target}{r.matched_by === "product text" ? <span className="ml-1 text-xs text-muted-foreground">(by BOE item text)</span> : null}</td>
                                    <td className="border p-2 text-right tabular-nums">{fmt(r.qty, 3)}</td><td className="border p-2 text-right tabular-nums">{fmt(r.cif_fc, 2)}</td><td className="border p-2 text-right tabular-nums">{r.unit_price ? fmt(r.unit_price, 2) : "—"}</td>
                                </tr>))}
                            </tbody>
                            <tfoot><tr className="bg-muted font-semibold"><td colSpan={6} className="border p-2">Total ({data.count})</td><td className="border p-2 text-right tabular-nums">{fmt(data.total_qty, 3)}</td><td className="border p-2 text-right tabular-nums">{fmt(data.total_cif_fc, 2)}</td><td className="border p-2" /></tr></tfoot>
                        </table>
                    </div>
                )}
                <DialogFooter><Button variant="outline" onClick={onClose}>Close</Button></DialogFooter>
            </DialogContent>
        </Dialog>
    );
}
