import type { ReactNode } from "react";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DRILLDOWN_PKO, PKO, PALM_KERNEL_OIL, PRODUCTS_MISMATCH, PRODUCTS_RECONCILED } from "./itemReport/__fixtures__/products";
import { buildItemReportProductDrilldownPath, buildItemReportProductsPath } from "./reportPaths";
import { buildItemReportPath } from "./reportPaths";
import { reportQueryString } from "./itemReport/reportQueryString";
import type { ProductReport } from "./itemReport/productTypes";

const get = vi.fn();
const post = vi.fn();
const downloadLicenceItems = vi.fn();
vi.mock("@/api/axios", () => ({ default: { get: (...args: unknown[]) => get(...args), post: (...args: unknown[]) => post(...args) } }));
vi.mock("../../api/axios", () => ({ default: { get: (...args: unknown[]) => get(...args), post: (...args: unknown[]) => post(...args) } }));
vi.mock("./itemReport/exportLicenceItems", () => ({ downloadLicenceItems: (...args: unknown[]) => downloadLicenceItems(...args) }));
vi.mock("@/components/ui/select", () => ({
    Select: ({ value, onValueChange, children }: { value: string; onValueChange: (v: string) => void; children: ReactNode }) => (
        <select aria-label="Planning Status" value={value} onChange={(e) => onValueChange(e.target.value)}>{children}</select>
    ),
    SelectTrigger: () => null,
    SelectValue: () => null,
    SelectContent: ({ children }: { children: ReactNode }) => <>{children}</>,
    SelectItem: ({ value, children }: { value: string; children: ReactNode }) => <option value={value}>{children}</option>,
}));

import ItemReport from "./ItemReport";
import { AuthContext } from "@/context/AuthContext";

const rows = [
    { id: 7001, license_id: 501, license_number: "0311012345", license_date: "2026-01-02",
      license_expiry_date: "2027-01-01", ledger_date: "2026-02-01", exporter_name: "Test exporter",
      serial_number: 3, total_cif: 123456.78, balance_cif: 98000, quantity: 52, debited_cif: 70, hs_code: "00123456", product_description: "PKO refined",
      item_names: [{ id: 11, name: "PKO" }], product_keys: [PKO.key] },
    { id: 7002, license_id: 501, license_number: "0311012345", license_date: "2026-01-02",
      license_expiry_date: "2027-01-01", ledger_date: "2026-02-01", exporter_name: "Test exporter",
      serial_number: 4, hs_code: "15132110", product_description: "Palm kernel oil shipment",
      item_names: [{ id: 12, name: "PALM KERNEL OIL" }], product_keys: [PALM_KERNEL_OIL.key] },
];
const headers = ["SR NO", "DFIA NO", "EXPIRY DT", "TOTAL CIF", "BALANCE CIF", "HSN CODE", "DESCRIPTION", "ITEM NAME",
    "TOTAL QTY", "DEBITED QTY", "DEBITED CIF", "BALANCE QTY", "UNIT PRICE", "PLANNED CIF"];

let productsResponse: ProductReport;
let drilldownImpl: () => Promise<{ data: unknown }>;
let importRows: typeof rows;
const calls = (needle: string) => get.mock.calls.map(([u]) => String(u)).filter((u) => u.includes(needle));
const productCalls = () => calls("/products/").filter((u) => !u.includes("/drilldown/"));

beforeEach(() => {
    localStorage.removeItem("itemReport.savedRules");
    get.mockReset();
    post.mockReset();
    downloadLicenceItems.mockReset();
    productsResponse = { ...PRODUCTS_RECONCILED, items: rows };
    importRows = rows;
    drilldownImpl = async () => ({ data: DRILLDOWN_PKO });
    get.mockImplementation(async (url: string) => {
        if (url.startsWith("reports/item-report/products/drilldown/")) return drilldownImpl();
        if (url.startsWith("reports/item-report/products/")) {
            const search = new URL(url, "http://x").searchParams.get("search");
            const items = productsResponse.items;
            return { data: { ...productsResponse, items: search ? items?.filter(row =>
                row.product_description?.toLowerCase().includes(search.toLowerCase())
                || row.hs_code?.startsWith(search)) : items } };
        }
        if (url.startsWith("reports/item-report/?")) return { data: { items: importRows, total_items: importRows.length } };
        if (url.startsWith("masters/item-names/?")) return { data: { results: [{ id: 12, name: "PALM KERNEL OIL" }, { id: 13, name: "NEW MASTER ITEM" }] } };
        if (url === "item-report/available-items/?scope=report") return { data: [{ id: 11, name: "PKO" }, { id: 12, name: "PALM KERNEL OIL" }] };
        return { data: [] };
    });
    post.mockImplementation(async (_url, { changes }) => ({
        data: { propagation: [{
            import_item_id: 7001, applied_ids: [7001, 7003], conflicts: 0, overridden: 0,
            approval: { id: 1, version: post.mock.calls.length, items: changes[0].item_ids.map((id: number) => (
                { id, name: id === 12 ? "PALM KERNEL OIL" : "PKO" }
            )) },
        }] },
    }));
});

const renderPage = (entry = "/reports/item-report") => render(
    <AuthContext.Provider value={{ hasRole: () => true } as never}>
        <MemoryRouter initialEntries={[entry]}><ItemReport /></MemoryRouter>
    </AuthContext.Provider>,
);
const table = () => screen.findByRole("table", { name: "Licence import items" });
const importTab = () => screen.getByRole("tab", { name: "By import item" });
const productTab = () => screen.getByRole("tab", { name: "By product (Item Name × SION)" });
const assertTable = async () => {
    const list = await table();
    expect(within(list).getAllByRole("columnheader").map((cell) => cell.textContent)).toEqual(headers);
    expect(within(list).getByRole("rowheader", { name: /0311012345/ })).toHaveAttribute("rowspan", "2");
    const body = within(list.querySelector("tbody")!);
    expect(body.getByText("1,23,456.78")).toHaveAttribute("rowspan", "2");
    expect(within(list).getByText("01/01/27")).toHaveAttribute("rowspan", "2");
    expect(body.getByText("52.00")).not.toHaveAttribute("rowspan");
    expect(within(list).getByText("00123456")).toBeInTheDocument();
    expect(within(list).getByText("PKO refined")).toBeInTheDocument();
    expect(within(list).getByText("Palm kernel oil shipment")).toBeInTheDocument();
};

describe("Item Report — licence-wise views", () => {
    it("shows exactly two tabs and the same grouped table in both without refetching on return", async () => {
        const user = userEvent.setup();
        renderPage();
        expect(screen.getAllByRole("tab")).toEqual([productTab(), importTab()]);
        await assertTable();
        expect(productCalls()[0]).toContain("include_items=1");
        expect(calls("reports/item-report/?")).toHaveLength(0);
        await user.click(importTab());
        await assertTable();
        expect(calls("reports/item-report/?")).toHaveLength(1);
        expect(calls("reports/item-report/?")[0]).toContain("layout=list");
        await user.click(productTab());
        await assertTable();
        expect(productCalls()).toHaveLength(1);
        await user.click(importTab());
        await assertTable();
        expect(calls("reports/item-report/?")).toHaveLength(1);
    });

    it("selects an Item Name × SION context and retains on-demand licence references", async () => {
        const user = userEvent.setup();
        renderPage();
        const selector = await screen.findByLabelText("Product / SION");
        await user.selectOptions(selector, PKO.key);
        const list = await table();
        expect(within(list).getByText("PKO refined")).toBeInTheDocument();
        expect(within(list).queryByText("Palm kernel oil shipment")).not.toBeInTheDocument();
        expect(calls("/drilldown/")).toHaveLength(0);
        await user.click(screen.getByRole("button", { name: "Show licence references" }));
        expect(await screen.findByText(/BOE-7788/)).toHaveTextContent("BOE-7788 (01-02-2026) · Qty 120.125 · CIF 600.00 · Import item #3");
        expect(screen.getByText(/INV-2026-9/)).toBeInTheDocument();
        expect(new URL(calls("/drilldown/")[0], "http://x").searchParams.get("key")).toBe(PKO.key);
    });

    it("searches import-item descriptions within the product dataset", async () => {
        const user = userEvent.setup();
        renderPage();
        await table();
        await user.type(screen.getByLabelText("Product description or HSN code"), "shipment");
        await waitFor(() => expect(screen.queryByText("PKO refined")).not.toBeInTheDocument());
        expect(await screen.findByText("Palm kernel oil shipment")).toBeInTheDocument();
        expect(calls("reports/item-report/?")).toHaveLength(0);
    });

    it("shows reconciliation and drill-down failures", async () => {
        const user = userEvent.setup();
        productsResponse = { ...PRODUCTS_MISMATCH, items: rows };
        drilldownImpl = async () => { throw new Error("boom"); };
        renderPage();
        expect(await screen.findByTestId("reconciliation-badge")).toHaveTextContent("balance_cif");
        await user.selectOptions(screen.getByLabelText("Product / SION"), PKO.key);
        await user.click(screen.getByRole("button", { name: "Show licence references" }));
        expect(await screen.findByText(/Failed to load licence details/)).toBeInTheDocument();
    });

    it("adds and removes mappings while preserving the report", async () => {
        const user = userEvent.setup();
        importRows = [...rows, { ...rows[0], id: 7003, license_id: 502, license_number: "0311099999" }];
        renderPage();
        await user.click(importTab());
        const region = await screen.findByRole("region", { name: "Scrollable licence item list" });
        region.scrollTop = 120;
        region.scrollLeft = 200;
        const row = within(region).getByRole("combobox", { name: /Item Names for 0311012345, serial 3/ }).closest("tr")!;
        const propagated = within(region).getByRole("combobox", { name: /Item Names for 0311099999, serial 3/ }).closest("tr")!;
        const unrelated = within(region).getByText("Palm kernel oil shipment").closest("tr")!;
        await user.type(within(row).getByRole("combobox"), "PALM KERNEL");
        await user.click(await screen.findByRole("option", { name: "PALM KERNEL OIL" }));
        await waitFor(() => expect(propagated).toHaveTextContent("PALM KERNEL OIL"));
        expect(row).toHaveTextContent("PALM KERNEL OIL");
        expect(within(propagated).getByText("PKO", { exact: true })).toBeInTheDocument();
        expect(post).toHaveBeenLastCalledWith("licenses/501/import-item-names/save/?return=changes", {
            extend_sion: true,
            allow_multiple: true,
            changes: [{ import_item_id: 7001, item_ids: [11, 12], expected_item_ids: [11], scope: "global" }],
        });
        await user.click(within(row).getByRole("button", { name: "Remove PALM KERNEL OIL" }));
        await waitFor(() => expect(within(row).getByText("Saved")).toBeInTheDocument());
        expect(within(row).queryByRole("button", { name: "Remove PALM KERNEL OIL" })).not.toBeInTheDocument();
        expect(propagated).not.toHaveTextContent("PALM KERNEL OIL");
        expect(unrelated).toHaveTextContent("PALM KERNEL OIL");
        expect(region.scrollTop).toBe(120);
        expect(region.scrollLeft).toBe(200);
        expect(importTab()).toHaveAttribute("aria-selected", "true");
        expect(calls("reports/item-report/?")).toHaveLength(1);
        expect(productCalls()).toHaveLength(1);
    });

    it("queues rapid chip changes against the last confirmed IDs", async () => {
        const user = userEvent.setup();
        let completeFirstSave!: () => void;
        const firstSave = new Promise<void>(resolve => { completeFirstSave = resolve; });
        const save = post.getMockImplementation()!;
        post.mockImplementationOnce(async (...args) => {
            await firstSave;
            return save(...args);
        });
        renderPage();
        await user.click(importTab());
        const input = await screen.findByRole("combobox", { name: /Item Names.*serial 3/ });
        const row = input.closest("tr")!;
        await user.type(input, "PALM KERNEL");
        await user.click(await screen.findByRole("option", { name: "PALM KERNEL OIL" }));
        expect(input).toHaveAttribute("aria-expanded", "true");
        expect(input).toHaveValue(""); // picking an option clears the search text, the menu stays open
        expect(within(row).getByText("Saving…")).toBeInTheDocument();
        await user.click(within(row).getByRole("button", { name: "Remove PKO" }));
        expect(within(row).getByText("1 selected")).toBeInTheDocument();
        expect(post).toHaveBeenCalledTimes(1);

        await act(async () => completeFirstSave());
        expect(post.mock.calls[1]?.[1].changes[0]).toMatchObject({ item_ids: [12], expected_item_ids: [11, 12] });
        expect(within(row).getByText("Saved")).toBeInTheDocument();
        expect(within(row).getByRole("button", { name: "Remove PALM KERNEL OIL" })).toBeInTheDocument();
    });

    it("assigns an unmapped row from the master and keeps the cached product tab", async () => {
        const user = userEvent.setup();
        importRows = [{ ...rows[0], item_names: [] }, rows[1]];
        post.mockResolvedValueOnce({ data: { mapping_change: 91, propagation: [{
            import_item_id: 7001, applied_ids: [7001], conflicts: 0, overridden: 0,
            approval: { item: { id: 13, name: "NEW MASTER ITEM" } },
        }] } });
        renderPage();
        await table();
        await user.click(importTab());
        const edit = await screen.findByRole("combobox", { name: /Item Names.*serial 3/ });
        const row = edit.closest("tr")!;
        await user.type(within(row).getByRole("combobox"), "NEW MASTER");
        await user.click(await screen.findByRole("option", { name: "NEW MASTER ITEM" }));
        expect(await within(row).findByText("NEW MASTER ITEM")).toBeInTheDocument();
        expect(post.mock.calls[0][1].changes[0].expected_item_ids).toEqual([]);
        expect(calls("masters/item-names/?")[0]).toContain("is_active=true");
        expect(screen.getByRole("combobox", { name: /Item Names.*serial 4/ })).toBeEnabled();
        await user.click(productTab());
        expect(await within(await table()).findByText("NEW MASTER ITEM")).toBeInTheDocument();
        expect(screen.getByText(/Product grouping and totals reflect the loaded report/)).toBeInTheDocument();
        expect(calls("reports/item-report/?")).toHaveLength(1);
        expect(productCalls()).toHaveLength(1);
    });

    it("keeps the previous mapping and shows the backend error when a save fails", async () => {
        const user = userEvent.setup();
        post.mockRejectedValueOnce({ response: { data: { detail: "Mapping was changed by another user." } } });
        renderPage();
        await user.click(importTab());
        const input = await screen.findByRole("combobox", { name: /Item Names.*serial 3/ });
        const row = input.closest("tr")!;
        await user.click(within(row).getByRole("button", { name: "Remove PKO" }));
        expect(await within(row).findByRole("alert")).toHaveTextContent("Mapping was changed by another user.");
        expect(within(row).getByText("PKO")).toBeInTheDocument();
        expect(input).toBeEnabled();
        expect(calls("reports/item-report/?")).toHaveLength(1);
    });

    it("keeps licence and planning filters when switching datasets", async () => {
        const user = userEvent.setup();
        renderPage();
        await table();
        await user.click(screen.getByRole("button", { name: /^Filters$/ }));
        await user.type(screen.getByLabelText("Licence numbers"), "0311012345, 0311099999 0311012345");
        await user.selectOptions(screen.getByRole("combobox", { name: "Planning Status" }), "unplanned");
        await waitFor(() => expect(productCalls().slice(-1)[0]).toContain("planning_status=unplanned"), { timeout: 3000 });
        await user.click(importTab());
        await waitFor(() => expect(calls("reports/item-report/?").slice(-1)[0]).toContain("planning_status=unplanned"));
        const url = new URL(calls("reports/item-report/?").slice(-1)[0]!, "http://x");
        expect(url.searchParams.get("license_numbers")).toBe("0311012345,0311099999");
        expect(screen.getByLabelText("Licence numbers")).toHaveValue("0311012345, 0311099999 0311012345");
    });

    it("searches by an HSN prefix from the toolbar and resets the filter", async () => {
        const user = userEvent.setup();
        renderPage();
        await assertTable();
        const search = screen.getByRole("searchbox", { name: "Product description or HSN code" });
        await user.type(search, "0012");
        await waitFor(() => expect(within(screen.getByRole("table")).queryByText("Palm kernel oil shipment")).not.toBeInTheDocument());
        expect(productCalls().slice(-1)[0]).toContain("search=0012");

        await user.click(screen.getByRole("button", { name: /^Filters$/ }));
        await user.click(screen.getByRole("button", { name: /^Reset$/ }));
        expect(screen.getByRole("searchbox")).toHaveValue("");
        expect(await screen.findByText("Palm kernel oil shipment")).toBeInTheDocument();
        await assertTable();
        expect(productCalls().slice(-1)[0]).not.toContain("search=");
    });

    it("exports the same filtered groups and shared totals for both tabs", async () => {
        const user = userEvent.setup();
        renderPage();
        await table();
        const selector = await screen.findByLabelText("Product / SION");
        await user.selectOptions(selector, PKO.key);
        await waitFor(() => expect(screen.getByRole("button", { name: /Export/ })).toBeEnabled());
        await user.click(screen.getByRole("button", { name: /Export/ }));
        expect(downloadLicenceItems).toHaveBeenLastCalledWith([[rows[0]]],
            [123456.78, 98000, 52, 0, 70, 0, null, 0], expect.any(Object), expect.any(Number), "item_report_products.xlsx");
        await user.click(importTab());
        await table();
        await waitFor(() => expect(screen.getByRole("button", { name: /Export/ })).toBeEnabled());
        await user.click(screen.getByRole("button", { name: /Export/ }));
        expect(downloadLicenceItems).toHaveBeenLastCalledWith([rows],
            [123456.78, 98000, 52, 0, 70, 0, null, 0], expect.any(Object), expect.any(Number), "item_report.xlsx");
        expect(productCalls()).toHaveLength(1);
        expect(calls("reports/item-report/?")).toHaveLength(1);
    });
});

describe("query builders", () => {
    it("omits license_numbers when empty (Planned Report query unchanged)", () => {
        expect(reportQueryString({ format: "json" })).not.toContain("license_numbers");
        expect(reportQueryString({ format: "json", licenseNumbers: "  " })).not.toContain("license_numbers");
        expect(buildItemReportPath({ format: "json", licenseNumbers: "A1 B2" })).toContain("license_numbers=A1%2CB2");
    });

    it("builds products and drilldown paths", () => {
        expect(buildItemReportProductsPath({ format: "excel" })).toMatch(/^reports\/item-report\/products\/\?_format=excel/);
        expect(buildItemReportProductDrilldownPath("a b|E1", { format: "json" })).toContain("drilldown/?key=a+b%7CE1&");
    });
});

describe("Item Report filter engine", () => {
    it("debounces universal search for 300 ms and retains the leading zeros", async () => {
        vi.useFakeTimers();
        try {
            renderPage();
            await act(async () => vi.advanceTimersByTimeAsync(300));
            const search = screen.getByRole("searchbox", { name: "Product description or HSN code" });
            fireEvent.change(search, { target: { value: "001" } });
            await act(async () => vi.advanceTimersByTimeAsync(299));
            expect(productCalls()).toHaveLength(1);
            await act(async () => vi.advanceTimersByTimeAsync(1));
            expect(productCalls()).toHaveLength(2);
            expect(new URL(productCalls()[1], "http://x").searchParams.get("search")).toBe("001");
        } finally {
            vi.useRealTimers();
        }
    });

    it("hydrates search, standard filters, and the rule from a report URL", async () => {
        const params = new URLSearchParams({
            search: "0012", min_avail_qty: "50", is_restricted: "false", purchase_status: "GE,IP",
            rule: '{"operator":"AND","conditions":[{"field":"norm","comparator":"IS_EMPTY","value":""}]}',
        });
        renderPage(`/reports/item-report?${params}`);
        await table();
        expect(screen.getByRole("searchbox")).toHaveValue("0012");
        const sent = new URL(productCalls()[0], "http://x").searchParams;
        for (const [key, value] of params) expect(sent.get(key)).toBe(value);
    });

    it("builds a nested rule, saves and reloads it, and applies it with a changed standard filter", async () => {
        const user = userEvent.setup();
        renderPage();
        await table();
        await user.click(screen.getByText("Advanced rules"));
        await user.click(screen.getByRole("button", { name: "Group" }));
        const group = document.querySelector<HTMLElement>('[data-expression-group="nested"]')!;
        await user.selectOptions(within(group).getByLabelText("Nested group logic"), "OR");
        expect(screen.getByRole("button", { name: "Apply rule" })).toBeDisabled();
        await user.type(within(group).getByLabelText("Condition 1 value"), "0012");
        await user.type(screen.getByRole("textbox", { name: "Rule set name" }), "Oil rule");
        const save = screen.getByRole("button", { name: "Save rule set" });
        expect(await screen.findByText("2 matching import items")).toBeInTheDocument();
        await waitFor(() => expect(save).toBeEnabled());
        await user.click(save);
        await user.clear(within(group).getByLabelText("Condition 1 value"));
        await user.selectOptions(screen.getByLabelText("Load saved rule set"), "Oil rule");
        expect(within(group).getByLabelText("Condition 1 value")).toHaveValue("0012");
        await user.click(screen.getByRole("button", { name: "Apply rule" }));
        await waitFor(() => expect(productCalls().slice(-1)[0]).toContain("rule="));
        expect(await screen.findByText("2 matching import items")).toBeInTheDocument();

        await user.click(screen.getByRole("button", { name: /^Filters$/ }));
        await user.selectOptions(screen.getByLabelText("Min Qty"), "50");
        await waitFor(() => expect(productCalls().slice(-1)[0]).toContain("min_avail_qty=50"));
        const sent = new URL(productCalls().slice(-1)[0], "http://x").searchParams;
        expect(JSON.parse(sent.get("rule")!)).toEqual({
            operator: "AND",
            conditions: [{ operator: "OR", conditions: [{ field: "HSN", comparator: "STARTS_WITH", value: "0012" }] }],
        });
    });

    it("shows loading and reports a rejected rule returned by the API", async () => {
        let rejectProduct!: (failure: unknown) => void;
        const original = get.getMockImplementation()!;
        get.mockImplementation((url: string, ...args: unknown[]) => {
            if (url.startsWith("reports/item-report/products/")) {
                return new Promise((_resolve, reject) => { rejectProduct = reject; });
            }
            return original(url, ...args);
        });
        const rule = encodeURIComponent('{"operator":"AND","conditions":[]}');
        renderPage(`/reports/item-report?rule=${rule}`);
        expect(await screen.findByRole("status", { name: "Loading Item Report" })).toBeInTheDocument();
        await userEvent.click(screen.getByText("Advanced rules (applied)"));
        await act(async () => rejectProduct({ response: { data: { rule: "Duplicate rule conditions are not allowed." } } }));
        expect(await screen.findByText("Duplicate rule conditions are not allowed.")).toBeInTheDocument();
        expect(screen.getByText("Unable to load the Item Report.")).toBeInTheDocument();
        expect(screen.getByRole("button", { name: /Export/ })).toBeDisabled();
    });

    it("exports all matching licences while viewing a later page", async () => {
        const user = userEvent.setup();
        productsResponse.items = Array.from({ length: 26 }, (_, index) => ({
            ...rows[0], id: index + 1, license_id: index + 1, license_number: `ITEM-${String(index + 1).padStart(2, "0")}`,
        }));
        renderPage();
        await table();
        await user.click(await screen.findByRole("button", { name: "Next page" }));
        expect(await screen.findByRole("rowheader", { name: /ITEM-26/ })).toBeInTheDocument();
        expect(screen.queryByRole("rowheader", { name: /ITEM-01/ })).not.toBeInTheDocument();
        const exportButton = screen.getByRole("button", { name: /Export/ });
        await waitFor(() => expect(exportButton).toBeEnabled());
        await user.click(exportButton);
        expect(downloadLicenceItems.mock.calls[0][0]).toHaveLength(26);
    });
});
