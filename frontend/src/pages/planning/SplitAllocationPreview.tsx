import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { SplitAllocationPreview as SplitAllocationPreviewData } from "@/services/api/planningRuleApi";

export function SplitAllocationPreview({ allocation }: { allocation: SplitAllocationPreviewData }) {
    const successful = allocation.status === "ALLOCATED";
    return <section aria-label="Split allocation preview" className="mt-2 rounded-md border bg-muted/20 p-3 text-xs">
        <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-semibold">Allocation</h3>
            <Badge variant={successful ? "default" : "destructive"}>{allocation.status.replace(/_/g, " ")}</Badge>
        </div>
        <dl className="mt-2 grid gap-2 sm:grid-cols-3">
            <div><dt className="text-muted-foreground">Total Qty</dt><dd className="font-medium tabular-nums">{allocation.total_quantity}</dd></div>
            <div><dt className="text-muted-foreground">Balance CIF</dt><dd className="font-medium tabular-nums">{allocation.balance_cif}</dd></div>
            <div><dt className="text-muted-foreground">Average Price</dt><dd className="font-medium tabular-nums">{allocation.effective_unit_price ?? "—"}</dd></div>
        </dl>
        {!!allocation.lines.length && <Table label="Split allocation lines" className="mt-3">
            <TableHeader><TableRow><TableHead>Bucket</TableHead><TableHead numeric>Qty</TableHead><TableHead numeric>Unit Price</TableHead><TableHead numeric>CIF</TableHead></TableRow></TableHeader>
            <TableBody>{allocation.lines.map((line, index) => <TableRow key={`${line.bucket}-${index}`}><TableCell className="font-medium">{line.bucket}</TableCell><TableCell numeric>{line.quantity}</TableCell><TableCell numeric>{line.unit_price}</TableCell><TableCell numeric>{line.cif}</TableCell></TableRow>)}</TableBody>
        </Table>}
        <dl className="mt-3 grid gap-2 border-t pt-2 sm:grid-cols-2">
            <div><dt className="text-muted-foreground">Quantity Remaining</dt><dd className="font-semibold tabular-nums">{allocation.quantity_remaining}</dd></div>
            <div><dt className="text-muted-foreground">CIF Remaining</dt><dd className="font-semibold tabular-nums">{allocation.cif_remaining}</dd></div>
        </dl>
        {allocation.reason && <p className="mt-2 text-destructive">{allocation.reason}</p>}
    </section>;
}
