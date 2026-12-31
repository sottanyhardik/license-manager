import type { PivotImpact } from "@/services/api/pivotRuleApi";
import { columnLabel, describeImpact } from "./impact";

const SHOWN_DFIAS = 8;

/** The result of a preview: the headline, then each from -> to move with its DFIAs and an example line. */
export default function ImpactSummary({ impact }: { impact: PivotImpact }) {
    return <div role="status" className="space-y-2">
        <p className="text-sm font-medium">{describeImpact(impact)}</p>
        {impact.moves.map((m) => {
            const shown = Math.min(m.licence_numbers.length, SHOWN_DFIAS);
            return <div key={`${m.from}>${m.to}`} className="rounded-md bg-muted/40 p-2 text-sm">
                <p><b>{columnLabel(m.from)}</b> → <b>{columnLabel(m.to)}</b> <span className="text-muted-foreground">· {m.licences} {m.licences === 1 ? "DFIA" : "DFIAs"}, {m.lines} {m.lines === 1 ? "line" : "lines"}</span></p>
                <p className="break-words text-xs text-muted-foreground">{m.licence_numbers.slice(0, SHOWN_DFIAS).join(", ")}{m.licences > shown ? ` and ${m.licences - shown} more` : ""}</p>
                {m.examples[0] && <p className="line-clamp-2 text-xs italic text-muted-foreground" title={m.examples[0].description}>e.g. {m.examples[0].hsn ? `${m.examples[0].hsn} · ` : ""}{m.examples[0].description}</p>}
            </div>;
        })}
        {impact.truncated && <p className="text-xs text-muted-foreground">Showing the largest moves only.</p>}
    </div>;
}
