import { describe, expect, it } from "vitest";
import { itemSummaryDisplayRows, sumItemSummaryGroups } from "./itemPivotReportUtils";

// DEF-021: a matrix column is keyed by product category, so several items can share one column.
const cell = (over: Record<string, string> = {}) => ({ hsn_code: "1", total_qty: "3600", balance_qty: "3599", balance_cif: "29066.75", plan_qty: "234", planned_cif: "100", ...over });
const column = (key: string, category: string | null, sion = "S1") => ({ key, name: `${category ?? key} - ${sion}`, sion, product_category: category });
const backend = (id: number, name: string, category: string | null, over: Record<string, unknown> = {}) =>
    ({ canonical_item_id: id, item_name: name, product_category: category, sion: "S1", license_count: 1, total_qty: "100", available_qty: "90", planned_cif: "10", ...over });
const group = (columns: any[], items: any[]) => ({
    licenses: [{ total_cif: "100", items: Object.fromEntries(columns.map(c => [c.key, cell()])) }],
    item_groups: columns,
    totals: { items: Object.fromEntries(columns.map(c => [c.key, cell()])) },
    item_summary: items,
});

describe("itemSummaryDisplayRows", () => {
    it("shows one row per distinct item when a column merged them, keeping the matrix rows for the subtotal", () => {
        const g = group([column("cat", "FOIL")], [
            backend(1, "FOIL", "FOIL", { license_count: 1, available_qty: "499" }),
            backend(2, "QUEUE", "FOIL", { license_count: 26, available_qty: "2600" }),
            backend(3, "REPORT", "FOIL", { license_count: 1, available_qty: "500" }),
        ]);
        const { rows, subtotalRows } = itemSummaryDisplayRows(g);
        expect(rows.map(r => r.item_name)).toEqual(["FOIL", "QUEUE", "REPORT"]);
        expect(rows.map(r => r.license_count)).toEqual([1, 26, 1]);
        expect(rows.reduce((t, r) => t + Number(r.balance_qty), 0)).toBe(3599);
        expect(subtotalRows).toHaveLength(1);
        expect(subtotalRows[0].balance_qty).toBe("3599");
    });

    it("still splits a merged column when another column has no backend row (counts alone would hide it)", () => {
        const g = group([column("a", "FOIL"), column("b", "OIL")], [backend(1, "X", "FOIL"), backend(2, "Y", "FOIL")]);
        const { rows } = itemSummaryDisplayRows(g);
        expect(rows.map(r => r.item_name)).toEqual(["X", "Y", "OIL"]);
    });

    it("does not show backend rows the matrix has no column for", () => {
        const g = group([column("a", "FOIL")], [backend(1, "X", "FOIL"), backend(9, "STRAY", "OTHER"), backend(8, "STRAY2", "OTHER")]);
        const { rows } = itemSummaryDisplayRows(g);
        expect(rows.map(r => r.item_name)).toEqual(["FOIL"]);
        expect(rows[0].canonical_item_id).toBe(1);
    });

    it("keeps the column row and tags it with the canonical id when the column holds one item", () => {
        const { rows, subtotalRows } = itemSummaryDisplayRows(group([column("a", "FOIL")], [backend(7, "FOIL", "FOIL")]));
        expect(rows).toHaveLength(1);
        expect(rows[0].canonical_item_id).toBe(7);
        expect(rows[0].balance_qty).toBe("3599");
        expect(subtotalRows).toHaveLength(1);
    });

    it("treats all unclassified items of one SION as one column, and keeps other SIONs apart", () => {
        const g = group([column("UNCLASSIFIED:S1", null)], [
            backend(1, "Widget", null), backend(2, "Gadget", "UNCLASSIFIED"), backend(3, "Other SION", null, { sion: "S2" }),
        ]);
        const { rows } = itemSummaryDisplayRows(g);
        expect(rows.map(r => r.item_name)).toEqual(["Widget", "Gadget"]);
    });

    it("returns no rows and no subtotal rows when the group has no matrix columns", () => {
        const { rows, subtotalRows } = itemSummaryDisplayRows(group([], [backend(1, "X", "FOIL"), backend(2, "Y", "FOIL")]));
        expect(rows).toEqual([]);
        expect(subtotalRows).toEqual([]);
    });
});

describe("sumItemSummaryGroups", () => {
    const base = { item_summary: [], item_summary_totals: {} };

    it("returns the base untouched for no groups", () => {
        expect(sumItemSummaryGroups([], base)).toBe(base);
    });

    it("merges one item into one row across a notification that split it and one that kept its column", () => {
        const split = group([column("cat", "FOIL")], [backend(1, "FOIL", "FOIL", { license_count: 2 }), backend(2, "QUEUE", "FOIL", { license_count: 5 })]);
        const single = group([column("cat", "FOIL")], [backend(1, "FOIL", "FOIL", { license_count: 3 })]);
        const out = sumItemSummaryGroups([split, single], base);
        expect(out.item_summary).toHaveLength(2);
        const foil = out.item_summary.find((r: any) => r.canonical_item_id === 1);
        expect(foil.license_count).toBe(3); // 2 from the split row + 1 licence counted by the kept column row (matrix count)
        // SUBTOTAL rows are the matrix rows merged by category, independent of the split
        expect(out.item_summary_subtotal_rows).toHaveLength(1);
    });
    it("merges by the column's own canonical id when a notification has no backend match for it", () => {
        const none = group([{ ...column("cat", "FOIL"), canonical_item_id: 5 }], []);
        const tagged = group([{ ...column("cat", "FOIL"), canonical_item_id: 5 }], [backend(5, "FOIL", "FOIL")]);
        const out = sumItemSummaryGroups([none, tagged], base);
        expect(out.item_summary).toHaveLength(1);
        expect(out.item_summary[0].license_count).toBe(2); // one licence counted in each notification's matrix column
    });

    it("shows the item's own name and no balance CIF when any notification split it, in either order", () => {
        const split = group([column("cat", "FOIL")], [backend(1, "FOIL ITEM", "FOIL"), backend(2, "QUEUE ITEM", "FOIL")]);
        const kept = group([column("cat", "FOIL")], [backend(1, "FOIL ITEM", "FOIL")]);
        for (const order of [[split, kept], [kept, split]]) {
            const out = sumItemSummaryGroups(order, base);
            const foil = out.item_summary.find((r: any) => r.canonical_item_id === 1);
            expect(out.item_summary).toHaveLength(2);
            expect(foil.item_name).toBe("FOIL ITEM");
            expect(foil.balance_cif).toBeNull();
            expect(foil.balance_qty).toBe(90 + 3599); // balance qty stays additive: split availability + kept column availability
        }
    });

    it("keeps balance CIF for an item that no notification split", () => {
        const kept = group([column("cat", "FOIL")], [backend(1, "FOIL ITEM", "FOIL")]);
        const out = sumItemSummaryGroups([kept, kept], base);
        expect(out.item_summary[0].balance_cif).toBe(2 * 29066.75);
    });
});
