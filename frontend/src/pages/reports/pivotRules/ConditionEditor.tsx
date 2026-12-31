import { Plus, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import type { PivotGroup, PivotNode, PivotRuleMeta } from "@/services/api/pivotRuleApi";
import { emptyLeaf, isGroup } from "./pivotRuleCondition";

type Ops = PivotRuleMeta["condition_ops"];
const SELECT = "h-9 rounded-md border bg-background px-2 text-sm";

type NodeProps = { node: PivotNode; ops: Ops; onChange: (node: PivotNode) => void; onRemove?: () => void };

function Node({ node, ops, onChange, onRemove }: NodeProps) {
    if (!isGroup(node)) {
        const current = ops.find((o) => o.op === node.op);
        return <div className="grid items-start gap-2 border-l border-border pl-3 sm:grid-cols-[minmax(190px,0.9fr)_minmax(200px,1.6fr)_32px]">
            <select aria-label="Condition type" value={node.op} className={SELECT}
                onChange={(e) => onChange({ op: e.target.value, value: e.target.value === "always" ? [] : node.value?.length ? node.value : [""] })}>
                {ops.map((o) => <option key={o.op} value={o.op}>{o.label}</option>)}
            </select>
            {node.op === "always"
                ? <p className="self-center text-xs text-muted-foreground">Matches every line that reaches this rule.</p>
                : <textarea aria-label="Condition values" rows={Math.max(1, node.value?.length ?? 1)} value={(node.value ?? []).join("\n")}
                    placeholder={current?.hint} className="min-w-0 rounded-md border bg-background px-2 py-1.5 font-mono text-sm"
                    onChange={(e) => onChange({ ...node, value: e.target.value.split("\n") })} />}
            {onRemove && <Button type="button" size="icon" variant="ghost" aria-label="Remove condition" className="size-8 text-muted-foreground hover:text-destructive" onClick={onRemove}><X className="size-4" /></Button>}
        </div>;
    }

    const set = (conditions: PivotNode[]) => onChange({ ...node, conditions });
    const canAdd = node.operator !== "NOT" || node.conditions.length === 0;
    return <div className={onRemove ? "space-y-2 border-l border-border pl-3" : "space-y-2"}>
        <div className="flex min-h-9 flex-wrap items-center gap-2 rounded-md bg-muted/45 px-2 py-1">
            <select aria-label="Group logic" value={node.operator} className={`${SELECT} h-8 text-xs font-semibold`}
                onChange={(e) => onChange({ ...node, operator: e.target.value as PivotGroup["operator"] })}>
                <option value="AND">ALL of (AND)</option>
                <option value="OR">ANY of (OR)</option>
                <option value="NOT">NOT</option>
            </select>
            <div className="ml-auto flex items-center gap-1">
                {canAdd && <>
                    <Button type="button" size="sm" variant="ghost" className="h-8" onClick={() => set([...node.conditions, emptyLeaf()])}><Plus className="size-3.5" />Condition</Button>
                    <Button type="button" size="sm" variant="ghost" className="h-8" onClick={() => set([...node.conditions, { operator: "AND", conditions: [emptyLeaf()] }])}><Plus className="size-3.5" />Group</Button>
                </>}
                {onRemove && <Button type="button" size="icon" variant="ghost" aria-label="Remove group" className="size-8 text-muted-foreground hover:text-destructive" onClick={onRemove}><X className="size-4" /></Button>}
            </div>
        </div>
        {node.conditions.map((child, index) => <Node key={index} node={child} ops={ops}
            onChange={(next) => set(node.conditions.map((c, i) => i === index ? next : c))}
            onRemove={() => set(node.conditions.filter((_, i) => i !== index))} />)}
        {!node.conditions.length && <div className="rounded-md border border-dashed px-3 py-3 text-center text-xs text-muted-foreground">No conditions: this rule matches nothing.</div>}
    </div>;
}

export default function ConditionEditor({ group, ops, onChange }: { group: PivotGroup; ops: Ops; onChange: (group: PivotGroup) => void }) {
    return <Node node={group} ops={ops} onChange={(n) => onChange(n as PivotGroup)} />;
}
