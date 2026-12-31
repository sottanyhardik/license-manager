import { Table, TableBody, TableCell, TableRow } from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";
import type { FinancialLedgerSummary } from "@/pages/license-balance/types";
import { fmtNum } from "@/pages/license-balance/licenseBalanceHelpers";

interface FinancialSummarySectionProps {
    summary: FinancialLedgerSummary;
}

/**
 * Overview tab's Financial Summary section: a small key-value table from
 * `financial_ledger.summary`. Relocated (unchanged) from
 * `pages/license-balance/` — still backed by `useLicenseBalanceLedger`.
 */
export default function FinancialSummarySection({ summary }: FinancialSummarySectionProps) {
    const rows: [string, string][] = [
        ["Original Licence CIF", fmtNum(summary.opening_balance)],
        ["Total BOE Debits", fmtNum(summary.total_boe_debit)],
        ["Outstanding Active Allotments", fmtNum(summary.total_allotment_debit)],
        ...(summary.total_purchase_credit > 0 ? ([["Total Purchase Credits", fmtNum(summary.total_purchase_credit)]] as [string, string][]) : []),
        ...(summary.total_trade_debit > 0 ? ([["Total Trade Debits", fmtNum(summary.total_trade_debit)]] as [string, string][]) : []),
        ["Current Available Balance", fmtNum(summary.computed_balance)],
        ["Licence Balance Engine", fmtNum(summary.engine_balance)],
        ["Difference", fmtNum(summary.difference)],
        ["Tolerance", fmtNum(summary.tolerance)],
    ];

    return (
        <Table label="Financial summary">
                <TableBody>
                    {rows.map(([label, value]) => (
                        <TableRow key={label}>
                            <TableCell className="text-muted-foreground">{label}</TableCell>
                            <TableCell numeric className="font-medium">{value}</TableCell>
                        </TableRow>
                    ))}
                    <TableRow>
                        <TableCell className="text-muted-foreground">Status</TableCell>
                        <TableCell numeric>
                            <Badge variant={summary.mismatched ? "destructive" : "success"}>
                                {summary.mismatched ? "FAILED" : "MATCHED"}
                            </Badge>
                        </TableCell>
                    </TableRow>
                </TableBody>
        </Table>
    );
}
