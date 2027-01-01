import { Fragment } from "react";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import { formatIndianNumber } from "@/utils/numberFormatter";
import { formatDate } from "@/utils/dateFormatter";
import type { LicenseSummaryRow } from "../LicensePurchaseProfitReport";

/** One dynamic item column's debit figures — `qty` is a physical quantity
 * (kg), never currency; `cif`/`bill` are money (USD / INR respectively). */
export type ItemMatrixCell = { qty: number; cif: number; bill: number };

/** A license row from the existing License Summary table, extended with its
 * per-Import-Item-Name debit figures. Never recomputed client-side — always
 * read verbatim off `reportData.item_matrix.rows[i]`. */
export type ItemMatrixRow = LicenseSummaryRow & { items: Record<string, ItemMatrixCell> };

/** Grand-total figures for the 6 static numeric columns (Purchase Amount
 * through Trade Balance ($)) — the SAME `summary`-derived totals the License
 * Summary table's own footer/StatCards show, threaded down as a prop
 * rather than recomputed here. */
export type ItemMatrixStaticTotals = {
    purchaseAmount: unknown;
    purchaseUsd: unknown;
    saleAmount: unknown;
    saleUsd: unknown;
    profitLoss: unknown;
    tradeBalanceUsd: unknown;
};

export interface ItemUtilizationMatrixProps {
    headers: string[];
    rows: ItemMatrixRow[];
    totals: Record<string, ItemMatrixCell>;
    staticTotals: ItemMatrixStaticTotals;
}

const EMPTY_CELL: ItemMatrixCell = { qty: 0, cif: 0, bill: 0 };

function toNum(value: unknown): number {
    const num = Number(value);
    return Number.isFinite(num) ? num : 0;
}

function money(value: unknown): string {
    return formatIndianNumber(toNum(value), 2);
}

/** Physical quantity (e.g. kg) — deliberately NOT run through the money
 * formatter above; this is a quantity, not currency. */
function qty(value: unknown): string {
    return toNum(value).toLocaleString("en-IN", { minimumFractionDigits: 3, maximumFractionDigits: 3 });
}

/**
 * Pivot-style matrix showing, per qualifying license, how much of each
 * purchased Import Item has been debited on the trade ledger (SALE-direction
 * lines). Rendered entirely from `reportData.item_matrix` — no client-side
 * aggregation of any kind; the grand-total row reads `totals` verbatim.
 *
 * Follows `ItemPivotReport.tsx`'s grouped 2-row sticky-header pattern (one
 * `<th colSpan={3}>` per item, sticky `<thead>`/first column) and
 * `ItemReportTable.tsx`'s sticky `<tfoot>` grand-total pattern.
 */
export default function ItemUtilizationMatrix({ headers, rows, totals, staticTotals }: ItemUtilizationMatrixProps) {
    if (headers.length === 0) {
        return (
            <Card>
                <div className="border-b border-border px-4 py-3">
                    <h2 className="mb-0 text-sm font-semibold">Item Utilization Matrix</h2>
                </div>
                <CardContent className="py-10 text-center text-muted-foreground">
                    No import items to display
                </CardContent>
            </Card>
        );
    }

    return (
        <Card className="mt-6">
            <div className="border-b border-border px-4 py-3">
                <h2 className="mb-0 text-sm font-semibold">Item Utilization Matrix</h2>
            </div>
            <CardContent className="p-0">
                <Table label="Item utilisation matrix" maxHeight="70vh">
                        <TableHeader className="z-20 uppercase tracking-wide">
                            <TableRow>
                                <TableHead rowSpan={2} scope="col" className="sticky left-0 z-30 bg-muted px-3 py-2 text-left text-xs font-semibold text-muted-foreground">License No.</TableHead>
                                <TableHead rowSpan={2} scope="col" className="bg-muted px-3 py-2 text-left text-xs font-semibold text-muted-foreground">License Date</TableHead>
                                <TableHead rowSpan={2} scope="col" className="bg-muted px-3 py-2 text-left text-xs font-semibold text-muted-foreground">Expiry Date</TableHead>
                                <TableHead rowSpan={2} scope="col" className="bg-muted px-3 py-2 text-left text-xs font-semibold text-muted-foreground">Exporter</TableHead>
                                <TableHead rowSpan={2} scope="col" className="bg-muted px-3 py-2 text-left text-xs font-semibold text-muted-foreground">Norm(s)</TableHead>
                                <TableHead rowSpan={2} scope="col" className="bg-muted px-3 py-2 text-left text-xs font-semibold text-muted-foreground">Purchase From</TableHead>
                                <TableHead rowSpan={2} scope="col" className="bg-muted px-3 py-2 text-right text-xs font-semibold text-muted-foreground">Purchase Amount</TableHead>
                                <TableHead rowSpan={2} scope="col" className="bg-muted px-3 py-2 text-right text-xs font-semibold text-muted-foreground">Purchase $</TableHead>
                                <TableHead rowSpan={2} scope="col" className="bg-muted px-3 py-2 text-right text-xs font-semibold text-muted-foreground">Sale Amount</TableHead>
                                <TableHead rowSpan={2} scope="col" className="bg-muted px-3 py-2 text-right text-xs font-semibold text-muted-foreground">Sale $</TableHead>
                                <TableHead rowSpan={2} scope="col" className="bg-muted px-3 py-2 text-right text-xs font-semibold text-muted-foreground">Profit / Loss</TableHead>
                                <TableHead rowSpan={2} scope="col" className="bg-muted px-3 py-2 text-right text-xs font-semibold text-muted-foreground">Trade Balance ($)</TableHead>
                                {headers.map((header) => (
                                    <TableHead
                                        key={header}
                                        colSpan={3}
                                        scope="colgroup"
                                        className="border-l-2 border-border bg-muted px-3 py-2 text-center text-xs font-semibold text-muted-foreground"
                                    >
                                        {header}
                                    </TableHead>
                                ))}
                            </TableRow>
                            <TableRow>
                                {headers.map((header) => (
                                    <Fragment key={header}>
                                        <TableHead numeric className="border-l-2 border-border bg-muted text-xs text-muted-foreground">Qty</TableHead>
                                        <TableHead numeric className="bg-muted text-xs text-muted-foreground">CIF $</TableHead>
                                        <TableHead numeric className="bg-muted text-xs text-muted-foreground">Bill ₹</TableHead>
                                    </Fragment>
                                ))}
                            </TableRow>
                        </TableHeader>
                        <TableBody>
                            {rows.map((row, idx) => (
                                <TableRow
                                    key={row.license_number}
                                    className={cn(
                                        "border-b border-border/60 hover:bg-muted/60",
                                        idx % 2 === 1 && "bg-muted/25",
                                    )}
                                >
                                    <TableCell className="sticky left-0 z-10 bg-inherit font-semibold">{row.license_number}</TableCell>
                                    <TableCell className="whitespace-nowrap">{formatDate(row.license_date)}</TableCell>
                                    <TableCell className="whitespace-nowrap">{formatDate(row.expiry_date)}</TableCell>
                                    <TableCell className="max-w-[220px] truncate" title={row.exporter}>{row.exporter}</TableCell>
                                    <TableCell>
                                        <div className="flex flex-wrap gap-1">
                                            {row.norms.map((n) => (
                                                <Badge key={n} variant="secondary">{n}</Badge>
                                            ))}
                                        </div>
                                    </TableCell>
                                    <TableCell className="max-w-[220px] truncate" title={row.purchase_from}>{row.purchase_from}</TableCell>
                                    <TableCell numeric className="whitespace-nowrap">{money(row.purchase_amount)}</TableCell>
                                    <TableCell numeric className="whitespace-nowrap">{money(row.purchase_usd)}</TableCell>
                                    <TableCell numeric className="whitespace-nowrap">{money(row.sale_amount)}</TableCell>
                                    <TableCell numeric className="whitespace-nowrap">{money(row.sale_usd)}</TableCell>
                                    <TableCell numeric className="whitespace-nowrap">{money(row.profit_loss)}</TableCell>
                                    <TableCell numeric className="whitespace-nowrap">{money(row.trade_balance_usd)}</TableCell>
                                    {headers.map((header) => {
                                        const cell = row.items[header] ?? EMPTY_CELL;
                                        return (
                                            <Fragment key={header}>
                                                <TableCell numeric className="whitespace-nowrap border-l-2 border-border/60">{qty(cell.qty)}</TableCell>
                                                <TableCell numeric className="whitespace-nowrap">{money(cell.cif)}</TableCell>
                                                <TableCell numeric className="whitespace-nowrap">{money(cell.bill)}</TableCell>
                                            </Fragment>
                                        );
                                    })}
                                </TableRow>
                            ))}
                        </TableBody>
                        <tfoot className="sticky bottom-0 z-20">
                            <TableRow className="border-t-2 border-border bg-muted font-bold">
                                <TableCell colSpan={6} className="sticky left-0 z-10 bg-muted px-3 py-2 text-right">Grand Total</TableCell>
                                <TableCell numeric className="whitespace-nowrap">{money(staticTotals.purchaseAmount)}</TableCell>
                                <TableCell numeric className="whitespace-nowrap">{money(staticTotals.purchaseUsd)}</TableCell>
                                <TableCell numeric className="whitespace-nowrap">{money(staticTotals.saleAmount)}</TableCell>
                                <TableCell numeric className="whitespace-nowrap">{money(staticTotals.saleUsd)}</TableCell>
                                <TableCell numeric className="whitespace-nowrap">{money(staticTotals.profitLoss)}</TableCell>
                                <TableCell numeric className="whitespace-nowrap">{money(staticTotals.tradeBalanceUsd)}</TableCell>
                                {headers.map((header) => {
                                    const cell = totals[header] ?? EMPTY_CELL;
                                    return (
                                        <Fragment key={header}>
                                            <TableCell numeric className="whitespace-nowrap border-l-2 border-border">{qty(cell.qty)}</TableCell>
                                            <TableCell numeric className="whitespace-nowrap">{money(cell.cif)}</TableCell>
                                            <TableCell numeric className="whitespace-nowrap">{money(cell.bill)}</TableCell>
                                        </Fragment>
                                    );
                                })}
                            </TableRow>
                        </tfoot>
                    </Table>
            </CardContent>
        </Card>
    );
}
