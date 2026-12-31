import { Fragment, useState } from "react";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { AlertTriangle, ChevronDown, ChevronRight } from "lucide-react";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import type { FinancialLedgerChildRow, FinancialLedgerRow } from "@/pages/license-balance/types";
import { financialLedgerRowClass, fmtDate, fmtInvoiceNumbers, fmtNum } from "@/pages/license-balance/licenseBalanceHelpers";

interface FinancialLedgerTableProps {
    rows: FinancialLedgerRow[];
}

const HEADERS = [
    "Sr", "Date", "Type", "Doc Number", "BOE Number", "BOE Date", "Company", "Item",
    "Invoices", "Qty", "CIF USD", "CIF INR", "Credit", "Debit", "Running Balance", "Remarks",
];

/** One informational child row nested under a "trade" (Licence Trade Sold)
 * parent — always blank Credit/Debit/Running Balance (see
 * `license-balance/types.ts`'s `FinancialLedgerChildRow` docstring). */
function ChildRow({ child }: { child: FinancialLedgerChildRow }) {
    return (
        <TableRow className="bg-muted/40 text-muted-foreground">
            <TableCell />
            <TableCell />
            <TableCell className="whitespace-nowrap pl-6 italic">↳ {child.type}</TableCell>
            <TableCell />
            <TableCell>{child.boe_number ?? "—"}</TableCell>
            <TableCell className="whitespace-nowrap">{fmtDate(child.boe_date)}</TableCell>
            <TableCell>{child.company ?? "—"}</TableCell>
            <TableCell>{child.item_name ?? "—"}</TableCell>
            <TableCell>{fmtInvoiceNumbers(child.invoice_numbers)}</TableCell>
            <TableCell numeric>{fmtNum(child.qty)}</TableCell>
            <TableCell numeric>{fmtNum(child.cif_usd)}</TableCell>
            <TableCell numeric>{fmtNum(child.cif_inr)}</TableCell>
            <TableCell numeric>—</TableCell>
            <TableCell numeric>—</TableCell>
            <TableCell numeric>—</TableCell>
            <TableCell>
                <span className="font-medium">{child.status}</span>
                {child.remarks ? ` — ${child.remarks}` : ""}
            </TableCell>
        </TableRow>
    );
}

/** Expandable detail row for a "trade" (Sold) row's `mismatch_warning` — a
 * BOE tagged to this invoice whose CIF doesn't cleanly reconcile (or maps
 * to more than one candidate BOE). Never affects `running_balance`; this
 * is a data-quality signal, not a second financial movement — see
 * `license-balance/types.ts`'s `mismatch_warning` docstring. */
function MismatchDetailRow({ warning }: { warning: NonNullable<FinancialLedgerRow["mismatch_warning"]> }) {
    return (
        <TableRow className="bg-warning/5 text-muted-foreground">
            <TableCell colSpan={2} />
            <TableCell className="whitespace-nowrap pl-6 italic" colSpan={2}>
                ↳ {warning.status === "ambiguous" ? "Multiple BOEs Linked" : "CIF Mismatch"}
            </TableCell>
            <TableCell colSpan={2}>
                BOE CIF: <span className="font-medium text-foreground">{fmtNum(warning.boe_cif)}</span>
            </TableCell>
            <TableCell colSpan={2}>
                Invoice CIF: <span className="font-medium text-foreground">{fmtNum(warning.invoice_cif)}</span>
            </TableCell>
            <TableCell colSpan={2}>
                Difference: <span className="font-medium text-destructive">{fmtNum(warning.difference)}</span>
            </TableCell>
            <TableCell colSpan={6}>
                Requires manual review via the reconciliation workflow — this figure is not double-counted in the balance.
            </TableCell>
        </TableRow>
    );
}

/**
 * Overview tab's Financial Ledger table. Hand-rolled `<table>` (not
 * `DataTable.tsx`, which doesn't support this many custom-styled columns) —
 * same approach as `pages/reconciliation/ComparisonTab.tsx`'s row-styling
 * pattern, adapted to a plain table since every row here needs its own
 * semantic color by `row_kind`.
 *
 * "trade" (Licence Trade Sold) rows matched to a real allocation carry a
 * `children` array (one per underlying BOE allocation) — rendered as extra
 * `<TableRow>`s directly below their parent, expanded by default (mirrors the
 * PDF, which has no interactive collapse) with an optional collapse toggle
 * since this view IS interactive.
 *
 * Relocated (unchanged) from `pages/license-balance/` — still backed by
 * `useLicenseBalanceLedger`.
 */
export default function FinancialLedgerTable({ rows }: FinancialLedgerTableProps) {
    const [collapsed, setCollapsed] = useState<Set<number>>(new Set());

    const toggle = (sr: number) => {
        setCollapsed((prev) => {
            const next = new Set(prev);
            if (next.has(sr)) next.delete(sr);
            else next.add(sr);
            return next;
        });
    };

    return (
        <Table label="Financial ledger" maxHeight="calc(100vh - 18rem)" className="min-w-[1500px]">
                <TableHeader className="uppercase tracking-wide">
                    <TableRow>
                        {HEADERS.map((h) => (
                            <TableHead key={h} className="whitespace-nowrap">
                                {h}
                            </TableHead>
                        ))}
                    </TableRow>
                </TableHeader>
                <TableBody>
                    {rows.length === 0 && (
                        <TableRow>
                            <TableCell colSpan={HEADERS.length} className="px-3 py-6 text-center text-muted-foreground">
                                No ledger rows.
                            </TableCell>
                        </TableRow>
                    )}
                    {rows.map((row) => {
                        const hasChildren = Boolean(row.children && row.children.length > 0);
                        const warning = row.mismatch_warning?.show_warning ? row.mismatch_warning : null;
                        const isExpandable = hasChildren || Boolean(warning);
                        const isCollapsed = collapsed.has(row.sr);
                        return (
                            <Fragment key={row.sr}>
                                <TableRow className={cn("border-t border-border/60", financialLedgerRowClass(row.row_kind, row.mismatched))}>
                                    <TableCell>{row.sr}</TableCell>
                                    <TableCell className="whitespace-nowrap">{fmtDate(row.date)}</TableCell>
                                    <TableCell className="whitespace-nowrap font-medium">
                                        {isExpandable ? (
                                            <button
                                                type="button"
                                                onClick={() => toggle(row.sr)}
                                                className="inline-flex cursor-pointer items-center gap-1 hover:underline"
                                                aria-label={isCollapsed ? "Expand detail" : "Collapse detail"}
                                            >
                                                {isCollapsed ? (
                                                    <ChevronRight className="size-3.5" />
                                                ) : (
                                                    <ChevronDown className="size-3.5" />
                                                )}
                                                {row.type}
                                            </button>
                                        ) : (
                                            row.type
                                        )}
                                        {row.status && (
                                            <Badge variant="warning" className="ml-2 align-middle">
                                                {row.status}
                                            </Badge>
                                        )}
                                        {warning && (
                                            <Badge variant="destructive" className="ml-2 align-middle gap-1">
                                                <AlertTriangle className="size-3" />
                                                {warning.status === "ambiguous" ? "Multiple BOEs" : "CIF Mismatch"}
                                            </Badge>
                                        )}
                                    </TableCell>
                                    <TableCell>{row.document_number ?? "—"}</TableCell>
                                    <TableCell title={row.linked_boe_numbers?.join(", ")}>
                                        {row.boe_number ?? "—"}
                                    </TableCell>
                                    <TableCell className="whitespace-nowrap">
                                        {row.boe_date_display ?? fmtDate(row.boe_date)}
                                    </TableCell>
                                    <TableCell>{row.company ?? "—"}</TableCell>
                                    <TableCell>{row.item_name ?? "—"}</TableCell>
                                    <TableCell>{fmtInvoiceNumbers(row.invoice_numbers)}</TableCell>
                                    <TableCell numeric>{fmtNum(row.qty)}</TableCell>
                                    <TableCell numeric>{fmtNum(row.cif_usd)}</TableCell>
                                    <TableCell numeric>{fmtNum(row.cif_inr)}</TableCell>
                                    <TableCell numeric>{fmtNum(row.credit)}</TableCell>
                                    <TableCell numeric>{fmtNum(row.debit)}</TableCell>
                                    <TableCell numeric className="font-medium">{fmtNum(row.running_balance)}</TableCell>
                                    <TableCell>{row.remarks ?? "—"}</TableCell>
                                </TableRow>
                                {!isCollapsed && hasChildren &&
                                    row.children!.map((child, idx) => (
                                        <ChildRow key={`${row.sr}-${child.allocation_id ?? idx}`} child={child} />
                                    ))}
                                {!isCollapsed && warning && <MismatchDetailRow key={`${row.sr}-mismatch`} warning={warning} />}
                            </Fragment>
                        );
                    })}
                </TableBody>
            </Table>
    );
}
