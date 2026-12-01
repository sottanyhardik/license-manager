import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, expect, it, vi } from "vitest";
import api from "@/api/axios";
import CentralProductMappingWorkspace from "./CentralProductMappingWorkspace";

vi.mock("@/api/axios", () => ({ default: { get: vi.fn(), post: vi.fn() } }));

const item = { id: 20, name: "SUGAR" };
const target = { id: 1, document_id: 2, import_item_id: 40, source_revision: 1, number: "BOE-2",
    approval_id: 5, approval_version: 2, description: "Original raw sugar", licence_number: "0005",
    hsn: "17019990", items: [item], qty: "25.000", cif_fc: "50.00", status: "PENDING" };

beforeEach(() => {
    vi.mocked(api.get).mockReset();
    vi.mocked(api.post).mockReset();
});

function setup(reapproval = false) {
    const counts = { import: 1, boe: 1, allotment: 1 };
    const source = { key: "raw-sugar", source_id: 40, source_revision: 1, description: target.description, hsn: target.hsn,
        version: 2, items: [item], reapproval, related: [], sions: ["E126"], licences: ["0005"], occurrences: 1 };
    vi.mocked(api.get).mockImplementation(async (path, config) => {
        if (path.startsWith("masters/")) return { data: { results: [item] } };
        const tab = config?.params?.tab as keyof typeof counts;
        return { data: { can_apply: true, counts: { ...counts }, total: counts[tab],
            rows: counts[tab] ? [tab === "import" ? source : { ...target, number: tab === "boe" ? "BOE-2" : "AL-2" }] : [] } };
    });
    vi.mocked(api.post).mockImplementation(async (path, body: { kind?: "boe" | "allotment" }) => {
        if (path.endsWith("/confirm-product/") && body.kind) {
            counts[body.kind] = 0;
            return { data: { row: { ...target, number: body.kind === "boe" ? "BOE-2" : "AL-2", status: "CONFIRMED" }, counts: { ...counts } } };
        }
        counts.import = 0;
        return { data: { applied: 1, conflicts: 0, overridden: 0, confirmed_keys: [source.key], counts: { ...counts } } };
    });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><MemoryRouter><CentralProductMappingWorkspace /></MemoryRouter></QueryClientProvider>);
    return userEvent.setup();
}

it("shows three pending queues and independently confirms BOE and allotment against the same approval", async () => {
    const user = setup();
    await screen.findByRole("tab", { name: "Licence Import Item (1)" });
    expect(screen.getAllByRole("tab").map((tab) => tab.textContent)).toEqual(["Licence Import Item (1)", "BOE (1)", "Allotment (1)"]);
    for (const [kind, label] of [["boe", "BOE"], ["allotment", "Allotment"]] as const) {
        await user.click(screen.getByRole("tab", { name: `${label} (1)` }));
        const table = await screen.findByRole("table", { name: `${label} product identification` });
        expect(within(table).getByText(target.description)).toBeVisible();
        expect(within(table).getByText(item.name)).toBeVisible();
        await user.click(within(table).getByRole("button", { name: "CONFIRM" }));
        expect(await screen.findByRole("tab", { name: `${label} (0)` })).toBeVisible();
        expect(api.post).toHaveBeenLastCalledWith(expect.stringContaining("/confirm-product/"), {
            kind, row_id: 1, document_id: 2, import_item_id: 40, source_revision: 1, approval_id: 5, approval_version: 2,
        });
    }
    expect(screen.getByRole("tab", { name: "Licence Import Item (1)" })).toBeVisible();
});

it("requires a fresh selection after a source change and keeps the table mounted after confirmation", async () => {
    const user = setup(true);
    const table = await screen.findByRole("table", { name: "Product mappings" });
    expect(within(table).getByText("Source changed · reapproval required")).toBeVisible();
    const confirm = within(table).getByRole("button", { name: "CONFIRM" });
    expect(confirm).toBeDisabled();
    await user.type(within(table).getByRole("combobox"), "sugar");
    await user.click(await screen.findByRole("option", { name: item.name }));
    expect(api.post).not.toHaveBeenCalled();
    await user.click(confirm);
    expect(await screen.findByRole("tab", { name: "Licence Import Item (0)" })).toBeVisible();
    expect(screen.getByRole("table", { name: "Product mappings" })).toBe(table);
    expect(api.post).toHaveBeenCalledWith(expect.stringContaining("/approvals/save/"), {
        workspace: true, source_id: 40, source_revision: 1, description: target.description,
        hsn_code: target.hsn, item_ids: [20], expected_version: 2,
    });
});
