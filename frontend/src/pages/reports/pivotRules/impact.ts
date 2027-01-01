import type { PivotColumnLayout, PivotImpact } from "@/services/api/pivotRuleApi";

export const columnLabel = (name: string | null) => name ?? "Unclassified";

const plural = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString("en-IN")} ${n === 1 ? one : many}`;

/** One sentence for a dialog or a heading. */
export function describeImpact(impact: PivotImpact): string {
    if (!impact.moved_licences) return `No DFIA would move (checked ${plural(impact.scanned_licences, "DFIA")}).`;
    return `${plural(impact.moved_lines, "line")} in ${plural(impact.moved_licences, "DFIA")} would change pivot column.`;
}

/** One sentence for a column-order change. Columns never switch DFIA; they change position. */
export function describeLayout(layout: PivotColumnLayout): string {
    const orderChanged = layout.norm_order_before.join("|") !== layout.norm_order_after.join("|");
    if (!layout.changed) return `No pivot column would change position (checked ${plural(layout.scanned_licences, "DFIA")}).`;
    const parts = [];
    if (layout.moved_columns) parts.push(`${plural(layout.moved_columns, "column")} in ${plural(layout.norms.length, "norm")} would change position`);
    if (orderChanged) parts.push("the norm blocks would be reordered");
    return `${parts.join(" and ")}.`.replace(/^./, (c) => c.toUpperCase());
}

/** Server validation errors arrive as {field: [messages]}; show them all. */
export function apiErrorText(error: any, fallback: string): string {
    const data = error?.response?.data;
    if (data && typeof data === "object") return Object.entries(data).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(" ") : v}`).join(" · ");
    return error?.message || fallback;
}
