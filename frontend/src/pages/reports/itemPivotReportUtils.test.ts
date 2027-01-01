import { describe, expect, it } from "vitest";
import { itemSummaryDisplayRows } from "./itemPivotReportUtils";

describe("itemSummaryDisplayRows (DEF-021)", () => {
    const cell = { hsn_code: "1", total_qty: "3600", balance_qty: "3599", balance_cif: "29066.75", plan_qty: "234", planned_cif: "100" };
    const group = {
        licenses: [{ total_cif: "100", items: { cat: cell } }],
        item_groups: [{ key: "cat", name: "FOIL - S1", sion: "S1", product_category: "FOIL" }],
        totals: { items: { cat: cell } },
        item_summary: [
            { item_name: "FOIL", sion: "S1", license_count: 1, total_qty: "500", available_qty: "499", planned_cif: "100" },
            { item_name: "QUEUE", sion: "S1", license_count: 26, total_qty: "2600", available_qty: "2600", planned_cif: "0" },
            { item_name: "REPORT", sion: "S1", license_count: 1, total_qty: "500", available_qty: "500", planned_cif: "0" },
        ],
    };

    it("shows one row per distinct item when the matrix merged them, keeping the matrix subtotal rows", () => {
        const { rows, subtotalRows } = itemSummaryDisplayRows(group);
        expect(rows.map(r => r.item_name)).toEqual(["FOIL", "QUEUE", "REPORT"]);
        expect(rows.map(r => r.license_count)).toEqual([1, 26, 1]);
        expect(rows.reduce((t, r) => t + Number(r.balance_qty), 0)).toBe(3599);
        expect(subtotalRows).toHaveLength(1);
        expect(subtotalRows[0].balance_qty).toBe("3599");
    });

    it("keeps the matrix rows when they already show every item", () => {
        const one = { ...group, item_summary: [group.item_summary[0]] };
        const { rows, subtotalRows } = itemSummaryDisplayRows(one);
        expect(rows).toBe(subtotalRows);
        expect(rows).toHaveLength(1);
    });
});
