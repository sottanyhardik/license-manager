import { useState } from "react";
import { toast } from "sonner";

import api from "@/api/axios";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { getErrorMessage } from "@/utils/errorUtils";
import { useReconTabQuery } from "./useReconTabQuery";
import ReconPagination from "./ReconPagination";
import { fmtList, pick, type ReconRow } from "./reconciliationHelpers";

type StaleCachedBalanceRow = ReconRow & {
    import_item_id?: number | string;
    license_id?: number | string | null;
    license_number?: string;
    sr_number_label?: string;
};

function formatDecimal(value: unknown): string {
    if (value === null || value === undefined || value === "") return "—";
    return String(value);
}

function statusLabel(status: unknown): string {
    const value = String(status ?? "").toUpperCase();
    if (value === "INCOMPLETE") return "Source incomplete";
    if (value === "VERIFIED_ZERO") return "Verified zero";
    if (value === "VERIFIED_SOURCE_ROWS") return "Verified source rows";
    if (value === "COMPLETE") return "Source complete";
    if (value === "UNKNOWN") return "Source unknown";
    return value || "—";
}

function discrepancyDifference(row: ReconRow, key: string): string {
    const discrepancies = pick(row, "discrepancies");
    if (!discrepancies || typeof discrepancies !== "object") return "—";
    const entry = (discrepancies as Record<string, unknown>)[key];
    if (!entry || typeof entry !== "object") return "—";
    return formatDecimal((entry as { difference?: unknown }).difference);
}

function evidenceText(value: unknown): string {
    if (!value || typeof value !== "object") return fmtList(value);
    return Object.entries(value as Record<string, unknown>)
        .map(([key, raw]) => `${key}: ${fmtList(raw)}`)
        .join("; ") || "—";
}

export default function StaleCachedBalancesTab() {
    const { data, malformed, isLoading, isError, error, pagination, refetch } = useReconTabQuery(
        "stale-cached-balances",
        "reconciliation/stale-cached-balances/",
    );
    const [runningId, setRunningId] = useState<number | string | null>(null);
    const [dryRunResult, setDryRunResult] = useState<Record<string, unknown> | null>(null);

    const dryRun = async (row: StaleCachedBalanceRow) => {
        const importItemId = pick(row, "import_item_id", "license_item_id");
        if (!importItemId) return;
        setRunningId(importItemId as number | string);
        try {
            const { data: result } = await api.post("reconciliation/reconcile-cached-balance/", { import_item_id: importItemId, dry_run: true });
            setDryRunResult(result as Record<string, unknown>);
            toast.success("Dry-run reconciliation completed. Review the dry-run evidence before applying any correction.");
            await refetch();
        } catch (err) {
            toast.error(getErrorMessage(err));
        } finally {
            setRunningId(null);
        }
    };

    if (isError) {
        return <p className="p-4 text-sm text-destructive">{getErrorMessage(error)}</p>;
    }

    if (isLoading) {
        return (
            <div className="space-y-2 p-3" aria-busy="true" aria-label="Loading stale cached balances queue">
                <Skeleton className="h-8 w-full" />
                <Skeleton className="h-8 w-full" />
                <Skeleton className="h-8 w-3/4" />
            </div>
        );
    }

    if (malformed) {
        return (
            <div className="space-y-3 p-4 text-sm text-destructive">
                <p>Stale cached balances response could not be displayed safely.</p>
                <Button type="button" variant="outline" size="sm" onClick={refetch}>
                    Retry stale cached balances queue
                </Button>
            </div>
        );
    }

    const rows = data ?? [];
    if (rows.length === 0) {
        return (
            <div className="px-6 py-14 text-center">
                <p className="text-sm font-semibold text-foreground">No stale cached balance exceptions found</p>
                <p className="mt-1 text-xs text-muted-foreground">Stored availability matches the canonical reconciliation snapshot for the current queue.</p>
            </div>
        );
    }

    return (
        <>
            {dryRunResult && (
                <div className="mb-3 rounded-md border border-border bg-muted/30 p-3 text-sm" role="region" aria-label="Cached balance dry-run evidence">
                    <p className="font-medium text-foreground">Dry-run evidence</p>
                    <div className="mt-2 grid gap-2 sm:grid-cols-2">
                        <div><span className="font-medium text-muted-foreground">Before</span><span className="ml-2">{evidenceText(pick(dryRunResult, "before"))}</span></div>
                        <div><span className="font-medium text-muted-foreground">After</span><span className="ml-2">{evidenceText(pick(dryRunResult, "after"))}</span></div>
                        <div><span className="font-medium text-muted-foreground">Warnings</span><span className="ml-2">{evidenceText(pick(dryRunResult, "warnings"))}</span></div>
                        <div><span className="font-medium text-muted-foreground">Discrepancies</span><span className="ml-2">{evidenceText(pick(dryRunResult, "discrepancies"))}</span></div>
                    </div>
                </div>
            )}
            <div className="app-data-table table-responsive-mobile" role="region" aria-label="Stale cached balances queue" tabIndex={0}>
                <table className="table table-hover">
                    <thead>
                        <tr>
                            <th scope="col">Licence</th>
                            <th scope="col">Import Item</th>
                            <th scope="col">Canonical Product</th>
                            <th scope="col">HSN</th>
                            <th scope="col" className="text-right">Original Qty</th>
                            <th scope="col" className="text-right">Debited Qty</th>
                            <th scope="col" className="text-right">Allotted Qty</th>
                            <th scope="col" className="text-right">Direct-Sale Qty</th>
                            <th scope="col" className="text-right">Stored Qty</th>
                            <th scope="col" className="text-right">Canonical Qty</th>
                            <th scope="col" className="text-right">Difference</th>
                            <th scope="col">Source Status</th>
                            <th scope="col">Warnings</th>
                            <th scope="col">Action</th>
                        </tr>
                    </thead>
                    <tbody>
                        {rows.map((raw, index) => {
                            const row = raw as StaleCachedBalanceRow;
                            const importItemId = pick(row, "import_item_id", "license_item_id");
                            const licenceNumber = String(pick(row, "license_number", "licence_number") ?? "—");
                            const srLabel = String(pick(row, "sr_number_label", "sr_number", "import_item_id") ?? "—");
                            const rowKey = String(pick(row, "id") ?? importItemId ?? index);
                            const running = runningId === importItemId;
                            return (
                                <tr key={rowKey}>
                                    <td data-label="Licence">{licenceNumber}</td>
                                    <td data-label="Import Item">SR {srLabel}</td>
                                    <td data-label="Canonical Product">{String(pick(row, "canonical_item_name", "product", "description") ?? "—")}</td>
                                    <td data-label="HSN">{String(pick(row, "hsn", "hs_code") ?? "—")}</td>
                                    <td data-label="Original Qty" className="text-right tabular-nums">{formatDecimal(pick(row, "original_quantity"))}</td>
                                    <td data-label="Debited Qty" className="text-right tabular-nums">{formatDecimal(pick(row, "verified_debited_quantity"))}</td>
                                    <td data-label="Allotted Qty" className="text-right tabular-nums">{formatDecimal(pick(row, "outstanding_allotted_quantity"))}</td>
                                    <td data-label="Direct-Sale Qty" className="text-right tabular-nums">{formatDecimal(pick(row, "verified_direct_sale_quantity"))}</td>
                                    <td data-label="Stored Qty" className="text-right tabular-nums">{formatDecimal(pick(row, "stored_available_quantity"))}</td>
                                    <td data-label="Canonical Qty" className="text-right tabular-nums">{formatDecimal(pick(row, "canonical_available_quantity"))}</td>
                                    <td data-label="Difference" className="text-right tabular-nums">{discrepancyDifference(row, "stored_available_quantity")}</td>
                                    <td data-label="Source Status">{statusLabel(pick(row, "source_completeness", "direct_sale_source_status"))}</td>
                                    <td data-label="Warnings">{evidenceText(pick(row, "warnings"))}</td>
                                    <td data-label="Action">
                                        <Button
                                            type="button"
                                            variant="outline"
                                            size="sm"
                                            disabled={!importItemId || running}
                                            aria-label={`Dry run cached balance reconciliation for ${licenceNumber} SR ${srLabel}`}
                                            onClick={() => dryRun(row)}
                                        >
                                            {running ? "Running…" : "Dry run"}
                                        </Button>
                                    </td>
                                </tr>
                            );
                        })}
                    </tbody>
                </table>
            </div>
            <ReconPagination pagination={pagination} />
        </>
    );
}
