import { useState, type ReactNode } from "react";
import { ChevronDown, ChevronRight, MoreHorizontal, Plus, Trash2, X } from "lucide-react";

import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Button } from "@/components/ui/button";

export type TreeGroup<N> = { operator: string; conditions: N[] };
type Dialog = { title: string; message: string; confirmText: string };

export type ConditionTreeEditorProps<N> = {
    root: TreeGroup<N>;
    onChange: (group: TreeGroup<N>) => void;
    isGroup: (node: N) => node is N & TreeGroup<N>;
    newLeaf: () => N;
    renderLeaf: (p: { node: N; index: number; onChange: (node: N) => void; onRemove: () => void }) => ReactNode;
    /** `short` feeds the collapse label; a NOT operator only accepts one child. */
    operators: { value: string; label: string; short?: string }[];
    logicLabel: (isRoot: boolean) => string;
    removeGroupLabel: string;
    emptyText: string;
    /** Planning extras: collapse, condition count, confirm-on-remove-populated, clear-all menu. */
    rich?: {
        confirmGroup: Dialog;
        clearAll: { menuLabel: string; itemLabel: string; itemText: string; dialog: Dialog };
    };
};

const countLeaves = <N,>(g: TreeGroup<N>, isGroup: ConditionTreeEditorProps<N>["isGroup"]): number =>
    g.conditions.reduce((t, n) => t + (isGroup(n) ? countLeaves(n, isGroup) : 1), 0);

type NodeProps<N> = ConditionTreeEditorProps<N> & { group: TreeGroup<N>; depth: number; onRemove?: () => void };

function GroupNode<N>(props: NodeProps<N>) {
    const { group, depth, onRemove, onChange, isGroup, newLeaf, renderLeaf, operators, logicLabel, removeGroupLabel, emptyText, rich } = props;
    const isRoot = depth === 0;
    const [expanded, setExpanded] = useState(true);
    const [confirmation, setConfirmation] = useState<"all" | "group" | null>(null);
    const set = (conditions: N[]) => onChange({ ...group, conditions });
    const canAdd = group.operator !== "NOT" || group.conditions.length === 0;
    const count = rich ? countLeaves(group, isGroup) : 0;
    const short = operators.find((o) => o.value === group.operator)?.short ?? group.operator;

    return <div className={isRoot ? "space-y-2" : "space-y-2 border-l border-border pl-3"} data-expression-group={rich ? (isRoot ? "root" : "nested") : undefined}>
        <div className="flex min-h-9 flex-wrap items-center gap-2 rounded-md bg-muted/45 px-2 py-1">
            {rich && !isRoot && <Button type="button" variant="ghost" size="icon" className="size-7 shrink-0"
                aria-label={`${expanded ? "Collapse" : "Expand"} ${short} group`} aria-expanded={expanded}
                onClick={() => setExpanded((c) => !c)}>{expanded ? <ChevronDown className="size-4" /> : <ChevronRight className="size-4" />}</Button>}
            <select aria-label={logicLabel(isRoot)} value={group.operator} className="h-8 rounded-md border bg-background px-2 text-xs font-semibold"
                onChange={(e) => onChange({ ...group, operator: e.target.value })}>
                {operators.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
            {rich && <span className="text-xs text-muted-foreground">{count} {count === 1 ? "condition" : "conditions"}</span>}
            <div className="ml-auto flex items-center gap-1">
                {canAdd && <>
                    <Button type="button" size="sm" variant="ghost" className="h-8" onClick={() => set([...group.conditions, newLeaf()])}><Plus className="size-3.5" />Condition</Button>
                    <Button type="button" size="sm" variant="ghost" className="h-8" onClick={() => set([...group.conditions, { operator: "AND", conditions: [newLeaf()] } as N])}><Plus className="size-3.5" />Group</Button>
                </>}
                {isRoot
                    ? rich && group.conditions.length > 0 && <details className="relative">
                        <summary className="flex size-8 cursor-pointer list-none items-center justify-center rounded-md hover:bg-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring" aria-label={rich.clearAll.menuLabel}><MoreHorizontal className="size-4" /></summary>
                        <div className="absolute right-0 z-20 mt-1 w-56 rounded-md border bg-popover p-1 shadow-md">
                            <button type="button" aria-label={rich.clearAll.itemLabel} className="flex w-full items-center gap-2 rounded px-2 py-1.5 text-left text-sm text-destructive hover:bg-accent" onClick={() => setConfirmation("all")}><Trash2 className="size-4" />{rich.clearAll.itemText}</button>
                        </div>
                    </details>
                    : <Button type="button" size="icon" variant="ghost" aria-label={removeGroupLabel} className="size-8 text-muted-foreground hover:text-destructive"
                        onClick={() => rich && group.conditions.length ? setConfirmation("group") : onRemove?.()}>{rich ? <Trash2 className="size-4" /> : <X className="size-4" />}</Button>}
            </div>
        </div>
        {(isRoot || expanded) && <div className="space-y-2">
            {group.conditions.map((node, index) => {
                const change = (next: N) => set(group.conditions.map((c, i) => i === index ? next : c));
                const remove = () => set(group.conditions.filter((_, i) => i !== index));
                return isGroup(node)
                    ? <GroupNode key={index} {...props} group={node} depth={depth + 1} onChange={change as (g: TreeGroup<N>) => void} onRemove={remove} />
                    : <div key={index}>{renderLeaf({ node, index, onChange: change, onRemove: remove })}</div>;
            })}
            {!group.conditions.length && <div className="rounded-md border border-dashed px-3 py-3 text-center text-xs text-muted-foreground">{emptyText}</div>}
        </div>}
        {rich && <>
            <ConfirmDialog show={confirmation === "all"} {...rich.clearAll.dialog} severity="danger" onConfirm={() => { onChange({ operator: "AND", conditions: [] }); setConfirmation(null); }} onCancel={() => setConfirmation(null)} />
            <ConfirmDialog show={confirmation === "group"} {...rich.confirmGroup} severity="danger" onConfirm={() => { onRemove?.(); setConfirmation(null); }} onCancel={() => setConfirmation(null)} />
        </>}
    </div>;
}

export default function ConditionTreeEditor<N>(props: ConditionTreeEditorProps<N>) {
    return <GroupNode {...props} group={props.root} depth={0} />;
}
