import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { AlertTriangle, Loader2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { useLicenseOverviewInvoiceLedger } from "./useLicenseOverviewInvoiceLedger";
import { extractApiError, fmtDate, fmtNum, invoiceLedgerStatusVariant } from "./licenseOverviewHelpers";
import type { InvoiceLedgerRow } from "./types";

interface InvoiceLedgerTabProps {
    licenseId: string | number | undefined;
    isActive: boolean;
}

function InvoiceTable({ title, rows }: { title: string; rows: InvoiceLedgerRow[] }) {
    return (
        <div>
            <h3 className="mb-2 text-sm font-semibold text-foreground">{title}</h3>
            <Table label={title} maxHeight="calc(100vh - 18rem)" className="min-w-[760px]">
                    <TableHeader className="uppercase tracking-wide">
                        <TableRow>
                            <TableHead>Invoice Number</TableHead>
                            <TableHead>Invoice Date</TableHead>
                            <TableHead>Company</TableHead>
                            <TableHead numeric>Amount</TableHead>
                            <TableHead numeric>GST</TableHead>
                            <TableHead numeric>Total</TableHead>
                            <TableHead>Status</TableHead>
                        </TableRow>
                    </TableHeader>
                    <TableBody>
                        {rows.length === 0 && (
                            <TableRow>
                                <TableCell colSpan={7} className="px-3 py-6 text-center text-muted-foreground">
                                    No invoices recorded.
                                </TableCell>
                            </TableRow>
                        )}
                        {rows.map((row) => (
                            <TableRow key={row.invoice_number}>
                                <TableCell className="font-medium">{row.invoice_number}</TableCell>
                                <TableCell className="whitespace-nowrap">{fmtDate(row.invoice_date)}</TableCell>
                                <TableCell>{row.company_name ?? "—"}</TableCell>
                                <TableCell numeric>{fmtNum(row.amount)}</TableCell>
                                {/* `gst` is always `null` on the wire — GST amount isn't tracked in
                                    this schema — so it is never rendered as `0` or blank. */}
                                <TableCell numeric className="text-muted-foreground">Not tracked</TableCell>
                                <TableCell numeric className="font-medium">{fmtNum(row.total)}</TableCell>
                                <TableCell>
                                    <Badge variant={invoiceLedgerStatusVariant(row.status)}>{row.status}</Badge>
                                </TableCell>
                            </TableRow>
                        ))}
                    </TableBody>
                </Table>
        </div>
    );
}

/**
 * Invoice Ledger tab — Purchase and Sale invoice tables from
 * `GET /licenses/<id>/overview-invoice-ledger/`, both already sorted
 * server-side by `invoice_date`. The warning banner is rendered only when
 * `warning.show_warning === true` (the key is always present regardless,
 * per the wire contract — `false` is explicit, never an omitted key).
 */
export default function InvoiceLedgerTab({ licenseId, isActive }: InvoiceLedgerTabProps) {
    const { data, isLoading, isError, error } = useLicenseOverviewInvoiceLedger(licenseId, isActive);

    if (!isActive) return null;

    if (isLoading) {
        return (
            <div className="flex items-center justify-center gap-2 py-16 text-sm text-muted-foreground">
                <Loader2 className="size-4 animate-spin" /> Loading invoice ledger…
            </div>
        );
    }

    if (isError || !data) {
        return (
            <Alert variant="destructive">
                <AlertTriangle className="size-4" />
                <AlertDescription>{extractApiError(error, "Failed to load invoice ledger.")}</AlertDescription>
            </Alert>
        );
    }

    return (
        <div className="space-y-3">
            {data.warning.show_warning && (
                <Alert variant="warning">
                    <AlertTriangle className="size-4" />
                    <AlertTitle>Attention</AlertTitle>
                    <AlertDescription>{data.warning.message}</AlertDescription>
                </Alert>
            )}
            <InvoiceTable title="Purchase Invoices" rows={data.purchase} />
            <InvoiceTable title="Sale Invoices" rows={data.sale} />
        </div>
    );
}
