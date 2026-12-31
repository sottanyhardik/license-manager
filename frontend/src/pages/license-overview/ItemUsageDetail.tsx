import { useQuery } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import api from "@/api/axios";
import { buildLicenseEndpoint, normalizeUsageData } from "@/components/licenseBalanceHelpers";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { formatFiniteDecimal as fmtNum } from "@/components/licenseBalanceHelpers";
import { extractApiError, fmtDate } from "./licenseOverviewHelpers";

type UsageType = "import" | "export";

interface Props {
    licenseId: string | number;
    itemId: number;
    type: UsageType;
}

/** The BOEs and allotments that consumed one licence item: `GET licenses/<id>/item-usage/?item_id=&type=`. */
export default function ItemUsageDetail({ licenseId, itemId, type }: Props) {
    const { data, isLoading, isError, error } = useQuery({
        queryKey: ["license-item-usage", String(licenseId), itemId, type],
        queryFn: async () => normalizeUsageData((await api.get(buildLicenseEndpoint(licenseId, "item-usage/"), { params: { item_id: itemId, type } })).data),
    });

    if (isLoading) {
        return <div className="flex items-center gap-2 py-3 text-sm text-muted-foreground"><Loader2 className="size-4 animate-spin" aria-hidden="true" />Loading usage…</div>;
    }
    if (isError) {
        return <p role="alert" className="py-3 text-sm text-destructive">{extractApiError(error, "Failed to load usage details.")}</p>;
    }

    const boes = data?.boes ?? [];
    const allotments = data?.allotments ?? [];

    return (
        <div className="space-y-4 py-2">
            <section aria-label="BOE usage">
                <h4 className="mb-1 text-sm font-semibold">BOEs</h4>
                {boes.length === 0 ? <p className="text-sm text-muted-foreground">No BOE usage found</p> : (
                    <Table label="BOE usage">
                        <TableHeader>
                            <TableRow>
                                <TableHead>BOE Number</TableHead><TableHead>Date</TableHead><TableHead>Port</TableHead><TableHead>Company</TableHead>
                                <TableHead numeric>Qty</TableHead><TableHead numeric>CIF $</TableHead><TableHead numeric>CIF INR</TableHead>
                            </TableRow>
                        </TableHeader>
                        <TableBody>
                            {boes.map((boe) => (
                                <TableRow key={boe.id}>
                                    <TableCell>{boe.bill_of_entry_number}</TableCell>
                                    <TableCell>{boe.date ? fmtDate(boe.date) : "—"}</TableCell>
                                    <TableCell>{boe.port || "—"}</TableCell>
                                    <TableCell>{boe.company || "—"}</TableCell>
                                    <TableCell numeric>{fmtNum(boe.quantity)}</TableCell>
                                    <TableCell numeric>{fmtNum(boe.cif_fc)}</TableCell>
                                    <TableCell numeric>{fmtNum(boe.cif_inr)}</TableCell>
                                </TableRow>
                            ))}
                        </TableBody>
                    </Table>
                )}
            </section>
            <section aria-label="Allotment usage">
                <h4 className="mb-1 text-sm font-semibold">Allotments</h4>
                {allotments.length === 0 ? <p className="text-sm text-muted-foreground">No allotment usage found</p> : (
                    <Table label="Allotment usage">
                        <TableHeader>
                            <TableRow>
                                <TableHead>Company</TableHead><TableHead numeric>Qty</TableHead><TableHead numeric>CIF $</TableHead><TableHead numeric>CIF INR</TableHead>
                            </TableRow>
                        </TableHeader>
                        <TableBody>
                            {allotments.map((a) => (
                                <TableRow key={a.id}>
                                    <TableCell>{a.company || "—"}</TableCell>
                                    <TableCell numeric>{fmtNum(a.quantity)}</TableCell>
                                    <TableCell numeric>{fmtNum(a.cif_fc)}</TableCell>
                                    <TableCell numeric>{fmtNum(a.cif_inr)}</TableCell>
                                </TableRow>
                            ))}
                        </TableBody>
                    </Table>
                )}
            </section>
        </div>
    );
}
