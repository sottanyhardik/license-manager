import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Switch } from "@/components/ui/switch";
import {
    createPivotRule, updatePivotRule,
    type PivotRule, type PivotRuleInput, type PivotRuleMeta,
} from "@/services/api/pivotRuleApi";
import ConditionEditor from "./ConditionEditor";
import { asGroup, cleanCondition, type Draft } from "./pivotRuleCondition";

const SELECT = "h-9 w-full rounded-md border bg-background px-2 text-sm";

const toDraft = (rule: PivotRule): Draft => ({ ...rule, condition: asGroup(rule.condition) });

/** Server validation errors arrive as {field: [messages]}; show them all. */
function errorText(error: any): string {
    const data = error?.response?.data;
    if (data && typeof data === "object") return Object.entries(data).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(" ") : v}`).join(" · ");
    return error?.message || "Could not save the rule.";
}

type Props = { open: boolean; rule: PivotRule | null; draft: Draft; meta: PivotRuleMeta; onClose: () => void; onSaved: () => void };

export default function RuleSheet({ open, rule, draft: initial, meta, onClose, onSaved }: Props) {
    const [draft, setDraft] = useState<Draft>(initial);
    const [saving, setSaving] = useState(false);
    const [error, setError] = useState("");
    useEffect(() => { setDraft(rule ? toDraft(rule) : initial); setError(""); }, [open, rule, initial]);
    const set = <K extends keyof Draft>(key: K, value: Draft[K]) => setDraft((d) => ({ ...d, [key]: value }));

    const save = async () => {
        setSaving(true); setError("");
        const payload = { ...draft, condition: cleanCondition(draft.condition) } as PivotRuleInput;
        try {
            if (rule) await updatePivotRule(rule.id, payload); else await createPivotRule(payload);
            toast.success("Rule saved. The Item Pivot re-maps on its next load.");
            onSaved();
        } catch (e) { setError(errorText(e)); } finally { setSaving(false); }
    };

    const ambiguous = draft.outcome === "AMBIGUOUS";
    return <Sheet open={open} onOpenChange={(o) => { if (!o) onClose(); }}>
        <SheetContent className="w-full overflow-y-auto sm:max-w-2xl">
            <SheetHeader>
                <SheetTitle>{rule ? "Edit rule" : "New rule"}</SheetTitle>
                <SheetDescription>When the condition holds, the line goes to this pivot column. Rules are checked in order; the first match wins.</SheetDescription>
            </SheetHeader>
            <div className="space-y-4 px-4 pb-4">
                <div className="grid gap-3 sm:grid-cols-2">
                    <div className="space-y-1"><Label htmlFor="pr-outcome">Result</Label>
                        <select id="pr-outcome" className={SELECT} value={draft.outcome} onChange={(e) => set("outcome", e.target.value as Draft["outcome"])}>
                            {meta.outcomes.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                        </select></div>
                    <div className="space-y-1"><Label htmlFor="pr-category">Pivot column</Label>
                        <Input id="pr-category" value={draft.category} disabled={ambiguous} placeholder={ambiguous ? "— none —" : "e.g. PKO"}
                            onChange={(e) => set("category", e.target.value)} /></div>
                    <div className="space-y-1"><Label htmlFor="pr-scope">SION norm (blank = all norms)</Label>
                        <Input id="pr-scope" value={draft.norm_scope} onChange={(e) => set("norm_scope", e.target.value.toUpperCase())} /></div>
                    <div className="space-y-1"><Label htmlFor="pr-priority">Priority (lower is checked first)</Label>
                        <Input id="pr-priority" type="number" value={draft.priority} onChange={(e) => set("priority", Number(e.target.value))} /></div>
                    <div className="space-y-1"><Label htmlFor="pr-stage">Stage</Label>
                        <Input id="pr-stage" type="number" min={0} value={draft.stage} onChange={(e) => set("stage", Number(e.target.value))} /></div>
                    <div className="space-y-1"><Label htmlFor="pr-resolution">Within a stage</Label>
                        <select id="pr-resolution" className={SELECT} value={draft.resolution} onChange={(e) => set("resolution", e.target.value as Draft["resolution"])}>
                            {meta.resolutions.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                        </select></div>
                </div>
                <div className="space-y-1"><Label htmlFor="pr-reason">Note</Label>
                    <Input id="pr-reason" value={draft.reason} onChange={(e) => set("reason", e.target.value)} /></div>
                <div className="space-y-2">
                    <Label>Match when</Label>
                    <ConditionEditor group={draft.condition} ops={meta.condition_ops} onChange={(g) => set("condition", g)} />
                </div>
                <label className="flex items-center gap-2 text-sm"><Switch checked={draft.is_active} onCheckedChange={(v) => set("is_active", v)} aria-label="Rule active" />Active</label>
                {draft.multi_signals.length > 0 && <p className="text-xs text-muted-foreground">This rule also carries {draft.multi_signals.length} multi-product signals (kept as they are).</p>}
                {error && <p role="alert" className="rounded-md border border-destructive/40 bg-destructive/5 px-3 py-2 text-sm text-destructive">{error}</p>}
                <div className="flex justify-end gap-2">
                    <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
                    <Button type="button" onClick={save} disabled={saving}>{saving && <Loader2 className="size-4 animate-spin" />}Save rule</Button>
                </div>
            </div>
        </SheetContent>
    </Sheet>;
}
