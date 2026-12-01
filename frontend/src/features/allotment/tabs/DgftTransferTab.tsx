import { useQueryClient } from "@tanstack/react-query";

import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { formatCifUsd } from "@/features/licenses/licenceFormat";
import { qk } from "@/lib/queryKeys";
import { formatTruthyIndianNumber } from "@/pages/masters/masterDisplayFormatters";
import { DetailQueryBoundary } from "../DetailQueryBoundary";
import { FetchDgftButton } from "../FetchDgftButton";

const columns = ["DFIA No.", "DFIA Date", "DFIA Port", "Item Sr. No.", "DFIA Qty.", "DFIA USD", "Transfer Status"];

export function DgftTransferTab({ id, canWrite }: { id: number; canWrite: boolean }) {
    const client = useQueryClient();

    return (
        <DetailQueryBoundary id={id}>
            {(record) => {
                const items = new Map((record.allotment_details ?? [])
                    .filter((row) => row.license_number && row.item != null)
                    .map((row) => [row.item, row]));
                const transfers = new Map((record.dfia_transfers ?? [])
                    .map(({ dfia_number, transfer_status }) => [dfia_number, transfer_status]));
                const licences = new Set([...items.values()].map((row) => row.license_number!));
                const statusFor = (licence: string) => transfers.get(licence) ?? "Status Unavailable";
                const statuses = [...licences].map(statusFor);
                const summary = [
                    ["Linked DFIA licences", licences.size],
                    ["Pending acceptance", statuses.filter((status) => status.endsWith(" - Pending")).length],
                    ["Accepted", statuses.filter((status) => status.endsWith(" - Accepted")).length],
                    ["No Transfer", statuses.filter((status) => status === "No Transfer").length],
                    ["Status Unavailable", statuses.filter((status) => status === "Status Unavailable").length],
                ];

                return (
                    <section aria-label="DFIA transfer information" className="space-y-3 py-2">
                        <div className="flex flex-wrap items-start justify-between gap-2">
                            <div>
                                <h3 className="text-sm font-semibold">DGFT Transfer</h3>
                                <p className="text-xs text-muted-foreground">DFIA transfer information associated with this allotment.</p>
                            </div>
                            {canWrite && licences.size > 0 && (
                                <FetchDgftButton allotmentId={id} onFinished={() => {
                                    void client.invalidateQueries({ queryKey: qk.allotments.detail(id) });
                                    void client.invalidateQueries({ queryKey: ["entity-list", "allotments"] });
                                }} />
                            )}
                        </div>
                        <dl className="flex flex-wrap gap-x-5 gap-y-1 text-xs">
                            {summary.map(([label, count]) => (
                                <div key={label} className="flex gap-1.5">
                                    <dt className="text-muted-foreground">{label}</dt><dd className="font-semibold tabular-nums">{count}</dd>
                                </div>
                            ))}
                        </dl>
                        {items.size ? (
                            <Table aria-label="DFIA transfers" className="text-xs [&_th]:px-2 [&_th]:py-2 [&_td]:px-2 [&_td]:py-2">
                                <TableHeader><TableRow>{columns.map((label) => <TableHead key={label}>{label}</TableHead>)}</TableRow></TableHeader>
                                <TableBody>{[...items.values()].map((row) => (
                                    <TableRow key={String(row.item)}>
                                        <TableCell className="whitespace-nowrap font-mono">{row.license_number}</TableCell>
                                        <TableCell className="whitespace-nowrap">{String(row.license_date ?? "—")}</TableCell>
                                        <TableCell>{String(row.dfia_port ?? "—")}</TableCell>
                                        <TableCell>{String(row.serial_number ?? "—")}</TableCell>
                                        <TableCell className="tabular-nums">{row.dfia_quantity == null ? "—" : formatTruthyIndianNumber(row.dfia_quantity, { maximumFractionDigits: 3 })}</TableCell>
                                        <TableCell className="tabular-nums">{row.dfia_usd == null ? "—" : formatCifUsd(row.dfia_usd)}</TableCell>
                                        <TableCell className="min-w-40">{statusFor(row.license_number!)}</TableCell>
                                    </TableRow>
                                ))}</TableBody>
                            </Table>
                        ) : <p className="text-sm text-muted-foreground">No DFIA licences are linked to this allotment.</p>}
                    </section>
                );
            }}
        </DetailQueryBoundary>
    );
}
