import { useState } from "react";
import { Loader2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { explainLine, type SionExplainResult } from "@/services/api/sionRuleApi";

const NORMS = ["E1", "E5", "E126", "E132"];
const DECIMAL = /^\d+(\.\d+)?$/;

/** Read-only: shows which planning rules and pivot column a licence line hits, plus the split preview. */
export default function RuleCatalogPanel({ defaultNorm = "E132" }: { defaultNorm?: string }) {
    const [f, setF] = useState({ norm: defaultNorm || "E132", hs_code: "", description: "", quantity: "", cif: "" });
    const [res, setRes] = useState<SionExplainResult | null>(null);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");
    const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });

    const run = async () => {
        if ((f.quantity && !DECIMAL.test(f.quantity)) || (f.cif && !DECIMAL.test(f.cif))) { setError("Quantity and CIF must be plain numbers."); return; }
        setBusy(true); setError("");
        try {
            setRes(await explainLine({ norm: f.norm, hs_code: f.hs_code, description: f.description, quantity: f.quantity || null, cif: f.cif || null }));
        } catch (e: unknown) {
            setRes(null);
            const d = (e as { response?: { status?: number; data?: { detail?: string } } }).response;
            setError(d?.status === 403 ? "You do not have permission to explain lines." : d?.data?.detail ?? "Could not explain the line.");
        } finally { setBusy(false); }
    };

    return <Card>
        <CardHeader className="pb-2"><h2 className="text-sm font-semibold">Explain a line</h2>
            <p className="text-xs text-muted-foreground">Read-only. Shows the planning rules that match and the pivot column a line lands in. Nothing is saved.</p></CardHeader>
        <CardContent className="space-y-3">
            <div className="grid gap-2 sm:grid-cols-[110px_130px_1fr_120px_120px_auto]">
                <select aria-label="Explain norm" className="h-9 rounded-md border bg-background px-2 text-sm" value={f.norm} onChange={set("norm")}>
                    {NORMS.map((n) => <option key={n} value={n}>{n}</option>)}
                </select>
                <Input aria-label="Explain HSN" placeholder="HSN code" value={f.hs_code} onChange={set("hs_code")} />
                <Input aria-label="Explain description" placeholder="Item description" value={f.description} onChange={set("description")} />
                <Input aria-label="Explain quantity" inputMode="decimal" placeholder="Qty (3dp)" value={f.quantity} onChange={set("quantity")} />
                <Input aria-label="Explain CIF" inputMode="decimal" placeholder="CIF (2dp)" value={f.cif} onChange={set("cif")} />
                <Button type="button" onClick={run} disabled={busy}>{busy && <Loader2 className="size-4 animate-spin" />}Explain</Button>
            </div>
            {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
            {res && <div role="status" className="space-y-2 rounded-md bg-muted/50 px-3 py-2 text-sm">
                <p>Pivot: {res.pivot?.category ? <>goes to <b>{res.pivot.category}</b></> : res.pivot?.outcome === "AMBIGUOUS" ? <>ambiguous, left for review</> : <>no rule matches</>}</p>
                <p>Planning: {res.planning.length === 0 ? "no rule matches" : res.planning.map((p) =>
                    <Badge key={p.rule_id} variant="secondary" className="mr-1">#{p.rule_id} {p.name} · {p.strategy}</Badge>)}</p>
                {res.split_preview.length > 0 && <table className="text-xs">
                    <thead><tr className="text-left text-muted-foreground"><th className="pr-4">Item</th><th className="pr-4">%</th><th className="pr-4">Qty</th><th>CIF</th></tr></thead>
                    <tbody>{res.split_preview.map((s) => <tr key={s.item}><td className="pr-4">{s.item}</td><td className="pr-4">{s.percentage}</td><td className="pr-4">{s.quantity ?? "—"}</td><td>{s.cif ?? "—"}</td></tr>)}</tbody>
                </table>}
            </div>}
        </CardContent>
    </Card>;
}
