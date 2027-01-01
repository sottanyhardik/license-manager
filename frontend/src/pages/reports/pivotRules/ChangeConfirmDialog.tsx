import type { ReactNode } from "react";
import { Loader2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";

/** ``content`` is the previewed impact; null means the impact could not be checked. */
export type PendingChange = { title: string; content: ReactNode | null; apply: () => Promise<void> };

/** Shown only when a change would visibly alter the pivot (or the impact could not be checked). */
export default function ChangeConfirmDialog({ pending, applying, onCancel, onConfirm }: {
    pending: PendingChange | null; applying: boolean; onCancel: () => void; onConfirm: () => void;
}) {
    return <Dialog open={!!pending} onOpenChange={(open) => { if (!open && !applying) onCancel(); }}>
        <DialogContent className="max-h-[85vh] overflow-y-auto sm:max-w-xl">
            <DialogHeader>
                <DialogTitle>{pending?.title}</DialogTitle>
                <DialogDescription>{pending?.content ? "Check what changes in the pivot before you apply this." : "The impact could not be checked. Apply anyway?"}</DialogDescription>
            </DialogHeader>
            {pending?.content}
            <DialogFooter>
                <Button type="button" variant="outline" onClick={onCancel} disabled={applying}>Cancel</Button>
                <Button type="button" onClick={onConfirm} disabled={applying}>{applying && <Loader2 className="size-4 animate-spin" />}Apply change</Button>
            </DialogFooter>
        </DialogContent>
    </Dialog>;
}
