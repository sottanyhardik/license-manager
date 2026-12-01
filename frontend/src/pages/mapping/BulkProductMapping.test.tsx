import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, expect, it, vi } from "vitest";
import api from "@/api/axios";
import BulkProductMapping from "./BulkProductMapping";

vi.mock("@/api/axios", () => ({ default: { get: vi.fn(), post: vi.fn() } }));

const item = { id: 7, name: "POLYETHYLENE" };
const first = {
    id: 23, serial_number: 4, licence_number: "00023", description: "HDPE Film Grade",
    hsn: "00390120", sions: ["E126"], items: [], status: "PENDING", duplicate_count: 3,
};
const second = { ...first, id: 51, licence_number: "00051", description: "HDPE Film Grade Granules" };
const searchResult = { snapshot: "snapshot", total: 51, rows: [first], offset: 0, limit: 50, can_apply: true };

function setup() {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={queryClient}>
        <MemoryRouter><BulkProductMapping /></MemoryRouter>
    </QueryClientProvider>);
    return userEvent.setup();
}

async function search(user: ReturnType<typeof userEvent.setup>) {
    await user.type(screen.getByRole("textbox", { name: "Description condition 1" }), "HDPE");
    await user.click(screen.getByRole("button", { name: "Find matching items" }));
    return screen.findByRole("table", { name: "Matching import items" });
}

async function selectItem(user: ReturnType<typeof userEvent.setup>) {
    await user.type(screen.getByRole("combobox", { name: "Item Name" }), "poly");
    await user.click(await screen.findByRole("option", { name: item.name }));
}

beforeEach(() => {
    vi.mocked(api.get).mockReset().mockResolvedValue({ data: { results: [] } });
    vi.mocked(api.post).mockReset();
});

it("builds and sends a combined description and HSN rule, retaining leading zeroes", async () => {
    vi.mocked(api.post).mockResolvedValue({ data: { ...searchResult, total: 0, rows: [] } });
    const user = setup();
    await user.type(screen.getByRole("textbox", { name: "Description condition 1" }), "  HDPE    pellets ");
    await user.click(screen.getByRole("button", { name: "Add description condition" }));
    await user.selectOptions(screen.getByRole("combobox", { name: "Description operator 2" }), "not_contains");
    await user.type(screen.getByRole("textbox", { name: "Description condition 2" }), "regrind");
    await user.selectOptions(screen.getByRole("combobox", { name: "Match description conditions" }), "or");
    await user.type(screen.getByRole("textbox", { name: "HSN codes" }), "00390120, 39011000");
    await user.click(screen.getByRole("button", { name: "Add HSN codes" }));
    await user.click(screen.getByRole("button", { name: "Remove HSN 39011000" }));
    await user.type(screen.getByRole("textbox", { name: "HSN codes" }), "39021000");
    await user.click(screen.getByRole("button", { name: "Find matching items" }));
    expect(await screen.findByText("No import items match this rule.")).toBeVisible();
    expect(api.post).toHaveBeenCalledExactlyOnceWith(expect.stringMatching(/rule-bulk\/search\/$/), {
        logic: "or", conditions: [{ operator: "contains", value: "HDPE pellets" }, { operator: "not_contains", value: "regrind" }],
        hsns: ["00390120", "39021000"],
    });
    expect(vi.mocked(api.get).mock.calls.filter(([path]) => path.endsWith("/search/"))).toHaveLength(0);
});

it("uses server pagination, preserves select-all exceptions and patches rows without a listing refresh", async () => {
    vi.mocked(api.post).mockImplementation(async (path) => path.endsWith("search/")
        ? { data: searchResult }
        : { data: { status: "COMPLETED", request_id: "completed", item, updated_ids: [51], approved_ids: [51],
            unchanged_ids: [], excluded: [{ id: 23, reason: "Deselected exact group" }], failed: [] } });
    vi.mocked(api.get).mockImplementation(async (path) => path.startsWith("masters/")
        ? { data: { results: [item, { id: 8, name: "POLYPROPYLENE" }] } }
        : { data: { ...searchResult, rows: [second], offset: 50 } });
    const user = setup();
    const table = await search(user);
    await user.click(screen.getByRole("checkbox", { name: "Select all records on this page" }));
    expect(screen.getByText("1 selected")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Select all 51 matching records" }));
    await user.click(screen.getByRole("checkbox", { name: "Select import item 23" }));
    expect(screen.getByText("50 selected")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Next page" }));
    expect(await screen.findByRole("checkbox", { name: "Select import item 51" })).toBeChecked();
    expect(api.get).toHaveBeenCalledWith(expect.stringMatching(/rule-bulk\/search\/$/),
        expect.objectContaining({ params: { snapshot: "snapshot", offset: 50 } }));
    await selectItem(user);
    await user.type(screen.getByRole("combobox", { name: "Item Name" }), "poly");
    await user.click(await screen.findByRole("option", { name: "POLYPROPYLENE" }));
    const region = screen.getByRole("region", { name: "Scrollable matching items" });
    region.scrollTop = 87;
    region.scrollLeft = 125;
    await user.click(screen.getByRole("button", { name: "Confirm & apply to selected records" }));
    await waitFor(() => expect(within(table).queryByRole("checkbox", { name: "Select import item 51" })).not.toBeInTheDocument());
    expect(screen.getByText("1 updated · 0 approved with existing links · 1 excluded · 0 failed")).toBeVisible();
    expect(screen.getByRole("button", { name: "Page 2" })).toHaveAttribute("aria-current", "page");
    expect(region.scrollTop).toBe(87);
    expect(region.scrollLeft).toBe(125);
    expect(api.post).toHaveBeenCalledTimes(2);
    expect(api.post).toHaveBeenLastCalledWith(expect.stringMatching(/rule-bulk\/apply\/$/), {
        snapshot: "snapshot", mode: "all", ids: [], excluded_ids: [23], item_ids: [7, 8], request_id: expect.any(String),
    });
    expect(vi.mocked(api.get).mock.calls.filter(([path]) => path.endsWith("/search/"))).toHaveLength(1);
    await user.click(screen.getByRole("button", { name: "Confirm & apply to selected records" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledTimes(3));
    expect(api.post).toHaveBeenLastCalledWith(expect.stringMatching(/rule-bulk\/apply\/$/),
        expect.objectContaining({ excluded_ids: [23] }));
});

it("retries an uncertain confirmation with the same request ID and guards against duplicate clicks", async () => {
    let rejectApply: (reason: Error) => void = () => {};
    vi.mocked(api.post).mockImplementation(async (path) => path.endsWith("search/")
        ? { data: searchResult }
        : new Promise((_, reject) => { rejectApply = reject; }));
    vi.mocked(api.get).mockResolvedValue({ data: { results: [item] } });
    const user = setup();
    await search(user);
    await user.click(screen.getByRole("checkbox", { name: "Select import item 23" }));
    await selectItem(user);
    const confirm = screen.getByRole("button", { name: "Confirm & apply to selected records" });
    fireEvent.click(confirm);
    fireEvent.click(confirm);
    await waitFor(() => expect(api.post).toHaveBeenCalledTimes(2));
    const firstRequest = vi.mocked(api.post).mock.calls[1];
    rejectApply(new Error("connection dropped"));
    expect(await screen.findByRole("alert")).toHaveTextContent("Retry to check the same request");
    await user.click(screen.getByRole("button", { name: "Confirm & apply to selected records" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledTimes(3));
    expect(vi.mocked(api.post).mock.calls[2]).toEqual(firstRequest);
});

it("shows the registered conflicting Item Name when current links are missing", async () => {
    vi.mocked(api.post).mockResolvedValue({ data: { ...searchResult, rows: [{
        ...first, status: "CONFLICT", approved_items: [{ id: 10, name: "POLYPROPYLENE" }],
    }] } });
    vi.mocked(api.get).mockResolvedValue({ data: { results: [item] } });
    const user = setup();
    const table = await search(user);
    expect(await within(table).findByText("Approved mapping · POLYPROPYLENE")).toBeVisible();
    await selectItem(user);
    expect(within(table).getByText("Conflicts with selected Item Name")).toBeVisible();
});

it("loads active SION norms and runs a norm-only rule", async () => {
    vi.mocked(api.get).mockResolvedValue({ data: { results: [{ id: 13, norm_class: "E126" }] } });
    vi.mocked(api.post).mockResolvedValue({ data: searchResult });
    const user = setup();
    await user.click(screen.getByRole("combobox", { name: "SION norms" }));
    await user.click(await screen.findByRole("option", { name: "E126" }));
    await user.click(screen.getByRole("button", { name: "Find matching items" }));
    expect(api.get).toHaveBeenCalledWith(expect.stringMatching(/masters\/sion-classes\/\?is_active=true/));
    expect(api.post).toHaveBeenCalledWith(expect.stringMatching(/rule-bulk\/search\/$/), {
        logic: "and", conditions: [], hsns: [], norms: ["E126"],
    });
});

it("submits HSN prefix exclusions with the negative description operator", async () => {
    vi.mocked(api.post).mockResolvedValue({ data: { ...searchResult, rows: [] } });
    const user = setup();
    await user.selectOptions(screen.getByRole("combobox", { name: "Description operator 1" }), "not_contains");
    await user.type(screen.getByRole("textbox", { name: "Description condition 1" }), "regrind");
    await user.selectOptions(screen.getByRole("combobox", { name: "HSN match" }), "not_starts_with");
    await user.type(screen.getByRole("textbox", { name: "HSN codes" }), "7607, 0390");
    await user.click(screen.getByRole("button", { name: "Find matching items" }));
    expect(api.post).toHaveBeenCalledWith(expect.stringMatching(/rule-bulk\/search\/$/), {
        logic: "and", conditions: [{ operator: "not_contains", value: "regrind" }],
        hsns: ["7607", "0390"], hsn_operator: "not_starts_with",
    });
});
