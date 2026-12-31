import { Fragment, useContext, useMemo, useState } from "react";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { AlertTriangle, ChevronRight, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { AuthContext } from "@/context/AuthContext";
import { useLicenseOverviewItems } from "./useLicenseOverviewItems";
import { useLicenseDetail } from "./useLicenseDetail";
import ItemNameTags from "./ItemNameTags";
import ConditionTypeSelect from "./ConditionTypeSelect";
import ItemUsageDetail from "./ItemUsageDetail";
import ExportItemsTable from "./ExportItemsTable";
import { extractApiError, fmtNum, sortRows, type SortState } from "./licenseOverviewHelpers";
import SortableHeader from "./SortableHeader";
import type { LicenseOverviewItemRow } from "./types";

interface ItemsTabProps {
    licenseId: string | number | undefined;
    isActive: boolean;
}

type SortKey = keyof LicenseOverviewItemRow;

/**
 * Items tab — one row per import item's balance breakdown, from
 * `GET /licenses/<id>/overview-items/`. `balance_qty`/`balance_cif` here are
 * a NEW, display-only figure (`total - debited - allotted`) that is
 * intentionally distinct from the "available"/"balance" figures shown
 * elsewhere (e.g. the license accordion row) — see `types.ts`.
 *
 * Row count is small (per-item, not per-BOE), so this always renders as a
 * plain table with client-side sort — no cards-vs-table threshold needed.
 */
export default function ItemsTab({ licenseId, isActive }: ItemsTabProps) {
    const { data, isLoading, isError, error } = useLicenseOverviewItems(licenseId, isActive);
    const { hasRole } = useContext(AuthContext);
    const canEdit = hasRole("LICENSE_MANAGER");
    // Item names and marking are not in the overview-items payload; they come from the licence record.
    const detail = useLicenseDetail(licenseId, isActive);
    const detailItems = useMemo(() => new Map((detail.data?.import_license ?? []).map((it) => [it.id, it])), [detail.data]);
    const [openUsageId, setOpenUsageId] = useState<number | null>(null);
    const [sort, setSort] = useState<SortState<SortKey>>({ key: null, direction: "asc" });

    const handleSort = (key: SortKey) => {
        setSort((prev) => ({
            key,
            direction: prev.key === key && prev.direction === "asc" ? "desc" : "asc",
        }));
    };

    const rows = useMemo(
        () => sortRows(data?.rows ?? [], sort, (row, key) => row[key] as string | number | null),
        [data, sort]
    );
    const footerTotals = data?.footer_totals;
    const effectiveBalance = (row: LicenseOverviewItemRow) => row.effective_balance_cif ?? row.balance_cif;

    if (!isActive) return null;

    if (isLoading) {
        return (
            <div className="flex items-center justify-center gap-2 py-16 text-sm text-muted-foreground">
                <Loader2 className="size-4 animate-spin" /> Loading items…
            </div>
        );
    }

    if (isError) {
        return (
            <Alert variant="destructive">
                <AlertTriangle className="size-4" />
                <AlertDescription>{extractApiError(error, "Failed to load items.")}</AlertDescription>
            </Alert>
        );
    }

    return (
        <>
        <Table label="Licence import items" maxHeight="calc(100vh - 15rem)" className="min-w-[1440px]">
                <TableHeader className="uppercase tracking-wide">
                    <TableRow>
                        <TableHead scope="col" className="w-8"><span className="sr-only">Usage</span></TableHead>
                        <SortableHeader label="Product Description" sortKey="description" activeKey={sort.key} direction={sort.direction} onSort={handleSort} />
                        <TableHead scope="col">Item Names</TableHead>
                        <TableHead scope="col">Marking</TableHead>
                        <SortableHeader label="HSN Code" sortKey="hs_code" activeKey={sort.key} direction={sort.direction} onSort={handleSort} />
                        <SortableHeader label="Unit" sortKey="unit" activeKey={sort.key} direction={sort.direction} onSort={handleSort} />
                        <SortableHeader label="Total Qty" sortKey="total_qty" activeKey={sort.key} direction={sort.direction} onSort={handleSort} align="right" />
                        <SortableHeader label="Total CIF" sortKey="total_cif" activeKey={sort.key} direction={sort.direction} onSort={handleSort} align="right" />
                        <SortableHeader label="Debited Qty" sortKey="debited_qty" activeKey={sort.key} direction={sort.direction} onSort={handleSort} align="right" />
                        <SortableHeader label="Debited CIF" sortKey="debited_cif" activeKey={sort.key} direction={sort.direction} onSort={handleSort} align="right" />
                        <SortableHeader label="Allotted Qty" sortKey="allotted_qty" activeKey={sort.key} direction={sort.direction} onSort={handleSort} align="right" />
                        <SortableHeader label="Allotted CIF" sortKey="allotted_cif" activeKey={sort.key} direction={sort.direction} onSort={handleSort} align="right" />
                        <SortableHeader label="Balance Qty" sortKey="balance_qty" activeKey={sort.key} direction={sort.direction} onSort={handleSort} align="right" />
                        <SortableHeader label="Balance CIF" sortKey="effective_balance_cif" activeKey={sort.key} direction={sort.direction} onSort={handleSort} align="right" />
                    </TableRow>
                </TableHeader>
                <TableBody>
                    {rows.length === 0 && (
                        <TableRow>
                            <TableCell colSpan={14} className="px-3 py-6 text-center text-muted-foreground">
                                No import items on this licence.
                            </TableCell>
                        </TableRow>
                    )}
                    {rows.map((row) => {
                        const usageOpen = openUsageId === row.id;
                        return (
                        <Fragment key={row.id}>
                        <TableRow>
                            <TableCell>
                                <button type="button" aria-expanded={usageOpen} aria-label={`Usage of ${row.description ?? `item ${row.id}`}`} onClick={() => setOpenUsageId(usageOpen ? null : row.id)} className="cursor-pointer">
                                    <ChevronRight className={cn("size-4 transition-transform", usageOpen && "rotate-90")} aria-hidden="true" />
                                </button>
                            </TableCell>
                            <TableCell className="max-w-[280px] truncate" title={row.description ?? ""}>{row.description ?? "—"}</TableCell>
                            <TableCell>
                                {detailItems.get(row.id) && licenseId !== undefined
                                    ? <ItemNameTags licenseId={licenseId} item={detailItems.get(row.id)!} normClass={detail.data?.get_norm_class} canEdit={canEdit} />
                                    : "—"}
                            </TableCell>
                            <TableCell>
                                {detailItems.get(row.id) && licenseId !== undefined
                                    ? <ConditionTypeSelect licenseId={licenseId} item={detailItems.get(row.id)!} canEdit={canEdit} />
                                    : "—"}
                            </TableCell>
                            <TableCell>{row.hs_code ?? "—"}</TableCell>
                            <TableCell>{row.unit ?? "—"}</TableCell>
                            <TableCell numeric>{fmtNum(row.total_qty)}</TableCell>
                            <TableCell numeric>{fmtNum(row.total_cif)}</TableCell>
                            <TableCell numeric>{fmtNum(row.debited_qty)}</TableCell>
                            <TableCell numeric>{fmtNum(row.debited_cif)}</TableCell>
                            <TableCell numeric>{fmtNum(row.allotted_qty)}</TableCell>
                            <TableCell numeric>{fmtNum(row.allotted_cif)}</TableCell>
                            <TableCell numeric className="font-medium">{fmtNum(row.balance_qty)}</TableCell>
                            <TableCell numeric className="font-medium" title={row.balance_cif_source === "LICENSE" ? "Licence-level CIF" : "Individual item CIF"}>{fmtNum(effectiveBalance(row))}</TableCell>
                        </TableRow>
                        {usageOpen && licenseId !== undefined && (
                            <TableRow>
                                <TableCell colSpan={14}><div className="sticky left-0 w-[calc(100vw-6rem)] max-w-full"><ItemUsageDetail licenseId={licenseId} itemId={row.id} type="import" /></div></TableCell>
                            </TableRow>
                        )}
                        </Fragment>
                        );
                    })}
                </TableBody>
                {footerTotals && (
                    <tfoot className="border-t-2 border-border bg-muted/40 text-sm font-semibold">
                        <TableRow>
                            <TableCell colSpan={7} className="px-3 py-2">Total</TableCell>
                            <TableCell data-column-id="total-cif" className="px-3 py-2 text-right tabular-nums">{fmtNum(footerTotals.total_cif ?? 0)}</TableCell>
                            <TableCell />
                            <TableCell data-column-id="debited-cif" className="px-3 py-2 text-right tabular-nums">{fmtNum(footerTotals.debited_cif ?? 0)}</TableCell>
                            <TableCell />
                            <TableCell data-column-id="allotted-cif" className="px-3 py-2 text-right tabular-nums">{fmtNum(footerTotals.allotted_cif ?? 0)}</TableCell>
                            <TableCell />
                            <TableCell data-column-id="effective-balance-cif" className="px-3 py-2 text-right tabular-nums">{fmtNum(footerTotals.actual_effective_balance_cif ?? footerTotals.balance_cif ?? 0)}</TableCell>
                        </TableRow>
                    </tfoot>
                )}
            </Table>
        {licenseId !== undefined && <ExportItemsTable licenseId={licenseId} isActive={isActive} />}
        </>
    );
}
