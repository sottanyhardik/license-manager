import type { PivotColumnLayout } from "@/services/api/pivotRuleApi";
import { describeLayout } from "./impact";

/** Left-to-right pivot columns now and after the change, for each norm whose layout differs. */
export default function ColumnLayoutSummary({ layout }: { layout: PivotColumnLayout }) {
    const orderChanged = layout.norm_order_before.join("|") !== layout.norm_order_after.join("|");
    return <div role="status" className="space-y-2">
        <p className="text-sm font-medium">{describeLayout(layout)}</p>
        {orderChanged && <div className="rounded-md bg-muted/40 p-2 text-sm">
            <p className="text-xs text-muted-foreground">Norm blocks, left to right</p>
            <p><span className="text-muted-foreground">Now:</span> {layout.norm_order_before.join(" · ")}</p>
            <p><span className="text-muted-foreground">After:</span> <b>{layout.norm_order_after.join(" · ")}</b></p>
        </div>}
        {layout.norms.map((n) => <div key={n.norm} className="rounded-md bg-muted/40 p-2 text-sm">
            <p className="font-medium">{n.norm}</p>
            <p className="break-words text-xs"><span className="text-muted-foreground">Now:</span> {n.before.join(" · ")}</p>
            <p className="break-words text-xs"><span className="text-muted-foreground">After:</span> {n.after.map((c, i) => <span key={c}>{i ? " · " : ""}{n.moved.includes(c) ? <b>{c}</b> : c}</span>)}</p>
        </div>)}
    </div>;
}
