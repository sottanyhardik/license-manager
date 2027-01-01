import { X } from "lucide-react";

import ConditionTreeEditor from "@/components/condition-tree/ConditionTreeEditor";
import { Button } from "@/components/ui/button";
import type { PivotGroup, PivotNode, PivotRuleMeta } from "@/services/api/pivotRuleApi";
import { emptyLeaf, isGroup } from "./pivotRuleCondition";

type Ops = PivotRuleMeta["condition_ops"];
const SELECT = "h-9 rounded-md border bg-background px-2 text-sm";
const OPERATORS = [{ value: "AND", label: "ALL of (AND)" }, { value: "OR", label: "ANY of (OR)" }, { value: "NOT", label: "NOT" }];

export default function ConditionEditor({ group, ops, onChange }: { group: PivotGroup; ops: Ops; onChange: (group: PivotGroup) => void }) {
    return <ConditionTreeEditor<PivotNode>
        root={group} onChange={(g) => onChange(g as PivotGroup)} isGroup={isGroup} newLeaf={emptyLeaf}
        operators={OPERATORS} logicLabel={() => "Group logic"} removeGroupLabel="Remove group"
        emptyText="No conditions: this rule matches nothing."
        renderLeaf={({ node, onChange: change, onRemove }) => {
            if (isGroup(node)) return null;
            const current = ops.find((o) => o.op === node.op);
            return <div className="grid grid-cols-1 items-start gap-2 border-l border-border pl-3 sm:grid-cols-[minmax(190px,0.9fr)_minmax(200px,1.6fr)_32px]">
                <select aria-label="Condition type" value={node.op} className={SELECT}
                    onChange={(e) => change({ op: e.target.value, value: e.target.value === "always" ? [] : node.value?.length ? node.value : [""] })}>
                    {ops.map((o) => <option key={o.op} value={o.op}>{o.label}</option>)}
                </select>
                {node.op === "always"
                    ? <p className="self-center text-xs text-muted-foreground">Matches every line that reaches this rule.</p>
                    : <textarea aria-label="Condition values" rows={Math.max(1, node.value?.length ?? 1)} value={(node.value ?? []).join("\n")}
                        placeholder={current?.hint} className="min-w-0 rounded-md border bg-background px-2 py-1.5 font-mono text-sm"
                        onChange={(e) => change({ ...node, value: e.target.value.split("\n") })} />}
                <Button type="button" size="icon" variant="ghost" aria-label="Remove condition" className="size-8 text-muted-foreground hover:text-destructive" onClick={onRemove}><X className="size-4" /></Button>
            </div>;
        }}
    />;
}
