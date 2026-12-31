import { useQuery } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import api from "../../api/axios";
import DetailTable from "../../components/primitives/DetailTable";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import type { TradeListItem } from "./TradesListView";
import { dash, formatInr, tradeLineColumns } from "./tradeDisplay";

interface Props {
    /** Trade to show; the drawer is closed when null. */
    tradeId: number | null;
    canWrite: boolean;
    onClose: () => void;
    /** Opens the full edit form (writers only). */
    onEdit: (id: number) => void;
}

/**
 * Read-only view of one trade (`GET trades/<id>/`, readable by every trade role).
 * Create and edit stay on the full TradeForm page; this exists so a trade can be looked at,
 * notably the linked counterpart, without needing write access or leaving the list.
 */
export default function TradeViewDrawer({ tradeId, canWrite, onClose, onEdit }: Props) {
    const { data, isLoading, isError } = useQuery<TradeListItem>({
        queryKey: ["trade-view", tradeId],
        queryFn: async () => (await api.get(`trades/${tradeId}/`)).data,
        enabled: tradeId !== null,
    });

    const received = data?.direction === "SALE" ? "Received" : "Paid";

    return (
        <Sheet open={tradeId !== null} onOpenChange={(open) => { if (!open) onClose(); }}>
            <SheetContent className="w-full overflow-y-auto sm:max-w-3xl">
                <SheetHeader>
                    <SheetTitle>{data?.invoice_number ? `Trade ${data.invoice_number}` : "Trade"}</SheetTitle>
                    <SheetDescription>{[data?.direction_label, data?.license_type_label, data?.invoice_date].filter(Boolean).join(" · ") || "Read-only view"}</SheetDescription>
                </SheetHeader>

                {isLoading && <div className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="size-4 animate-spin" aria-hidden="true" />Loading trade…</div>}
                {isError && <p role="alert" className="text-sm text-destructive">Failed to load this trade.</p>}

                {data && (
                    <div className="space-y-4">
                        <dl className="grid grid-cols-2 gap-x-5 gap-y-3 text-sm">
                            <Field label="From" value={data.from_company_label} />
                            <Field label="To" value={data.to_company_label} />
                            <Field label="Total INR" value={formatInr(data.total_amount)} />
                            <Field label={`${received} INR`} value={formatInr(data.paid_or_received)} />
                            <Field label="Due INR" value={formatInr(data.due_amount)} />
                            {data.boes && data.boes.length > 0 && <Field label="BOE" value={data.boes.map((b) => b.bill_of_entry_number).filter(Boolean).join(", ")} />}
                            {data.incentive_license && <Field label="Incentive Licence" value={data.incentive_license} />}
                        </dl>
                        <section aria-label="Trade lines">
                            <h3 className="mb-1 text-sm font-semibold">Lines</h3>
                            <DetailTable columns={tradeLineColumns} rows={data.lines || []} emptyMessage="No trade lines." />
                        </section>
                        {canWrite && <Button variant="outline" onClick={() => onEdit(data.id)}>Edit this trade</Button>}
                    </div>
                )}
            </SheetContent>
        </Sheet>
    );
}

function Field({ label, value }: { label: string; value?: string | null }) {
    return (
        <div className="min-w-0">
            <dt className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{label}</dt>
            <dd className="truncate font-medium text-foreground" title={value || dash}>{value || dash}</dd>
        </div>
    );
}
