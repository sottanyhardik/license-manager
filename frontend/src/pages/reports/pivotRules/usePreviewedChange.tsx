import { useState, type ReactNode } from "react";

import ChangeConfirmDialog, { type PendingChange } from "./ChangeConfirmDialog";

export type Checked = { changes: boolean; content: ReactNode };

/**
 * Preview first, then apply. ``check`` previews the change; when it would change nothing the change is
 * applied at once, otherwise the user confirms it in the returned ``dialog``. A failed check still lets the
 * user apply anyway, so a preview problem never blocks an edit.
 */
export function usePreviewedChange(onCancel?: () => void) {
    const [checking, setChecking] = useState(false);
    const [applying, setApplying] = useState(false);
    const [pending, setPending] = useState<PendingChange | null>(null);

    const run = async (title: string, check: () => Promise<Checked>, apply: () => Promise<void>) => {
        if (checking || applying) return;
        setChecking(true);
        let checked: Checked | null = null;
        try { checked = await check(); } catch { checked = null; }
        setChecking(false);
        if (checked && !checked.changes) { await apply(); return; }
        setPending({ title, content: checked?.content ?? null, apply });
    };
    const confirm = async () => {
        if (!pending) return;
        setApplying(true);
        try { await pending.apply(); } finally { setApplying(false); setPending(null); }
    };
    const cancel = () => { setPending(null); onCancel?.(); };

    const dialog = <ChangeConfirmDialog pending={pending} applying={applying} onCancel={cancel} onConfirm={confirm} />;
    return { run, busy: checking || applying, dialog };
}
