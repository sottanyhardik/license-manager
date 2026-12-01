import { useQuery } from "@tanstack/react-query";
import { TriangleAlert } from "lucide-react";

import { boeApi } from "@/api";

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
    return (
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
    );
}
