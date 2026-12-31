import { Fragment, useState } from "react";
import { ChevronRight } from "lucide-react";
import { cn } from "@/lib/utils";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { formatFiniteDecimal as fmtNum } from "@/components/licenseBalanceHelpers";
import ItemUsageDetail from "./ItemUsageDetail";
import { useLicenseDetail } from "./useLicenseDetail";

/** The licence's export items (what was exported to earn it); each row opens the BOEs/allotments that used it. */
export default function ExportItemsTable({ licenseId, isActive }: { licenseId: string | number; isActive: boolean }) {
    const { data } = useLicenseDetail(licenseId, isActive);
    const [openId, setOpenId] = useState<number | null>(null);
    const rows = (data?.export_license ?? []) as Array<Record<string, any>>;
    if (rows.length === 0) return null;

    return (
        <section aria-label="Export items" className="mt-6">
            <h3 className="mb-2 text-sm font-semibold">Export Items</h3>
            <Table label="Licence export items">
                <TableHeader>
                    <TableRow>
                        <TableHead className="w-8"><span className="sr-only">Usage</span></TableHead>
                        <TableHead>Item</TableHead>
                        <TableHead numeric>Total CIF</TableHead>
                        <TableHead numeric>Balance CIF</TableHead>
                    </TableRow>
                </TableHeader>
                <TableBody>
                    {rows.map((row) => {
                        const open = openId === row.id;
                        const name = row.description || row.norm_class_label || "None";
                        return (
                            <Fragment key={row.id}>
                                <TableRow>
                                    <TableCell>
                                        <button type="button" aria-expanded={open} aria-label={`Usage of ${name}`} onClick={() => setOpenId(open ? null : row.id)} className="cursor-pointer">
                                            <ChevronRight className={cn("size-4 transition-transform", open && "rotate-90")} aria-hidden="true" />
                                        </button>
                                    </TableCell>
                                    <TableCell>{name}</TableCell>
                                    <TableCell numeric>{fmtNum(row.cif_fc ?? row.fob_fc)}</TableCell>
                                    <TableCell numeric>{fmtNum(data?.balance_cif)}</TableCell>
                                </TableRow>
                                {open && (
                                    <TableRow>
                                        <TableCell colSpan={4}><ItemUsageDetail licenseId={licenseId} itemId={row.id} type="export" /></TableCell>
                                    </TableRow>
                                )}
                            </Fragment>
                        );
                    })}
                </TableBody>
            </Table>
        </section>
    );
}
