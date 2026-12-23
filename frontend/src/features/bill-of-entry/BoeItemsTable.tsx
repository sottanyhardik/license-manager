import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw, TriangleAlert } from "lucide-react";
import { toast } from "sonner";

import { boeApi } from "@/api";
import api from "@/api/axios";
import { Button } from "@/components/ui/button";

import DetailTable from "@/components/primitives/DetailTable";
import { cn } from "@/lib/utils";
import { qk } from "@/lib/queryKeys";
import { openLicenseCopyPdf } from "@/utils/licenseCopyPdf";

import { fmtFc2, fmtInr, fmtQty } from "./format";
import type { BoeDetailRow, BoeListItem } from "./types";

export function BoeImportItemsTab({ item }: { item: BoeListItem }) {
    const rows = item.item_details ?? [];
    const query = useQuery({
        queryKey: qk.boes.detail(item.id),
        queryFn: () => boeApi.fetchBOE<BoeListItem>(item.id),
        enabled: rows.some((row) => row.approved_item_names === undefined),
        staleTime: 30_000,
    });
    return <BoeItemsTable rows={query.data?.item_details ?? rows} />;
}

/**
 * Shows approved names alongside the original description and existing debit fields.
 */
export function BoeItemsTable({ rows }: { rows: BoeDetailRow[] }) {
    const qc = useQueryClient();
    const fetchOwner = useMutation({
        mutationFn: (licenseId: number) => api.post(`license-actions/${licenseId}/fetch-ownership/`),
        onSuccess: () => {
            toast.success("Current owner updated from DGFT");
            qc.invalidateQueries({ queryKey: qk.boes.all });
        },
        onError: () => toast.error("Could not fetch the current owner from DGFT"),
    });
    // Sequential: DGFT rate-limits, and each call already retries on its own.
    const fetchAll = useMutation({
        mutationFn: async (licenseIds: number[]) => {
            let failed = 0;
            for (const id of licenseIds) {
                try { await api.post(`license-actions/${id}/fetch-ownership/`); } catch { failed++; }
            }
            return { total: licenseIds.length, failed };
        },
        onSuccess: ({ total, failed }) => {
            (failed ? toast.error : toast.success)(`DGFT transfer status updated for ${total - failed}/${total} licences`);
            qc.invalidateQueries({ queryKey: qk.boes.all });
        },
    });
    const licenseIds = [...new Set(rows.map((r) => r.license_id).filter((id): id is number => !!id))];
    return (
        <>
            {licenseIds.length > 1 && (
                <div className="mb-2 flex justify-end">
                    <Button type="button" variant="outline" size="sm" disabled={fetchAll.isPending} onClick={() => fetchAll.mutate(licenseIds)}>
                        <RefreshCw className={cn("size-3.5", fetchAll.isPending && "animate-spin")} aria-hidden="true" />
                        {fetchAll.isPending ? "Fetching…" : `Fetch all DGFT transfer status (${licenseIds.length})`}
                    </Button>
                </div>
            )}
        <DetailTable
            columns={[
                { key: 'is_dispute', label: '', nowrap: true, width: 28,
                    render: (v, row) => row.is_dispute
                        ? <span title="Not found in latest ledger upload — dispute" className="text-destructive text-sm"><TriangleAlert className="size-4" aria-hidden="true" /></span>
                        : null },
                { key: 'license_number',   label: 'License',   bold: true, nowrap: true,
                    render: (v, row) => v && row.license_id ? (
                        <button
                            type="button"
                            onClick={() => openLicenseCopyPdf(row.license_id, v)}
                            className={cn(row.is_dispute ? 'text-destructive' : 'text-primary', 'hover:underline underline-offset-2 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring', 'cursor-pointer')}
                            title="Open License Copy PDF"
                            aria-label={`Open License Copy PDF for ${v}`}
                        >
                            {v}
                        </button>
                    ) : (
                        <span className={cn(row.is_dispute ? 'text-destructive' : 'text-primary')}>{v || '—'}</span>
                    ) },
                { key: 'item_description', label: 'Item',
                    render: (value, row) => (
                        <div>
                            {row.approved_item_names?.length === 1 ? (
                                <div className="font-medium">{row.approved_item_names[0].name}</div>
                            ) : row.approved_item_names && (
                                <div className="text-xs text-amber-700">
                                    {row.approved_item_names.length ? "Conflicting Item Names" : "Canonical Item Name unresolved"}
                                </div>
                            )}
                            <div className="text-muted-foreground">{value || '—'}</div>
                        </div>
                    ) },
                { key: 'exporter_name',    label: 'Exporter',
                    render: v => v ? String(v) : '—' },
                { key: 'current_owner',    label: 'Current Owner',
                    render: (v, row) => (
                        <div className="flex items-center gap-1">
                            <span>{v ? String(v) : '—'}</span>
                            {row.license_id ? (
                                <Button type="button" variant="ghost" size="icon" className="size-6"
                                    title="Fetch current owner from DGFT" aria-label={`Fetch current owner for ${row.license_number ?? 'licence'}`}
                                    disabled={fetchOwner.isPending && fetchOwner.variables === row.license_id}
                                    onClick={() => fetchOwner.mutate(row.license_id as number)}>
                                    <RefreshCw className="size-3.5" aria-hidden="true" />
                                </Button>
                            ) : null}
                        </div>
                    ) },
                { key: 'file_transfer_status', label: 'DGFT Transfer',
                    render: v => v ? String(v) : '—' },
                { key: 'hs_code',          label: 'HS Code',   nowrap: true,
                    render: v => v ? <code>{v}</code> : '—' },
                { key: 'qty',              label: 'Qty',       align: 'right', nowrap: true,
                    render: v => fmtQty(v) },
                { key: 'cif_fc',           label: 'CIF (FC)',  align: 'right', nowrap: true,
                    render: v => fmtFc2(v) },
                { key: 'cif_inr',          label: 'CIF (INR)', align: 'right', nowrap: true, bold: true,
                    render: v => fmtInr(v) },
            ]}
            rows={rows}
            rowStyle={row => row.is_dispute ? { background: 'var(--tb-danger-soft)' } : undefined}
        />
        </>
    );
}
