import { Loader2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import type { PivotImpact } from "@/services/api/pivotRuleApi";
import ImpactSummary from "./ImpactSummary";

export type PendingChange = { title: string; impact: PivotImpact | null; apply: () => Promise<void> };

/** Shown only when a switch or reorder would move DFIAs (or the impact could not be checked). */
export default function ChangeConfirmDialog({ pending, applying, onCancel, onConfirm }: {
    pending: PendingChange | null; applying: boolean; onCancel: () => void; onConfirm: () => void;
}) {
    return <Dialog open={!!pending} onOpenChange={(open) => { if (!open && !applying) onCancel(); }}>
        <DialogContent className="max-h-[85vh] overflow-y-auto sm:max-w-xl">
            <DialogHeader>
                <DialogTitle>{pending?.title}</DialogTitle>
                <DialogDescription>{pending?.impact ? "Check which DFIAs move before you apply this." : "The impact could not be checked. Apply anyway?"}</DialogDescription>
            </DialogHeader>
            {pending?.impact && <ImpactSummary impact={pending.impact} />}
            <DialogFooter>
                <Button type="button" variant="outline" onClick={onCancel} disabled={applying}>Cancel</Button>
                <Button type="button" onClick={onConfirm} disabled={applying}>{applying && <Loader2 className="size-4 animate-spin" />}Apply change</Button>
            </DialogFooter>
        </DialogContent>
    </Dialog>;
}
