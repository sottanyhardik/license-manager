import { Skeleton } from "@/components/ui/skeleton";
import Money from "./Money";
import type { WorkspaceSummary } from "./types";

function Kpi({ label, children, hint }: { label: string; children: React.ReactNode; hint?: string }) {
    return (
        <div className="rounded-md border border-border bg-card px-3 py-2 min-w-[8rem]">
            <div className="text-xs text-muted-foreground">{label}{hint && <span className="ml-1 italic">({hint})</span>}</div>
            <div className="text-lg font-semibold tabular-nums">{children}</div>
        </div>
    );
}

export default function KpiBar({ summary, loading }: { summary?: WorkspaceSummary; loading: boolean }) {
    if (loading && !summary) {
        return <div className="flex gap-2" aria-busy="true">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-14 w-32" />)}</div>;
    }
    if (!summary) return null;
    return (
        <section aria-label="BOE summary" className="flex flex-wrap gap-2">
            <Kpi label="Total BOEs">{summary.total_boes}</Kpi>
            <Kpi label="Total CIF (FC)"><Money value={summary.total_cif_fc} /></Kpi>
            <Kpi label="Total quantity" hint="mixed units"><Money value={summary.total_quantity} /></Kpi>
            <Kpi label="Matched">{summary.matched}</Kpi>
            <Kpi label="Unmatched">{summary.unmatched}</Kpi>
            <Kpi label="Pending">{summary.pending}</Kpi>
            <div className="flex items-center text-xs text-muted-foreground px-2">
                External: {summary.external} · Hidden: {summary.hidden}
            </div>
        </section>
    );
}
