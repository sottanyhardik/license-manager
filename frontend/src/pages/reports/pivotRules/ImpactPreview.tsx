import { useEffect, useState } from "react";
import { Eye, Loader2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { previewPivotChange, type PivotImpact, type PivotPreviewRequest } from "@/services/api/pivotRuleApi";
import { apiErrorText } from "./impact";
import ImpactSummary from "./ImpactSummary";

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
        {impact && <ImpactSummary impact={impact} />}
    </section>;
}
