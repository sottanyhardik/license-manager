import { CheckCircle2, AlertTriangle } from "lucide-react";
import { Table, TableBody, TableCell, TableRow } from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";
import type { ReconciliationSummary } from "@/pages/license-balance/types";
import { fmtNum } from "@/pages/license-balance/licenseBalanceHelpers";

interface FinalReconciliationSectionProps {
    reconciliation: ReconciliationSummary;
}

/**
 * Overview tab's Final Reconciliation section, from the `reconciliation`
 * object. Relocated (unchanged) from `pages/license-balance/` — still
 * backed by `useLicenseBalanceLedger`.
 */
export default function FinalReconciliationSection({ reconciliation }: FinalReconciliationSectionProps) {
    const rows: [string, string][] = [
        ["Financial Ledger Balance", fmtNum(reconciliation.financial_ledger_balance)],
        ["Customs Ledger Balance", fmtNum(reconciliation.customs_ledger_balance)],
        ["Balance Engine", fmtNum(reconciliation.balance_engine)],
        ["Difference", fmtNum(reconciliation.difference)],
        ["Tolerance", fmtNum(reconciliation.tolerance)],
    ];

    return (
        <Table label="Final reconciliation">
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
                            <Badge variant={reconciliation.matched ? "success" : "destructive"} className="gap-1">
                                {reconciliation.matched ? (
                                    <>
                                        <CheckCircle2 className="size-3" /> MATCHED
                                    </>
                                ) : (
                                    <>
                                        <AlertTriangle className="size-3" /> DIFFERENCE FOUND
                                    </>
                                )}
                            </Badge>
                        </TableCell>
                    </TableRow>
                </TableBody>
        </Table>
    );
}
