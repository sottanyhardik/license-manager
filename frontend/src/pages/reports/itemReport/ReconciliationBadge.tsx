import { AlertTriangle, CheckCircle2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { formatDecimal } from "./productFormat";
import type { ProductReconciliation } from "./productTypes";

export default function ReconciliationBadge({ reconciliation }: { reconciliation: ProductReconciliation }) {
    if (reconciliation.reconciled) {
        return (
            <Badge variant="success" data-testid="reconciliation-badge">
                <CheckCircle2 aria-hidden="true" /> Reconciled with Item Pivot
            </Badge>
        );
    }
    const diffs = Object.entries(reconciliation.metrics).filter(([, m]) => m.difference !== null && Number(m.difference) !== 0);
    return (
        <div role="alert" data-testid="reconciliation-badge" className="rounded-md border border-warning/40 bg-warning/10 px-3 py-2 text-xs text-warning">
            <p className="flex items-center gap-1 font-medium"><AlertTriangle className="size-3.5" aria-hidden="true" /> Does not reconcile with Item Pivot</p>
            <ul className="mt-1 list-disc pl-5">
                {diffs.map(([metric, m]) => (
                    <li key={metric}>
                        {metric}: Item Report {formatDecimal(m.item_report)} vs Item Pivot {formatDecimal(m.item_pivot)} (difference {formatDecimal(m.difference)})
                    </li>
                ))}
            </ul>
        </div>
    );
}
