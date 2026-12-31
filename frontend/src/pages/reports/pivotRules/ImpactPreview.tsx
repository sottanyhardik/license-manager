import { useEffect, useState } from "react";
import { Eye, Loader2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { previewPivotChange, type PivotImpact, type PivotPreviewRequest } from "@/services/api/pivotRuleApi";
import { apiErrorText, columnLabel, describeImpact } from "./impact";

const SHOWN_DFIAS = 8;

/** "Preview impact": which DFIAs would change pivot column if the rule were saved as it is now. */
export default function ImpactPreview({ request }: { request: PivotPreviewRequest }) {
    const [impact, setImpact] = useState<PivotImpact | null>(null);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const signature = JSON.stringify(request);
    useEffect(() => { setImpact(null); setError(""); }, [signature]); // an edit makes an earlier preview stale

    const run = async () => {
        setLoading(true); setError("");
        try { setImpact(await previewPivotChange(request)); } catch (e) { setImpact(null); setError(apiErrorText(e, "Could not preview the change.")); } finally { setLoading(false); }
    };

    return <section aria-label="Impact preview" className="space-y-2 rounded-md border p-3">
        <div className="flex flex-wrap items-center gap-2">
            <Button type="button" variant="outline" size="sm" onClick={run} disabled={loading}>
                {loading ? <Loader2 className="size-4 animate-spin" /> : <Eye className="size-4" />}Preview impact</Button>
            <span className="text-xs text-muted-foreground">Shows which DFIAs would change pivot column. Nothing is saved.</span>
        </div>
        {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
        {impact && <div role="status" className="space-y-2">
            <p className="text-sm font-medium">{describeImpact(impact)}</p>
            {impact.moves.map((m) => <div key={`${m.from}>${m.to}`} className="rounded-md bg-muted/40 p-2 text-sm">
                <p><b>{columnLabel(m.from)}</b> → <b>{columnLabel(m.to)}</b> <span className="text-muted-foreground">· {m.licences} {m.licences === 1 ? "DFIA" : "DFIAs"}, {m.lines} {m.lines === 1 ? "line" : "lines"}</span></p>
                <p className="break-words text-xs text-muted-foreground">
                    {m.licence_numbers.slice(0, SHOWN_DFIAS).join(", ")}{m.licences > Math.min(m.licence_numbers.length, SHOWN_DFIAS) ? ` and ${m.licences - Math.min(m.licence_numbers.length, SHOWN_DFIAS)} more` : ""}</p>
                {m.examples[0] && <p className="line-clamp-2 text-xs italic text-muted-foreground" title={m.examples[0].description}>e.g. {m.examples[0].hsn ? `${m.examples[0].hsn} · ` : ""}{m.examples[0].description}</p>}
            </div>)}
            {impact.truncated && <p className="text-xs text-muted-foreground">Showing the largest moves only.</p>}
        </div>}
    </section>;
}
