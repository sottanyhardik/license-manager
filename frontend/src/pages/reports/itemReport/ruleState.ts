import { safeRuleExpression, type RuleGroup } from "@/api/planningRuleApi";
import { conditionOperator } from "@/pages/planning/ruleConditionDisplay";

export const reportRuleFields: Array<[string, string]> = [
    ["PRODUCT_DESCRIPTION", "Product Description"],
    ["HSN", "HSN Code"],
    ["norm", "Norms / SION"],
];
const equals: Array<[string, string]> = [["EQUALS", "equals"], ["NOT_EQUALS", "not equals"]];
export const reportRuleOperators = new Map<string, Array<[string, string]>>([
    ["PRODUCT_DESCRIPTION", [["CONTAINS", "contains"], ["NOT_CONTAINS", "does not contain"], ...equals, ["STARTS_WITH", "starts with"]]],
    ["HSN", [["STARTS_WITH", "starts with"], ...equals, ["CONTAINS", "contains"]]],
    ["norm", [...equals, ["IS_EMPTY", "is empty"], ["IS_NOT_EMPTY", "is not empty"]]],
]);
export const storageKey = "itemReport.savedRules";

export function readRule(value: string): RuleGroup {
    try {
        const rule = safeRuleExpression(JSON.parse(value));
        if (isGroup(rule, 0)) return rule;
    } catch {
        // Invalid URLs leave an empty editor.
    }
    return { operator: "AND", conditions: [] };
}

function isGroup(value: unknown, depth: number): value is RuleGroup {
    if (!value || typeof value !== "object" || depth > 12) return false;
    const node = value as RuleGroup;
    return (node.operator === "AND" || node.operator === "OR")
        && Array.isArray(node.conditions)
        && node.conditions.every(child => child && typeof child === "object"
            && ("conditions" in child ? isGroup(child, depth + 1)
                : typeof child.field === "string" && typeof child.value === "string"
                    && typeof (child.comparator ?? child.operator) === "string"));
}

export function hasIncompleteCondition(group: RuleGroup): boolean {
    return group.conditions.some(node => {
        if ("conditions" in node) return hasIncompleteCondition(node);
        const operator = conditionOperator(node);
        return !reportRuleOperators.get(node.field)?.some(([supported]) => supported === operator)
            || (!["IS_EMPTY", "IS_NOT_EMPTY"].includes(operator) && !node.value.trim());
    });
}

export function readSavedRules(): Record<string, RuleGroup> {
    try {
        const saved = JSON.parse(localStorage.getItem(storageKey) ?? "{}");
        return Object.fromEntries(Object.entries(saved).filter(([, rule]) => isGroup(rule, 0))) as Record<string, RuleGroup>;
    } catch {
        return {};
    }
}
