import { ListChecks } from "lucide-react";
import { cn } from "@/lib/utils";

/** Progress bar and the Unit price / Required / Allotted / Balance figures for one allotment. */
export default function AllotmentSummaryCard({ allotment }: { allotment: Record<string, any> }) {
    const unitPrice = parseFloat(allotment.unit_value_per_unit || 0);
    const requiredQty = parseInt(allotment.required_quantity || 0);
    const requiredValue = parseFloat(allotment.required_value || 0);
    const allotedQty = parseInt(allotment.alloted_quantity || 0);
    const allotedValue = parseFloat(allotment.allotted_value || 0);
    const balanceQty = parseFloat(allotment.balanced_quantity || 0);
    const balanceValue = requiredValue - allotedValue;
    const progressPct = requiredQty > 0 ? Math.min(100, Math.round((allotedQty / requiredQty) * 100)) : 0;
    const isComplete = progressPct >= 100;
    const progressBarCls = isComplete ? 'bg-success' : progressPct >= 60 ? 'bg-primary' : 'bg-warning';
    const progressTextCls = isComplete ? 'text-success' : progressPct >= 60 ? 'text-primary' : 'text-warning';
    const statusBadgeCls = isComplete
        ? 'bg-success/10 text-success'
        : progressPct >= 60
        ? 'bg-primary/10 text-primary'
        : 'bg-warning/10 text-warning';

    return (
        <div className="mb-2 overflow-hidden rounded-lg border border-border bg-card shadow-sm">
            {/* Header */}
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border/60 px-3 py-1.5">
                <div className="flex items-center gap-2">
                    <div className="flex size-7 shrink-0 items-center justify-center rounded-md bg-primary/10 border border-primary/20">
                        <ListChecks className="size-4 text-primary" aria-hidden="true" />
                    </div>
                    <div>
                        <p className="text-xs font-bold uppercase tracking-widest text-muted-foreground">Allotment Details</p>
                        <h3 className="text-sm font-bold leading-tight tracking-tight text-foreground">{allotment.item_name}</h3>
                    </div>
                </div>
                <div className="flex items-center gap-3">
                    <div className="flex items-center gap-2">
                        <div className="h-1.5 w-24 overflow-hidden rounded-full bg-muted">
                            <div className={cn("h-full rounded-full transition-[width] duration-500", progressBarCls)} style={{ width: `${progressPct}%` }} />
                        </div>
                        <span className={cn("text-xs font-bold tabular-nums", progressTextCls)}>{progressPct}%</span>
                    </div>
                    <span className={cn("rounded-full px-2.5 py-1 text-xs font-semibold leading-none", statusBadgeCls)}>
                        {isComplete ? '✓ Complete' : 'In Progress'}
                    </span>
                </div>
            </div>

            {/* 4-column stat grid with dividers */}
            <div className="grid grid-cols-2 divide-y divide-border/40 sm:grid-cols-4 sm:divide-x sm:divide-y-0 xl:grid-cols-4">
                {/* Unit Price */}
                <div className="flex flex-col px-3 py-2">
                    <div className="mb-1 flex items-center gap-1.5">
                        <span className="size-2 shrink-0 rounded-full bg-info" />
                        <span className="text-xs font-bold uppercase tracking-widest text-muted-foreground">Unit Price</span>
                    </div>
                    <span className="text-base font-extrabold leading-none tabular-nums text-info">
                        {unitPrice.toFixed(3)}
                    </span>
                    <span className="mt-1 text-xs text-muted-foreground">USD per unit</span>
                </div>

                {/* Required */}
                <div className="flex flex-col px-3 py-2">
                    <div className="mb-1 flex items-center gap-1.5">
                        <span className="size-2 shrink-0 rounded-full bg-muted-foreground/40" />
                        <span className="text-xs font-bold uppercase tracking-widest text-muted-foreground">Required</span>
                    </div>
                    <span className="text-base font-extrabold leading-none tabular-nums text-foreground">
                        {requiredQty.toLocaleString()}
                    </span>
                    <span className="mt-1 text-xs font-semibold text-muted-foreground">
                        ${requiredValue.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                    </span>
                </div>

                {/* Allotted */}
                <div className="flex flex-col bg-success/[0.04] px-3 py-2">
                    <div className="mb-1 flex items-center gap-1.5">
                        <span className="size-2 shrink-0 rounded-full bg-success" />
                        <span className="text-xs font-bold uppercase tracking-widest text-success">Allotted</span>
                    </div>
                    <span className="text-base font-extrabold leading-none tabular-nums text-success">
                        {allotedQty.toLocaleString()}
                    </span>
                    <span className="mt-1 text-xs font-semibold text-success">
                        ${allotedValue.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                    </span>
                </div>

                {/* Balance */}
                <div className={cn("flex flex-col px-3 py-2", balanceQty <= 0 ? "bg-success/[0.06]" : "bg-primary/10")}>
                    <div className="mb-1 flex items-center gap-1.5">
                        <span className={cn("size-2 shrink-0 rounded-full", balanceQty <= 0 ? "bg-success" : "bg-primary")} />
                        <span className={cn("text-xs font-bold uppercase tracking-widest", balanceQty <= 0 ? "text-success" : "text-primary")}>Balance</span>
                    </div>
                    <span className={cn("text-base font-extrabold leading-none tabular-nums", balanceQty <= 0 ? "text-success" : "text-primary")}>
                        {balanceQty.toLocaleString()}
                    </span>
                    <span className={cn("mt-1 text-xs font-semibold", balanceQty <= 0 ? "text-success" : "text-primary")}>
                        ${balanceValue.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                        <span className="ml-1 font-normal text-muted-foreground">+$20 buf</span>
                    </span>
                </div>
            </div>
        </div>
    );

}
