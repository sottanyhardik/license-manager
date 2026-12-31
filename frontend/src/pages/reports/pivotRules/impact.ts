import type { PivotImpact } from "@/services/api/pivotRuleApi";

export const columnLabel = (name: string | null) => name ?? "Unclassified";

const plural = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString("en-IN")} ${n === 1 ? one : many}`;

/** One sentence for a dialog or a heading. */
export function describeImpact(impact: PivotImpact): string {
    if (!impact.moved_licences) return `No DFIA would move (checked ${plural(impact.scanned_licences, "DFIA")}).`;
    return `${plural(impact.moved_lines, "line")} in ${plural(impact.moved_licences, "DFIA")} would change pivot column.`;
}

/** Server validation errors arrive as {field: [messages]}; show them all. */
export function apiErrorText(error: any, fallback: string): string {
    const data = error?.response?.data;
    if (data && typeof data === "object") return Object.entries(data).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(" ") : v}`).join(" · ");
    return error?.message || fallback;
}
