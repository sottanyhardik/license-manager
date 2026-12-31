import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { CheckSquare, Clipboard, CloudDownload, RefreshCw, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { cn } from "@/lib/utils";
import ConditionBadge from "../../components/ConditionBadge";
import type { AllottedDetailGroup } from "./types";

interface Props {
    allotment: Record<string, any>;
    groups: AllottedDetailGroup[];
    fetchingOwnership: boolean;
    onFetchOwnership: () => void;
    onRemove: (allocationId: number | string) => void;
    /** Ledger id currently being deleted, if any (disables just that button). */
    removingId: number | string | null;
}

/** What has already been allotted, merged per licence + serial; removal still targets the original ledger ids. */
export default function AllottedItemsTable({ allotment, groups: allottedDetailGroups, fetchingOwnership, onFetchOwnership: handleFetchOwnership, onRemove: handleDeleteAllotment, removingId }: Props) {
    return (
        <div className="mb-3 overflow-hidden rounded-lg border border-border/80 bg-card shadow-sm shadow-primary/5">
            <div className="flex justify-between items-center border-b border-border/60 px-3 py-2">
                <h6 className="font-semibold text-foreground flex items-center gap-1.5">
                    <CheckSquare className="size-4" aria-hidden="true" />
                    Allotted Items
                    <span className="ml-1 rounded-full bg-success/10 px-2 py-0.5 text-xs font-bold text-success">{allottedDetailGroups.length}</span>
                    {allottedDetailGroups.length !== allotment.allotment_details.length && (
                        <span className="text-xs font-normal text-muted-foreground">merged from {allotment.allotment_details.length} allocations</span>
                    )}
                </h6>
                <div className="flex items-center gap-2">
                    <button
                        className="flex items-center gap-1.5 rounded border border-border bg-card px-2.5 py-1.5 text-xs font-medium text-muted-foreground cursor-pointer hover:bg-muted disabled:opacity-50 disabled:cursor-not-allowed"
                        onClick={handleFetchOwnership}
                        disabled={fetchingOwnership || allottedDetailGroups.length === 0}
                        title="Fetch transfer status from DGFT"
                    >
                        {fetchingOwnership ? (
                            <>
                                <RefreshCw className="size-4 animate-spin" aria-hidden="true" />
                                Fetching…
                            </>
                        ) : (
                            <>
                                <CloudDownload className="size-4" aria-hidden="true" />
                                Fetch from DGFT
                            </>
                        )}
                    </button>
                    <button
                        className="flex items-center gap-1.5 rounded border border-border bg-card px-2.5 py-1.5 text-xs font-medium text-muted-foreground cursor-pointer hover:bg-muted"
                        onClick={() => {
                                const headers = ['License', 'Serial', 'Description', 'HSN Code', 'Exporter', 'Transfer Status', 'License Date', 'Expiry Date', 'Allotted Qty', 'Allotted Value'];
                                const rows = allottedDetailGroups.map(detail => {
                                    const transferInfo = [detail.current_owner, detail.file_transfer_status].filter(Boolean).join(' - ') || '-';
                                    return [
                                        detail.license_number,
                                        detail.serial_number,
                                        detail.product_description,
                                        detail.hs_code || '-',
                                        detail.exporter,
                                        transferInfo,
                                        detail.license_date,
                                        detail.license_expiry,
                                        parseInt(detail.qty || 0).toLocaleString(),
                                        parseFloat(detail.cif_fc || 0).toFixed(2)
                                    ];
                                });
                                if (allottedDetailGroups.length > 1) {
                                    rows.push([
                                        '', '', '', '', '', '', '', 'Total DFIA allocation',
                                        parseInt(allotment.alloted_quantity || 0).toLocaleString(),
                                        `$${parseFloat(allotment.allotted_value || 0).toLocaleString('en-US', {
                                            minimumFractionDigits: 2,
                                            maximumFractionDigits: 2,
                                        })}`,
                                    ]);
                                }
                                const tsv = [headers.join('\t'), ...rows.map(row => row.join('\t'))].join('\n');
                                navigator.clipboard.writeText(tsv).then(() => {
                                    toast.success('Copied to clipboard!');
                                }).catch(() => {
                                    toast.error('Failed to copy');
                                });
                            }}
                            title="Copy table data to clipboard"
                        >
                            <Clipboard className="size-4" aria-hidden="true" /> Copy
                        </button>
                </div>
            </div>
            <div>
                <Table label="Allotted items" className="min-w-[980px]">
                        <TableHeader className="bg-muted/95 border-b-2 border-border">
                        <TableRow>
                            <TableHead scope="col" className="min-w-[120px] whitespace-nowrap font-semibold text-xs p-2">License</TableHead>
                            <TableHead scope="col" className="min-w-[70px] whitespace-nowrap font-semibold text-xs p-2">Serial</TableHead>
                            <TableHead scope="col" className="min-w-[240px] font-semibold text-xs p-2">Description</TableHead>
                            <TableHead scope="col" className="min-w-[80px] whitespace-nowrap font-semibold text-xs p-2">HSN Code</TableHead>
                            <TableHead scope="col" className="min-w-[160px] font-semibold text-xs p-2">Exporter</TableHead>
                            <TableHead scope="col" className="min-w-[140px] font-semibold text-xs p-2">Transfer<br/>Status</TableHead>
                            <TableHead scope="col" className="min-w-[100px] font-semibold text-xs p-2">License<br/>Date</TableHead>
                            <TableHead scope="col" className="min-w-[100px] font-semibold text-xs p-2">Expiry<br/>Date</TableHead>
                            <TableHead scope="col" className="min-w-[80px] text-right font-semibold text-xs p-2">Allotted<br/>Qty</TableHead>
                            <TableHead scope="col" className="min-w-[90px] text-right font-semibold text-xs p-2">Allotted<br/>Value</TableHead>
                            <TableHead scope="col" className="min-w-[64px] whitespace-nowrap font-semibold text-xs p-2">Action</TableHead>
                        </TableRow>
                        </TableHeader>
                        <TableBody>
                        {allottedDetailGroups.map((detail) => (
                            <TableRow
                                key={detail.allocationIds.join("-")}
                                className={cn("border-b border-border/40 transition-colors", detail.ledger ? "hover:bg-muted/30" : "bg-yellow-100 hover:bg-yellow-200/70")}
                                title={detail.ledger ? undefined : "No ledger uploaded for this licence"}
                            >
                                <TableCell className="px-3 py-1.5 font-mono text-xs font-semibold text-foreground whitespace-nowrap overflow-hidden text-ellipsis">{detail.license_number}</TableCell>
                                <TableCell className="px-3 py-1.5 text-xs whitespace-nowrap"><span className="font-medium">{detail.serial_number}</span><ConditionBadge type={detail.condition_type} size="xs" />{detail.allocationCount > 1 && <span className="ml-1 text-xs text-muted-foreground">×{detail.allocationCount}</span>}</TableCell>
                                <TableCell className="px-3 py-1.5 text-xs break-words whitespace-normal">{detail.product_description}</TableCell>
                                <TableCell className="px-3 py-1.5 font-mono text-xs text-muted-foreground whitespace-nowrap">{detail.hs_code || '-'}</TableCell>
                                <TableCell className="px-3 py-1.5 text-xs break-words whitespace-normal">{detail.exporter}</TableCell>
                                <TableCell className="px-3 py-1.5 text-xs leading-[1.3] break-words whitespace-normal">
                                    {detail.current_owner && detail.file_transfer_status ? (
                                        <div>
                                            <div className="mb-1 font-semibold">
                                                {detail.current_owner}
                                            </div>
                                            <div className="text-muted-foreground text-xs">
                                                {detail.file_transfer_status}
                                            </div>
                                        </div>
                                    ) : detail.current_owner ? (
                                        <div className="font-semibold">{detail.current_owner}</div>
                                    ) : detail.file_transfer_status ? (
                                        <div className="text-muted-foreground">{detail.file_transfer_status}</div>
                                    ) : (
                                        <span className="text-muted-foreground">-</span>
                                    )}
                                </TableCell>
                                <TableCell className="px-3 py-1.5 text-xs text-muted-foreground whitespace-nowrap">{detail.license_date}</TableCell>
                                <TableCell className="px-3 py-1.5 text-xs text-muted-foreground whitespace-nowrap">{detail.license_expiry}</TableCell>
                                <TableCell className="px-3 py-1.5 text-right font-semibold tabular-nums text-xs whitespace-nowrap">{parseInt(detail.qty || 0).toLocaleString()}</TableCell>
                                <TableCell className="px-3 py-1.5 text-right font-semibold tabular-nums text-xs whitespace-nowrap">{parseFloat(detail.cif_fc || 0).toFixed(2)}</TableCell>
                                <TableCell className="px-2 py-1.5 text-center whitespace-nowrap">
                                    <div className="flex justify-center gap-1">
                                        {detail.allocationIds.map((allocationId) => (
                                            <button
                                                key={allocationId}
                                                className="flex size-7 items-center justify-center rounded border border-destructive/30 text-destructive/70 hover:bg-destructive/10 hover:border-destructive cursor-pointer transition-colors"
                                                onClick={() => handleDeleteAllotment(allocationId)}
                                                disabled={removingId === allocationId}
                                                title={detail.allocationCount > 1 ? `Remove allocation ${allocationId}` : "Remove this allocation"}
                                                aria-label={detail.allocationCount > 1 ? `Remove allocation ${allocationId}` : "Remove this allocation"}
                                            >
                                                {removingId === allocationId ? (
                                                    <span className="inline-block size-3.5 animate-spin rounded-full border-2 border-current border-t-transparent" aria-hidden="true" />
                                                ) : (
                                                    <Trash2 className="size-4" aria-hidden="true" />
                                                )}
                                            </button>
                                        ))}
                                    </div>
                                </TableCell>
                            </TableRow>
                        ))}
                        </TableBody>
                        {allottedDetailGroups.length > 1 && <tfoot>
                            <TableRow className="bg-primary/5 border-t-2 border-primary/30">
                                <TableHead scope="row" colSpan={8} className="px-3 py-2 text-right text-xs font-bold uppercase tracking-wider text-muted-foreground">Total DFIA allocation</TableHead>
                                <TableCell className="px-3 py-2 text-right text-sm font-extrabold tabular-nums text-foreground" aria-label="Total DFIA Quantity">{parseInt(allotment.alloted_quantity || 0).toLocaleString()}</TableCell>
                                <TableCell className="px-3 py-2 text-right text-sm font-extrabold tabular-nums text-foreground" aria-label="Total DFIA Dollar value">${parseFloat(allotment.allotted_value || 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</TableCell>
                                <TableCell></TableCell>
                            </TableRow>
                        </tfoot>}
                    </Table>
            </div>
        </div>
    );
}
