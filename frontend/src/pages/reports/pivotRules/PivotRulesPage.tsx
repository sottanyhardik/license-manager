import { useCallback, useEffect, useMemo, useState } from "react";
import { GripVertical, Loader2, Pencil, Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";

import ConfirmDialog from "@/components/ConfirmDialog";
import PageHeader from "@/components/PageHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { cn } from "@/lib/utils";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import {
    deletePivotRule, getPivotRuleMeta, listPivotRules, previewPivotChange, reorderPivotRules, testPivotRule, updatePivotRule,
    type PivotImpact, type PivotPreviewRequest, type PivotRule, type PivotRuleMeta, type PivotRuleTestResult,
} from "@/services/api/pivotRuleApi";
import ChangeConfirmDialog, { type PendingChange } from "./ChangeConfirmDialog";
import ColumnOrderPanel from "./ColumnOrderPanel";
import RuleSheet from "./RuleSheet";
import { moveTo } from "./columnOrder";
import { describeImpact } from "./impact";
import { describeCondition, newDraft } from "./pivotRuleCondition";

const scopeLabel = (scope: string) => scope || "Generic (all norms)";

function TestPanel({ scopes, scope }: { scopes: string[]; scope: string }) {
    const [line, setLine] = useState({ hs_code: "", description: "", norm: scope });
    const [result, setResult] = useState<PivotRuleTestResult | null>(null);
    const [busy, setBusy] = useState(false);
    useEffect(() => setLine((l) => ({ ...l, norm: scope })), [scope]);
    const run = async () => {
        setBusy(true);
        try { setResult(await testPivotRule(line)); } catch { toast.error("Could not test the line."); } finally { setBusy(false); }
    };
    return <Card>
        <CardHeader className="pb-2"><h2 className="text-sm font-semibold">Test a line</h2>
            <p className="text-xs text-muted-foreground">See which column a licence line lands in under the saved rules.</p></CardHeader>
        <CardContent className="space-y-3">
            <div className="grid gap-2 sm:grid-cols-[140px_1fr_160px_auto]">
                <Input aria-label="Test HSN" placeholder="HSN code" value={line.hs_code} onChange={(e) => setLine({ ...line, hs_code: e.target.value })} />
                <Input aria-label="Test description" placeholder="Item description" value={line.description} onChange={(e) => setLine({ ...line, description: e.target.value })} />
                <select aria-label="Test norm" className="h-9 rounded-md border bg-background px-2 text-sm" value={line.norm} onChange={(e) => setLine({ ...line, norm: e.target.value })}>
                    {["", ...scopes.filter(Boolean), "E1", "E5", "E126", "E132"].filter((v, i, a) => a.indexOf(v) === i).map((s) => <option key={s} value={s}>{s || "No norm"}</option>)}
                </select>
                <Button type="button" onClick={run} disabled={busy}>{busy && <Loader2 className="size-4 animate-spin" />}Test</Button>
            </div>
            {result && <p role="status" className="rounded-md bg-muted/50 px-3 py-2 text-sm">
                {result.category ? <>Goes to <b>{result.category}</b></> : result.status === "AMBIGUOUS" ? <>Left <b>unclassified for review</b> (ambiguous)</> : <>No rule matches — <b>unclassified</b></>}
                {result.rule_key && <> · rule <code className="text-xs">{result.rule_key}</code> ({scopeLabel(result.scope ?? "")})</>}
                {result.multi_product && <Badge variant="secondary" className="ml-2">multi-product line</Badge>}
            </p>}
        </CardContent>
    </Card>;
}

export default function PivotRulesPage() {
    const [rules, setRules] = useState<PivotRule[]>([]);
    const [meta, setMeta] = useState<PivotRuleMeta | null>(null);
    const [view, setView] = useState<"rules" | "columns">("rules");
    const [scope, setScope] = useState("");
    const [loading, setLoading] = useState(true);
    const [editing, setEditing] = useState<PivotRule | null>(null);
    const [sheetOpen, setSheetOpen] = useState(false);
    const [toDelete, setToDelete] = useState<PivotRule | null>(null);
    const [deleteImpact, setDeleteImpact] = useState<PivotImpact | null | "failed">(null);
    const [dragId, setDragId] = useState<number | null>(null);
    const [overId, setOverId] = useState<number | null>(null);
    const [reordering, setReordering] = useState(false);
    const [checking, setChecking] = useState(false);
    const [applying, setApplying] = useState(false);
    const [pending, setPending] = useState<PendingChange | null>(null);
    const busy = reordering || checking || applying;

    const load = useCallback(async () => {
        try {
            const [r, m] = await Promise.all([listPivotRules(), getPivotRuleMeta()]);
            setRules(r); setMeta(m);
        } catch { toast.error("Could not load the pivot rules."); } finally { setLoading(false); }
    }, []);
    useEffect(() => { void load(); }, [load]);

    const labels = useMemo(() => Object.fromEntries((meta?.condition_ops ?? []).map((o) => [o.op, o.label])), [meta]);
    const scopes = useMemo(() => Array.from(new Set(["", ...(meta?.norm_scopes ?? [])])), [meta]);
    const visible = useMemo(
        () => rules.filter((r) => r.norm_scope === scope).sort((a, b) => a.stage - b.stage || a.priority - b.priority || a.id - b.id),
        [rules, scope],
    );
    const draft = useMemo(() => newDraft(scope, (visible[visible.length - 1]?.priority ?? 0) + 10), [scope, visible]);

    // Preview first. When no DFIA would move the change is applied straight away; otherwise the user confirms it.
    const withPreview = async (request: PivotPreviewRequest, title: string, apply: () => Promise<void>) => {
        if (busy) return;
        setChecking(true);
        let impact: PivotImpact | null = null;
        try { impact = await previewPivotChange(request); } catch { impact = null; }
        setChecking(false);
        if (impact && !impact.moved_licences) { await apply(); return; }
        setPending({ title, impact, apply });
    };
    const confirmPending = async () => {
        if (!pending) return;
        setApplying(true);
        try { await pending.apply(); } finally { setApplying(false); setPending(null); }
    };
    const cancelPending = () => { setPending(null); setDragId(null); setOverId(null); };

    const toggle = (rule: PivotRule, active: boolean) => withPreview(
        { id: rule.id, rule: { is_active: active } },
        `Turn ${active ? "on" : "off"} “${rule.category || rule.key}”`,
        async () => { try { await updatePivotRule(rule.id, { is_active: active }); await load(); } catch { toast.error("Could not change the rule."); } },
    );
    const remove = async () => {
        if (!toDelete) return;
        try { await deletePivotRule(toDelete.id); toast.success("Rule deleted."); setToDelete(null); await load(); } catch { toast.error("Could not delete the rule."); }
    };
    // Rules only reorder inside their own stage (a stage is a resolution group, e.g. "exactly one name matches").
    const applyOrder = async (stage: number, ids: number[]) => {
        setRules((all) => all.map((r) => ids.includes(r.id) ? { ...r, priority: (ids.indexOf(r.id) + 1) * 10 } : r)); // optimistic
        setReordering(true);
        try {
            const fresh = await reorderPivotRules({ norm_scope: scope, stage, ids });
            setRules((all) => all.map((r) => fresh.find((f) => f.id === r.id) ?? r));
            toast.success("Order saved. The pivot re-maps on its next load.");
        } catch (e: any) {
            toast.error(e?.response?.status === 409 ? "The rules changed meanwhile. Reloaded." : "Could not save the new order.");
            await load();
        } finally { setReordering(false); setDragId(null); setOverId(null); }
    };
    const moveRule = async (sourceId: number, targetId: number) => {
        const source = visible.find((r) => r.id === sourceId), target = visible.find((r) => r.id === targetId);
        if (!source || !target || source.id === target.id || source.stage !== target.stage || busy) return;
        const group = visible.filter((r) => r.stage === source.stage).map((r) => r.id);
        const ids = moveTo(group, group.indexOf(sourceId), group.indexOf(targetId));
        await withPreview({ reorder: { norm_scope: scope, stage: source.stage, ids } }, `Move “${source.category || source.key}” in the rule order`, () => applyOrder(source.stage, ids));
    };
    const stepRule = (rule: PivotRule, delta: number) => {
        const group = visible.filter((r) => r.stage === rule.stage);
        const neighbour = group[group.indexOf(rule) + delta];
        if (neighbour) void moveRule(rule.id, neighbour.id);
    };
    // Tell the user what a delete would do before they confirm it.
    useEffect(() => {
        setDeleteImpact(null);
        if (!toDelete) return;
        let live = true;
        previewPivotChange({ delete_id: toDelete.id }).then((r) => live && setDeleteImpact(r), () => live && setDeleteImpact("failed"));
        return () => { live = false; };
    }, [toDelete]);
    const open = (rule: PivotRule | null) => { setEditing(rule); setSheetOpen(true); };

    return <div className="mx-auto w-full max-w-7xl space-y-4 p-4">
        <PageHeader
            breadcrumbs={[{ label: "Home", to: "/" }, { label: "Reports", to: "/reports" }, { label: "Item Pivot Report", to: "/reports/item-pivot" }, { label: "Pivot rules" }]}
            title="Pivot rules"
            description="The rules that decide which Item Pivot column each licence line falls under. Saving a change re-maps the DFIAs on the next pivot load."
            actions={view === "rules" ? <Button size="sm" onClick={() => open(null)} disabled={!meta}><Plus className="size-4" />New rule</Button> : undefined}
        />
        <div role="tablist" aria-label="Pivot rules view" className="flex gap-1 border-b">
            {([["rules", "Classification rules"], ["columns", "Column order"]] as const).map(([id, label]) =>
                <Button key={id} role="tab" aria-selected={view === id} variant="ghost" className={view === id ? "border-b-2 border-primary rounded-b-none" : "rounded-b-none text-muted-foreground"} onClick={() => setView(id)}>{label}</Button>)}
        </div>
        {view === "columns" ? <ColumnOrderPanel rules={rules} /> : <>
        <div role="tablist" aria-label="SION norm" className="flex flex-wrap gap-1">
            {scopes.map((s) => <Button key={s} role="tab" aria-selected={s === scope} size="sm" variant={s === scope ? "default" : "outline"} onClick={() => setScope(s)}>
                {scopeLabel(s)}</Button>)}
        </div>
        <p className="text-xs text-muted-foreground">Rules are checked top to bottom, and the first match wins. Drag the grip (or focus it and press ↑ / ↓) to change the order. Rules reorder within their own stage.</p>
        <Card><CardContent className="p-0">
            {loading ? <div className="flex items-center justify-center gap-2 p-8 text-sm text-muted-foreground"><Loader2 className="size-4 animate-spin" />Loading rules…</div> : (
                <Table label="Pivot rules">
                    <TableHeader><TableRow>
                        <TableHead className="w-24">Order</TableHead><TableHead>Pivot column</TableHead><TableHead>Matches when</TableHead>
                        <TableHead className="w-20">Active</TableHead><TableHead className="w-24 text-right">Actions</TableHead>
                    </TableRow></TableHeader>
                    <TableBody>
                        {visible.map((rule) => <TableRow key={rule.id} data-rule-id={rule.id}
                            className={cn(rule.is_active ? "" : "opacity-50", dragId === rule.id && "opacity-40", overId === rule.id && dragId !== rule.id && "bg-primary/10")}
                            draggable={!busy}
                            onDragStart={(e) => { e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", String(rule.id)); setDragId(rule.id); }}
                            onDragOver={(e) => { if (dragId !== null) { e.preventDefault(); setOverId(rule.id); } }}
                            onDrop={(e) => { e.preventDefault(); if (dragId !== null) void moveRule(dragId, rule.id); }}
                            onDragEnd={() => { setDragId(null); setOverId(null); }}>
                            <TableCell className="tabular-nums text-muted-foreground">
                                <button type="button" aria-label={`Reorder ${rule.category || rule.key}. Drag, or press the up and down arrow keys.`}
                                    className="mr-1 inline-flex cursor-grab touch-none items-center rounded p-0.5 hover:bg-accent focus-visible:outline focus-visible:outline-2 active:cursor-grabbing"
                                    onKeyDown={(e) => { if (e.key === "ArrowUp" || e.key === "ArrowDown") { e.preventDefault(); stepRule(rule, e.key === "ArrowUp" ? -1 : 1); } }}>
                                    <GripVertical className="size-4" aria-hidden="true" /></button>
                                {rule.stage}.{rule.priority}</TableCell>
                            <TableCell className="font-medium">
                                {rule.outcome === "AMBIGUOUS" ? <Badge variant="secondary">Needs review</Badge> : rule.category}
                                {rule.resolution === "UNIQUE" && <span className="ml-2 text-xs font-normal text-muted-foreground">exactly one match</span>}
                            </TableCell>
                            <TableCell className="max-w-xl"><p className="line-clamp-2 text-sm text-muted-foreground" title={describeCondition(rule.condition, labels)}>{describeCondition(rule.condition, labels)}</p></TableCell>
                            <TableCell><Switch checked={rule.is_active} aria-label={`${rule.category || rule.key} active`} onCheckedChange={(v) => toggle(rule, v)} /></TableCell>
                            <TableCell className="text-right">
                                <Button size="icon" variant="ghost" aria-label={`Edit ${rule.category || rule.key}`} onClick={() => open(rule)}><Pencil className="size-4" /></Button>
                                <Button size="icon" variant="ghost" aria-label={`Delete ${rule.category || rule.key}`} className="text-muted-foreground hover:text-destructive" onClick={() => setToDelete(rule)}><Trash2 className="size-4" /></Button>
                            </TableCell>
                        </TableRow>)}
                        {!visible.length && <TableRow><TableCell colSpan={5} className="py-8 text-center text-sm text-muted-foreground">No rules for this norm yet.</TableCell></TableRow>}
                    </TableBody>
                </Table>
            )}
        </CardContent></Card>
        <TestPanel scopes={scopes} scope={scope} />
        <ChangeConfirmDialog pending={pending} applying={applying} onCancel={cancelPending} onConfirm={confirmPending} />
        </>}
        {meta && <RuleSheet open={sheetOpen} rule={editing} draft={draft} meta={meta} onClose={() => setSheetOpen(false)} onSaved={() => { setSheetOpen(false); void load(); }} />}
        <ConfirmDialog show={!!toDelete} title="Delete this rule?" severity="danger" confirmText="Delete"
            message={`Lines that only this rule matched (“${toDelete?.category || toDelete?.key}”) will stop being classified. ${deleteImpact === null ? "Checking which DFIAs this affects…" : deleteImpact === "failed" ? "Could not check which DFIAs this affects." : describeImpact(deleteImpact)} Consider turning it off instead.`}
            onConfirm={remove} onCancel={() => setToDelete(null)} />
    </div>;
}
