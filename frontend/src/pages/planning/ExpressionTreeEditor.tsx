import { X } from "lucide-react";

import ConditionTreeEditor from "@/components/condition-tree/ConditionTreeEditor";
import { Button } from "@/components/ui/button";
import type { RuleCondition, RuleGroup } from "@/services/api/planningRuleApi";
import { conditionOperator, defaultOperatorForPlanningField, operatorsForPlanningField, PLANNING_MATCH_FIELDS, withConditionOperator } from "./ruleConditionDisplay";
import { emptyRuleCondition } from "./expressionTreeUtils";

type Node = RuleCondition | RuleGroup;
const isGroup = (node: Node): node is RuleGroup => "conditions" in node;
const OPERATORS = [{ value: "AND", label: "ALL (AND)", short: "ALL" }, { value: "OR", label: "ANY (OR)", short: "ANY" }];
const FIELD = "h-9 rounded-md border bg-background px-2 text-sm";

type ExpressionTreeEditorProps = {
    group: RuleGroup;
    onChange: (group: RuleGroup) => void;
    ruleName?: string;
};

export function ExpressionTreeEditor({ group, onChange, ruleName }: ExpressionTreeEditorProps) {
    return <section aria-label="Match rules" className="space-y-2">
        <h3 className="text-sm font-semibold">Match logic</h3>
        <ConditionTreeEditor<Node>
            root={group} onChange={(g) => onChange(g as RuleGroup)} isGroup={isGroup} newLeaf={emptyRuleCondition}
            operators={OPERATORS} logicLabel={(root) => root ? "Rule logic" : "Nested group logic"} removeGroupLabel="Remove Group"
            emptyText="No match conditions defined. This rule currently matches no items."
            rich={{
                confirmGroup: { title: "Remove populated group?", message: "This removes the group and every condition or nested group inside it.", confirmText: "Remove Group" },
                clearAll: {
                    menuLabel: "More match rule actions", itemLabel: "Remove All Match Rules", itemText: "Clear All Match Conditions",
                    dialog: { title: "Remove all match rules?", message: `This will remove every condition and nested AND/OR group from "${ruleName || "this rule"}". The planning rule itself, price, unit and priority will remain. Save to persist the change.`, confirmText: "Remove All" },
                },
            }}
            renderLeaf={({ node, index, onChange: change, onRemove }) => {
                if (isGroup(node)) return null;
                const n = index + 1;
                return <div className="grid min-h-10 grid-cols-1 items-center gap-2 border-l border-border pl-3 sm:grid-cols-[minmax(130px,0.8fr)_minmax(150px,0.9fr)_minmax(180px,1.5fr)_32px]">
                    <select aria-label={`Condition ${n} field`} value={node.field} className={FIELD}
                        onChange={(e) => { const field = e.target.value; change(withConditionOperator({ ...node, field }, defaultOperatorForPlanningField(field))); }}>
                        {PLANNING_MATCH_FIELDS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                    </select>
                    <select aria-label={`Condition ${n} comparator`} value={conditionOperator(node)} className={FIELD}
                        onChange={(e) => change(withConditionOperator(node, e.target.value))}>
                        {operatorsForPlanningField(node.field).map(([value, label]) => <option key={value} value={value}>{label.charAt(0).toUpperCase() + label.slice(1)}</option>)}
                    </select>
                    <input aria-label={`Condition ${n} value`} value={node.value} onChange={(e) => change({ ...node, value: e.target.value })} className={`${FIELD} min-w-0`} />
                    <Button type="button" size="icon" variant="ghost" className="size-8 text-muted-foreground hover:text-destructive" aria-label={`Remove condition ${n}`} onClick={onRemove}><X className="size-4" /></Button>
                </div>;
            }}
        />
    </section>;
}
