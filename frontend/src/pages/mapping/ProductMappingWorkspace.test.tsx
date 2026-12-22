import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, expect, it, vi } from "vitest";
import api from "@/api/axios";
import ProductMappingWorkspace from "./ProductMappingWorkspace";

vi.mock("@/api/axios", () => ({ default: { get: vi.fn(), post: vi.fn() } }));

const primary = { id: 7, name: "SUNFLOWER OIL" };
const secondary = { id: 8, name: "OLIVE OIL" };
const row = {
    key: "oil:001500", description: "Refined oil", hsn: "001500", sions: ["E126"],
    items: [primary], mixed: false, version: 2, source_id: 42, source_revision: 1, occurrences: 2, licences: ["00042"],
    related: [], pending: true, reapproval: false,
};
const newRow = { ...row, key: "additive:09083190", description: "Food additive", hsn: "09083190", items: [], version: 0, source_id: 43 };
const similar = { ...row, key: "other-oil:001500", description: "Oil refined", source_id: 44, items: [], approved: false, similarity: 90 };
const differentHsn = { ...similar, key: "other-oil:001600", description: "Refined oil grade 2", source_id: 45, hsn: "001600" };
const operational = {
    kind: "boe", id: 10, document_id: 10, import_item_id: 42, source_revision: 1, number: "BOE-11", licence_number: "00042",
    serial_number: 2, hsn: "001500", product_name: "Refined oil", planning_item: null, status: "PENDING",
    identity: { item_id: null, description: "Refined oil", hsn: "" },
};
const allotment = { ...operational, kind: "allotment", number: "AL-11", product_name: "Linked allotment oil" };
const conflicting = { ...operational, id: 12, document_id: 12, number: "BOE-12", planning_item: primary };
const count = { import: 26, boe: 2, allotment: 1 };
const listings = () => vi.mocked(api.get).mock.calls.filter(([path]) => path.endsWith("/approvals/"));

function setup(canApply = true, sourceChanged = false) {
    let importConfirmed = false;
    let operationalConfirmed = false;
    vi.mocked(api.get).mockImplementation(async (path, options) => {
        if (path.startsWith("masters/")) return { data: { results: [primary, secondary] } };
        const params = options?.params;
        if (path.endsWith("/confirm-product/")) {
            return { data: { eligible: params?.row_id === conflicting.id ? { boe: 0, allotment: 0 } : { boe: 1, allotment: 1 },
                excluded: { boe: 0, allotment: 0 },
                already_confirmed: { boe: 0, allotment: 0 }, conflicts: [conflicting],
                matches: { boe: [{ id: 10, number: "BOE-11", licence_number: "00042" }], allotment: [] } } };
        }
        const counts = { ...count, import: count.import - Number(importConfirmed), boe: count.boe - Number(operationalConfirmed),
            allotment: count.allotment - Number(operationalConfirmed) };
        if (params?.tab === "operational") {
            const rows = operationalConfirmed ? [conflicting] : [operational, allotment, conflicting];
            return { data: { rows, total: rows.length, can_apply: canApply, counts } };
        }
        const items = params?.offset || params?.q ? [newRow] : [
            ...(importConfirmed ? [] : [{ ...row, reapproval: sourceChanged, related: [similar, differentHsn] }]), { ...newRow, related: [similar] },
        ];
        return { data: { rows: items, total: params?.q ? 1 : counts.import, can_apply: canApply, counts } };
    });
    vi.mocked(api.post).mockImplementation(async (path, payload) => {
        if (path.endsWith("/confirm-product/")) {
            if ((payload as { preview?: boolean })?.preview) return { data: { eligible: { boe: 1, allotment: 1 },
                already_confirmed: { boe: 0, allotment: 0 }, conflicts: [], excluded: { boe: 0, allotment: 0 } } };
            operationalConfirmed = true;
            return { data: { affected_ids: { boe: [10], allotment: [10] }, updated: { boe: 1, allotment: 1 },
                removed_pending: { boe: 1, allotment: 1 }, conflicts: [conflicting], excluded: { boe: 0, allotment: 0 },
                already_confirmed: { boe: 0, allotment: 0 } } };
        }
        importConfirmed = true;
        return { data: { applied: 2, conflicts: 0, overridden: 0, confirmed_keys: [row.key, similar.key], counts: { ...count, import: 25 } } };
    });
    render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter><ProductMappingWorkspace /></MemoryRouter>
    </QueryClientProvider>);
    return userEvent.setup();
}

beforeEach(() => {
    vi.mocked(api.get).mockReset();
    vi.mocked(api.post).mockReset();
});

it("shows exactly two counted tabs and confirms one canonical name and an explicitly picked same-HSN candidate", async () => {
    const user = setup();
    const table = await screen.findByRole("table", { name: "Product mappings" });
    expect(screen.getAllByRole("tab").map((tab) => tab.textContent)).toEqual([
        "Licence Import Item (26)", "BOE & Allotment (3)",
    ]);
    expect(within(table).getAllByRole("columnheader").map((header) => header.textContent)).toEqual([
        "ORIGINAL ITEM DESCRIPTION", "HSN", "SION", "SELECT ITEM NAME",
    ]);
    const importRow = within(table).getAllByRole("row")[1];
    expect(within(importRow).getByText("001500")).toBeInTheDocument();
    expect(within(importRow).getByText("E126")).toBeInTheDocument();
    expect(await within(importRow).findByText(primary.name)).toBeInTheDocument();
    await user.click(within(importRow).getByText("Similar descriptions (2)"));
    expect(within(importRow).getByText(/Different HSN/)).toBeVisible();
    await user.click(within(importRow).getByRole("checkbox", { name: "Include in confirmation for Oil refined" }));
    const region = screen.getByRole("region", { name: "Scrollable product mappings" });
    region.scrollTop = 94;
    region.scrollLeft = 48;
    await user.type(within(importRow).getByRole("combobox"), "olive");
    await screen.findByRole("option", { name: secondary.name });
    await user.keyboard("{ArrowDown}{Enter}");
    expect(api.post).not.toHaveBeenCalled();
    expect(within(importRow).getByText(secondary.name)).toBeVisible();
    await user.click(within(importRow).getByRole("button", { name: "CONFIRM" }));
    await screen.findByText("Mapping confirmed. 2 import items updated.");
    await waitFor(() => expect(importRow).not.toBeInTheDocument());
    expect(api.post).toHaveBeenCalledExactlyOnceWith(expect.stringMatching(/approvals\/save\/$/), {
        workspace: true, source_id: 42, source_revision: 1, description: row.description, hsn_code: row.hsn,
        item_ids: [8], expected_version: 2,
        candidates: [{ source_id: 44, source_revision: 1, description: similar.description, hsn_code: similar.hsn, expected_version: 2 }],
    });
    expect(screen.getByRole("tab", { name: "Licence Import Item (25)" })).toBeInTheDocument();
    expect(listings()).toHaveLength(1);
    expect(within(table).queryByText("Similar descriptions (1)")).not.toBeInTheDocument();
    expect(region.scrollTop).toBe(94);
    expect(region.scrollLeft).toBe(48);
});

it("keeps the Active licences only switch on by default and drops active_only when turned off", async () => {
    const user = setup();
    await screen.findByRole("table", { name: "Product mappings" });
    const toggle = screen.getByRole("switch", { name: "Active licences only" });
    expect(toggle).toBeChecked();
    expect(listings().slice(-1)[0]?.[1]?.params).toMatchObject({ active_only: true });
    await user.click(toggle);
    await waitFor(() => expect(listings().slice(-1)[0]?.[1]?.params).not.toHaveProperty("active_only"));
});

it("sends the exact HSN filter and retains the overall tab counts", async () => {
    const user = setup();
    await screen.findByRole("table", { name: "Product mappings" });
    await user.click(screen.getByRole("button", { name: "Filters" }));
    await user.type(screen.getByRole("searchbox", { name: "Exact HSN code" }), "001500");
    await waitFor(() => {
        const calls = listings();
        expect(calls[calls.length - 1]?.[1]?.params).toMatchObject({ tab: "import", hsn: "001500", offset: 0 });
    });
    expect(screen.getByRole("tab", { name: "Licence Import Item (26)" })).toBeVisible();
});

it("preserves pagination and the draft selection when confirmation fails", async () => {
    const user = setup();
    await screen.findByText(row.description);
    await user.click(screen.getByRole("button", { name: "Next page" }));
    await waitFor(() => expect(listings().slice(-1)[0]?.[1]?.params.offset).toBe(25));
    const table = await screen.findByRole("table", { name: "Product mappings" });
    vi.mocked(api.post).mockRejectedValueOnce({ response: { data: { detail: "Another user changed this approval." } } });
    await user.type(within(table).getByRole("combobox"), "olive");
    await user.click(await screen.findByRole("option", { name: secondary.name }));
    await user.click(within(table).getByRole("button", { name: "CONFIRM" }));
    expect(await within(table).findByRole("alert")).toHaveTextContent("Another user changed");
    expect(within(table).getByText(secondary.name)).toBeVisible();
    expect(within(table).getByText(newRow.description)).toBeVisible();
    const pageRequests = listings().filter(([, options]) => options?.params.offset === 25);
    expect(pageRequests).toHaveLength(1);
});

it("reviews and confirms both sources in one POST and removes only affected pending rows", async () => {
    const user = setup();
    await screen.findByText(row.description);
    const importSearch = screen.getByRole("searchbox", { name: "Search descriptions, HSN or licence" });
    await user.type(importSearch, "09083190");
    await waitFor(() => expect(listings().slice(-1)[0]?.[1]?.params.q).toBe("09083190"));
    await user.click(screen.getByRole("tab", { name: "BOE & Allotment (3)" }));
    const table = await screen.findByRole("table", { name: "BOE & Allotment product mapping" });
    expect(within(table).getAllByRole("columnheader").map((header) => header.textContent)).toEqual([
        "", "SOURCE TYPE", "REFERENCE NUMBER", "PRODUCT NAME / ITEM NAME", "PLANNING ITEM NAME",
    ]);
    expect(within(table).getByText("AL-11")).toBeVisible();
    const boe = within(table).getByText("BOE-11").closest("tr")!;
    const planning = within(boe).getByRole("combobox", { name: "Planning Item Name for BOE BOE-11" });
    await user.type(planning, "olive");
    await user.click(await screen.findByRole("option", { name: secondary.name }));
    expect(within(boe).getByText(secondary.name)).toBeVisible();
    await user.click(within(boe).getByRole("button", { name: "Clear selection" }));
    expect(within(boe).getByRole("button", { name: "Review matching records" })).toBeDisabled();
    await user.type(planning, "olive");
    await user.click(await screen.findByRole("option", { name: secondary.name }));
    await user.click(within(boe).getByRole("button", { name: "Review matching records" }));
    expect(await within(boe).findByText("Eligible · BOE 1 · Allotment 1 · Total 2")).toBeVisible();
    await user.click(within(boe).getByText("1 conflicting record"));
    expect(within(boe).getByText("BOE BOE-12 · SUNFLOWER OIL")).toBeVisible();
    expect(api.post).not.toHaveBeenCalled();
    const region = screen.getByRole("region", { name: "Scrollable boe & allotment product mapping" });
    region.scrollTop = 80;
    region.scrollLeft = 32;
    const before = listings().length;
    await user.click(within(boe).getByRole("button", { name: "CONFIRM & UPDATE ALL" }));
    expect(await screen.findByText("Planning Item Names updated · BOE 1 · Allotment 1 · Total 2")).toBeVisible();
    expect(api.post).toHaveBeenCalledExactlyOnceWith(expect.stringMatching(/confirm-product\/$/), {
        bulk: true, kind: "boe", row_id: 10, document_id: 10,
        identity: operational.identity, planning_item_id: 8, expected_planning_item_id: null,
    });
    expect(within(table).queryByText("BOE-11")).not.toBeInTheDocument();
    expect(within(table).queryByText("AL-11")).not.toBeInTheDocument();
    expect(within(table).getByText("BOE-12")).toBeVisible();
    expect(screen.getByRole("tab", { name: "BOE & Allotment (1)" })).toBeVisible();
    expect(listings()).toHaveLength(before);
    expect(region.scrollTop).toBe(80);
    expect(region.scrollLeft).toBe(32);
    expect(screen.queryByRole("combobox", { name: "Status" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "Licence Import Item (26)" }));
    expect(importSearch).toBeVisible();
    expect(importSearch).toHaveValue("09083190");
});

it("reviews and updates selected BOE and allotment documents in bulk", async () => {
    const user = setup();
    await screen.findByText(row.description);
    await user.click(screen.getByRole("tab", { name: "BOE & Allotment (3)" }));
    const table = await screen.findByRole("table", { name: "BOE & Allotment product mapping" });
    await user.click(within(table).getByRole("checkbox", { name: "Select documents on this page" }));
    await user.click(within(table).getByRole("checkbox", { name: "Select BOE BOE-12" }));
    const bulk = screen.getByRole("region", { name: "Bulk Planning Item mapping" });
    expect(within(bulk).getByText("2 documents selected")).toBeVisible();
    await user.type(within(bulk).getByRole("combobox", { name: "Bulk Planning Item Name" }), "olive");
    await user.click(await screen.findByRole("option", { name: secondary.name }));
    expect(within(bulk).queryByRole("button", { name: "Confirm bulk update" })).not.toBeInTheDocument();
    await user.click(within(bulk).getByRole("button", { name: "Review selected documents" }));
    expect(await within(bulk).findByText("Eligible · BOE 1 · Allotment 1 · Total 2")).toBeVisible();
    const request = {
        bulk: true, planning_item_id: secondary.id, documents: [
            { kind: "boe", document_id: operational.document_id, product_name: operational.product_name },
            { kind: "allotment", document_id: allotment.document_id, product_name: allotment.product_name },
        ],
    };
    expect(api.post).toHaveBeenNthCalledWith(1, expect.stringMatching(/confirm-product\/$/), { ...request, preview: true });
    const before = listings().length;
    await user.click(within(bulk).getByRole("button", { name: "Confirm bulk update" }));
    expect(api.post).toHaveBeenNthCalledWith(2, expect.stringMatching(/confirm-product\/$/), request);
    await screen.findByText("Planning Item Names updated · BOE 1 · Allotment 1 · Total 2");
    expect(within(table).queryByText("BOE-11")).not.toBeInTheDocument();
    expect(within(table).queryByText("AL-11")).not.toBeInTheDocument();
    expect(within(table).getByText("BOE-12")).toBeVisible();
    expect(listings()).toHaveLength(before);
});

it("selects matching documents across pages with no document limit", async () => {
    const user = setup();
    await screen.findByText(row.description);
    vi.mocked(api.get).mockResolvedValueOnce({
        data: { rows: [operational], total: 1025, counts: count, can_apply: true },
    });
    await user.click(screen.getByRole("tab", { name: "BOE & Allotment (3)" }));
    const button = await screen.findByRole("button", { name: "Select all matching documents" });
    vi.mocked(api.get).mockResolvedValueOnce({
        data: { documents: Array.from({ length: 1025 }, (_, index) => ({
            kind: "boe", document_id: operational.document_id + index, product_name: operational.product_name,
        })) },
    });
    await user.click(button);
    expect(await screen.findByText("1,025 documents selected")).toBeVisible();
    expect(api.get).toHaveBeenLastCalledWith(expect.stringMatching(/approvals\/$/), expect.objectContaining({
        params: { view: "workspace", tab: "operational", q: "", select_matching: true },
    }));
    expect(api.post).not.toHaveBeenCalled();
});

it("blocks a second confirmation while a different source row's request is in flight", async () => {
    const user = setup();
    await screen.findByText(row.description);
    await user.click(screen.getByRole("tab", { name: "BOE & Allotment (3)" }));
    const boe = (await screen.findByText("BOE-11")).closest("tr")!;
    const allotment = screen.getByText("AL-11").closest("tr")!;

    for (const source of [boe, allotment]) {
        await user.type(within(source).getByRole("combobox"), "olive");
        await user.click(await screen.findByRole("option", { name: secondary.name }));
        await user.click(within(source).getByRole("button", { name: "Review matching records" }));
        expect(await within(source).findByRole("button", { name: "CONFIRM & UPDATE ALL" })).toBeEnabled();
    }

    let failRequest: (error: Error) => void = () => {};
    vi.mocked(api.post).mockImplementationOnce(() => new Promise((_, reject) => { failRequest = reject; }));
    await user.click(within(boe).getByRole("button", { name: "CONFIRM & UPDATE ALL" }));
    const secondConfirm = within(allotment).getByRole("button", { name: "CONFIRM & UPDATE ALL" });
    expect(secondConfirm).toBeDisabled();
    await user.click(secondConfirm);
    expect(api.post).toHaveBeenCalledTimes(1);
    failRequest(new Error("Connection interrupted"));
    expect(await within(boe).findByRole("alert")).toHaveTextContent("Try again");
    expect(secondConfirm).toBeEnabled();
});

it("requires explicit correction against the existing Planning Item Name", async () => {
    const user = setup();
    await screen.findByText(row.description);
    await user.click(screen.getByRole("tab", { name: "BOE & Allotment (3)" }));
    const existing = (await screen.findByText("BOE-12")).closest("tr")!;
    await user.type(within(existing).getByRole("combobox"), "olive");
    await user.click(await screen.findByRole("option", { name: secondary.name }));
    await user.click(within(existing).getByRole("button", { name: "Review matching records" }));
    const confirm = await within(existing).findByRole("button", { name: "CONFIRM & UPDATE ALL" });
    expect(confirm).toBeDisabled();
    await user.click(within(existing).getByRole("checkbox", { name: /Correct this record/ }));
    expect(within(existing).getByText("This BOE will be corrected and eligible linked allotments will be updated.")).toBeVisible();
    await user.click(within(existing).getByRole("button", { name: "CONFIRM CORRECTION" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledExactlyOnceWith(expect.stringMatching(/confirm-product\/$/),
        expect.objectContaining({ row_id: 12, expected_planning_item_id: primary.id, planning_item_id: secondary.id, correction: true })));
});

it("requires at least one Item Name while keeping the active filter", async () => {
    const user = setup();
    await screen.findByText(row.description);
    const search = screen.getByRole("searchbox", { name: "Search descriptions, HSN or licence" });
    await user.type(search, "09083190");
    await waitFor(() => expect(listings().slice(-1)[0]?.[1]?.params.q).toBe("09083190"));
    const table = await screen.findByRole("table", { name: "Product mappings" });
    const filteredRow = (await within(table).findByText(newRow.description)).closest("tr")!;
    await waitFor(() => expect(within(table).queryByText(row.description)).not.toBeInTheDocument());
    const confirm = within(filteredRow).getByRole("button", { name: "CONFIRM" });
    expect(confirm).toBeDisabled();
    await user.type(within(table).getByRole("combobox"), "olive");
    await user.click(await screen.findByRole("option", { name: secondary.name }));
    await user.click(within(filteredRow).getByRole("combobox"));
    await user.keyboard("{Backspace}{Escape}");
    expect(confirm).toBeDisabled();
    expect(search).toHaveValue("09083190");
    expect(api.post).not.toHaveBeenCalled();
});

it("shows assigned names to read-only users", async () => {
    setup(false);
    expect(await screen.findByText(primary.name)).toBeVisible();
    expect(screen.queryByRole("combobox", { name: /Select Item Names/ })).toBeNull();
    expect(screen.queryByRole("button", { name: "CONFIRM" })).toBeNull();
});

it("requires a fresh selection after a source edit and prevents simultaneous requests for the row", async () => {
    const user = setup(true, true);
    const table = await screen.findByRole("table", { name: "Product mappings" });
    const edited = within(table).getAllByRole("row")[1];
    const confirm = within(edited).getByRole("button", { name: "CONFIRM" });
    expect(within(edited).getByText("Source changed · reapproval required")).toBeVisible();
    expect(within(edited).queryByText(primary.name)).toBeNull();
    expect(confirm).toBeDisabled();
    await user.type(within(edited).getByRole("combobox"), "olive");
    await user.click(await screen.findByRole("option", { name: secondary.name }));
    let failRequest: (error: Error) => void = () => {};
    vi.mocked(api.post).mockImplementationOnce(() => new Promise((_, reject) => { failRequest = reject; }));
    await user.dblClick(confirm);
    expect(api.post).toHaveBeenCalledTimes(1);
    expect(confirm).toBeDisabled();
    failRequest(new Error("Connection interrupted"));
    expect(await within(edited).findByRole("alert")).toHaveTextContent("Try again");
    expect(within(edited).getByText(secondary.name)).toBeVisible();
});

it.each([
    ["import", "Licence Import Item", "Product mappings"],
    ["operational", "BOE & Allotment", "BOE & Allotment product mapping"],
])("shows loading, a genuine error, and the empty %s queue after retry", async (tab, label, tableName) => {
    if (tab === "import") {
        vi.mocked(api.get).mockRejectedValueOnce(new Error("HTTP 500"));
    }
    const user = setup();
    if (tab !== "import") {
        await screen.findByRole("table", { name: "Product mappings" });
        vi.mocked(api.get).mockRejectedValueOnce(new Error("HTTP 500"));
        await user.click(screen.getByRole("tab", { name: new RegExp(`^${label} `) }));
    }
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load pending records.");
    expect(screen.queryByRole("table", { name: tableName })).not.toBeInTheDocument();
    expect(screen.queryByText("No pending records found")).not.toBeInTheDocument();

    let finishRequest: () => void = () => {};
    vi.mocked(api.get).mockImplementationOnce(() => new Promise((resolve) => {
        finishRequest = () => resolve({ data: { rows: [], total: 0, can_apply: true, counts: tab === "import" ? { ...count, import: 0 } : { ...count, boe: 0, allotment: 0 } } });
    }));
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(within(screen.getByRole("tabpanel")).getByRole("status")).toHaveTextContent("Loading pending records…");
    expect(listings().slice(-1)[0]?.[1]?.params).toEqual({
        view: "workspace", tab, q: "", offset: 0, limit: 25, ...(tab === "import" ? { unified: true, active_only: true } : { state: "pending" }),
    });
    finishRequest();
    const table = await screen.findByRole("table", { name: tableName });
    expect(within(table).getByText("No pending records found")).toBeVisible();
    expect(screen.getByRole("tab", { name: `${label} (0)` })).toBeVisible();
    if (tab === "import") {
        await user.click(screen.getByRole("button", { name: "Filters" }));
        await user.type(screen.getByRole("searchbox", { name: "Exact HSN code" }), "001500");
        await waitFor(() => expect(listings().slice(-1)[0]?.[1]?.params).toMatchObject({ hsn: "001500" }));
    } else {
        expect(screen.queryByRole("button", { name: "Filters" })).not.toBeInTheDocument();
        await user.type(screen.getByRole("searchbox", { name: "Search product names or references" }), "RASIN");
        await waitFor(() => expect(listings().slice(-1)[0]?.[1]?.params).toMatchObject({ q: "RASIN" }));
    }
});

it("reports an already approved retry without claiming link updates", async () => {
    const user = setup();
    const table = await screen.findByRole("table", { name: "Product mappings" });
    vi.mocked(api.post).mockResolvedValueOnce({ data: {
        applied: 0, decisions_changed: 0, unchanged: 2, reapproved_ids: [], conflicts: 0, overridden: 0,
        confirmed_keys: [row.key], counts: { ...count, import: 25 },
    } });
    await user.click(within(within(table).getAllByRole("row")[1]).getByRole("button", { name: "CONFIRM" }));
    expect(await screen.findByText("2 import items were already approved.")).toBeVisible();
    expect(screen.queryByText("Mapping confirmed. 0 import items updated.")).not.toBeInTheDocument();
    expect(listings()).toHaveLength(1);
});

it("keeps the pending row and warns when the backend confirms no updates", async () => {
    const user = setup();
    const table = await screen.findByRole("table", { name: "Product mappings" });
    vi.mocked(api.post).mockResolvedValueOnce({ data: {
        applied: 0, decisions_changed: 0, unchanged: 0, reapproved_ids: [], conflicts: 1, overridden: 0,
        confirmed_keys: [], counts: count,
    } });
    await user.click(within(within(table).getAllByRole("row")[1]).getByRole("button", { name: "CONFIRM" }));
    expect(await screen.findByText("No import item links were updated. Pending conflicts 1 · Overrides 0.")).toBeVisible();
    expect(within(table).getByText(row.description)).toBeVisible();
});
