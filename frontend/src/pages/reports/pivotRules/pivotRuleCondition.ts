import type { PivotGroup, PivotLeaf, PivotNode, PivotRuleInput } from "@/services/api/pivotRuleApi";

export type Draft = Omit<PivotRuleInput, "condition"> & { condition: PivotGroup };

export const isGroup = (node: PivotNode): node is PivotGroup => "operator" in node;

export const emptyLeaf = (): PivotLeaf => ({ op: "hsn_prefix", value: [""] });

/** The editor always edits a group; a lone leaf is wrapped (AND of one is the same condition). */
export const asGroup = (node: PivotNode): PivotGroup =>
    isGroup(node) ? node : { operator: "AND", conditions: [node] };

/** Drops blank values so a half-typed row never reaches the server. */
export function cleanCondition(node: PivotNode): PivotNode {
    if (isGroup(node)) return { ...node, conditions: node.conditions.map(cleanCondition) };
    return node.op === "always" ? { op: "always" } : { ...node, value: (node.value ?? []).map((v) => v.trim()).filter(Boolean) };
}

const quote = (values: string[]) => values.map((v) => `“${v}”`).join(" or ");

/** One-line plain-English reading of a condition, for the rule list. */
export function describeCondition(node: PivotNode, labels: Record<string, string>): string {
    if (isGroup(node)) {
        const parts = node.conditions.map((c) => describeCondition(c, labels));
        if (node.operator === "NOT") return parts.length ? `not (${parts[0]})` : "never";
        if (!parts.length) return "never";
        const joined = parts.join(node.operator === "AND" ? " and " : " or ");
        return parts.length > 1 ? `(${joined})` : joined;
    }
    if (node.op === "always") return "always";
    return `${(labels[node.op] ?? node.op).toLowerCase()} ${quote(node.value ?? [])}`;
}

export const newDraft = (scope: string, nextPriority: number): Draft => ({
    norm_scope: scope, stage: 0, priority: nextPriority, category: "", outcome: "CONFIRMED", resolution: "FIRST",
    condition: { operator: "AND", conditions: [emptyLeaf()] }, key: "", reason: "", multi_signals: [], sort_order: 99, is_active: true,
});
