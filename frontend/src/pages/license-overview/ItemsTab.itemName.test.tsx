import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";

import ItemsTab from "./ItemsTab";
import type { ImportItemNameRow } from "./types";

const h = vi.hoisted(() => ({
    get: vi.fn(),
    post: vi.fn(),
    toastSuccess: vi.fn(),
}));

vi.mock("@/api/axios", () => ({ default: { get: h.get, post: h.post } }));
vi.mock("sonner", () => ({ toast: { success: h.toastSuccess, error: vi.fn() } }));
vi.mock("@/components/item-async-select", () => ({
    ItemNameAsyncSelect: ({ onChange, ariaLabel }: { onChange: (id: number | null, label?: string | null) => void; ariaLabel?: string }) => (
        <div>
            <input aria-label={ariaLabel} />
            <button onClick={() => onChange(9, "Steel")}>pick-steel</button>
            <button onClick={() => onChange(8, "Copper")}>pick-copper</button>
            <button onClick={() => onChange(null, null)}>pick-clear</button>
        </div>
    ),
}));

vi.mock("@/components/DebouncedAsyncSelect", () => ({
    default: ({ onChange, ariaLabel }: { onChange: (v: number[]) => void; ariaLabel?: string }) => (
        <div>
            <input aria-label={ariaLabel} />
            <button onClick={() => onChange([9])}>pick-steel</button>
            <button onClick={() => onChange([8])}>pick-copper</button>
            <button onClick={() => onChange([])}>pick-clear</button>
            <button onClick={() => onChange([9, 8])}>pick-both</button>
        </div>
    ),
}));

const overviewRow = (id: number, description: string) => ({
    id, description, hs_code: "7208", unit: "KG",
    total_qty: 10, total_cif: 100, debited_qty: 0, debited_cif: 0, allotted_qty: 0, allotted_cif: 0,
    balance_qty: 10, balance_cif: 100,
});

const nameRow = (id: number, over: Partial<ImportItemNameRow>): ImportItemNameRow => ({
    import_item_id: id, serial_number: id, description: `Desc ${id}`, hs_code: "7208", unit: "KG", sion: [],
    items: [], status: "NOT_MAPPED", source: null, note: "", overridden: false, override: null, description_mapping: null,
    ...over,
});

let namesPayload: { can_edit: boolean; rows: ImportItemNameRow[] };
let namesFails = false;

function setup() {
    h.get.mockImplementation(async (url: string) => {
        if (url.endsWith("/overview-items/")) {
            return { data: { rows: [overviewRow(1, "Desc 1"), overviewRow(2, "Desc 2"), overviewRow(3, "Desc 3")], footer_totals: { total_cif: 300 } } };
        }
        if (url.endsWith("/import-item-names/")) {
            if (namesFails) throw new Error("boom");
            return { data: namesPayload };
        }
        if (url.endsWith("/history/")) {
            return { data: { events: [{ time: "2026-01-02T10:00:00+00:00", user: "ann", action: "OVERRIDE", previous_items: [], new_items: [{ id: 9, name: "Steel" }], note: "fix" }] } };
        }
        throw new Error(`unexpected GET ${url}`);
    });
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(
        <QueryClientProvider client={qc}>
            <ItemsTab licenseId={5} isActive />
        </QueryClientProvider>,
    );
}

beforeEach(() => {
    saveResponse = { data: { saved: 1, unchanged: 0, mapping_change: null, rows: [] } };
    h.get.mockReset();
    h.post.mockReset();
    h.toastSuccess.mockReset();
    namesFails = false;
    namesPayload = {
        can_edit: true,
        rows: [
            nameRow(1, { items: [{ id: 1, name: "Zinc" }], status: "MAPPED", source: "DESCRIPTION_MAPPING" }),
            nameRow(2, {}),
            nameRow(3, { items: [{ id: 4, name: "A" }, { id: 5, name: "B" }], status: "MULTIPLE", source: "AUTO" }),
        ],
    };
});

let saveResponse: { data: unknown };
const saveCalls = () => h.post.mock.calls.filter((c) => String(c[0]).endsWith("/save/"));

const editBtn = (n: number) => screen.getByRole("button", { name: `Edit Item Name for Desc ${n}` });

describe("ItemsTab Item Name column", () => {
    it("shows mapped, Not Mapped and Multiple, and keeps footer colSpan aligned", async () => {
        const { container } = setup();
        expect(await screen.findByText("Zinc")).toBeInTheDocument();
        expect(screen.getByText("Description mapping")).toBeInTheDocument();
        expect(screen.getByText("Not Mapped")).toBeInTheDocument();
        expect(screen.queryByText("Multiple (ambiguous)")).not.toBeInTheDocument();
        expect(screen.getByText("A")).toBeInTheDocument();  // every linked Item Name is listed
        expect(screen.getByText("B")).toBeInTheDocument();
        const headers = container.querySelectorAll("thead th");
        expect(headers[1]).toHaveTextContent("Item Name");
        const footerCell = container.querySelector("tfoot td") as HTMLElement;
        expect(footerCell.getAttribute("colspan")).toBe(String(5));
        expect(headers.length).toBe(12);
        expect(container.querySelector("tfoot td[data-column-id='total-cif']")).toBeInTheDocument();
    });

    it("shows a Conflict with its note", async () => {
        namesPayload.rows[1] = nameRow(2, { status: "CONFLICT", note: "HSN clash" });
        setup();
        const badge = await screen.findByText(/Conflict: HSN clash/);
        expect(badge).toHaveAttribute("title", "HSN clash");
    });

    it("is read-only when can_edit is false", async () => {
        namesPayload.can_edit = false;
        setup();
        await screen.findByText("Zinc");
        expect(screen.queryByRole("button", { name: /Edit Item Name/ })).toBeNull();
    });

    it("shows a dash with retry when the names query fails and keeps numeric table", async () => {
        namesFails = true;
        setup();
        const retry = await screen.findAllByRole("button", { name: "Retry loading item names" });
        expect(retry.length).toBe(3);
        expect(screen.getByText("Desc 1")).toBeInTheDocument();
    });

    it("saves on select: applies to all matching records in one request, no dialog and no Save all", async () => {
        const user = userEvent.setup();
        setup();
        await screen.findByText("Zinc");
        h.post.mockResolvedValue({ data: { saved: 1, unchanged: 0, mapping_change: null, rows: [] } });
        await user.click(editBtn(1));
        await user.click(screen.getByText("pick-steel"));
        await user.click(screen.getByRole("button", { name: "Save to all matching" }));
        await waitFor(() => expect(saveCalls()).toHaveLength(1));
        expect(saveCalls()[0][0]).toBe("licenses/5/import-item-names/save/");
        expect(saveCalls()[0][1]).toEqual({ changes: [{ import_item_id: 1, item_id: 9, expected_item_ids: [1], scope: "global" }] });
        expect(screen.queryByRole("dialog")).toBeNull();
        expect(screen.queryByRole("button", { name: "Save all" })).toBeNull();
        await waitFor(() => expect(h.toastSuccess).toHaveBeenCalled());
        h.post.mockClear();
        await user.click(editBtn(3));
        await user.click(screen.getByText("pick-clear"));
        await user.click(screen.getByRole("button", { name: "Save to all matching" }));
        await waitFor(() => expect(saveCalls()).toHaveLength(1));
        expect(saveCalls()[0][1]).toEqual({ changes: [{ import_item_id: 3, item_id: null, expected_item_ids: [4, 5], scope: "global" }] });
    });

    it("saves several Item Names at once as one global change (item_ids + allow_multiple)", async () => {
        const user = userEvent.setup();
        setup();
        await screen.findByText("Zinc");
        h.post.mockResolvedValue({ data: { saved: 1, unchanged: 0, mapping_change: null, rows: [] } });
        await user.click(editBtn(1));
        await user.click(screen.getByText("pick-both"));
        await user.click(screen.getByRole("button", { name: "Save to all matching" }));
        await waitFor(() => expect(saveCalls()).toHaveLength(1));
        expect(saveCalls()[0][1]).toEqual({ changes: [{ import_item_id: 1, item_ids: [8, 9], expected_item_ids: [1], scope: "global" }], allow_multiple: true });
    });

    it("cancels an edit with Escape and returns focus to the cell", async () => {
        const user = userEvent.setup();
        setup();
        await screen.findByText("Zinc");
        await user.click(editBtn(1));
        const input = screen.getByLabelText("Item Names for Desc 1");
        input.focus();
        await user.keyboard("{Escape}");
        await waitFor(() => expect(editBtn(1)).toHaveFocus());
        expect(screen.queryByText(/unsaved/i)).toBeNull();
    });

    it("on 409 highlights the changed row and shows the message", async () => {
        const user = userEvent.setup();
        setup();
        await screen.findByText("Zinc");
        h.post.mockRejectedValue({ response: { status: 409, data: { detail: "Rows changed", import_item_ids: [1] } } });
        await user.click(editBtn(1));
        await user.click(screen.getByText("pick-steel"));
        await user.click(screen.getByRole("button", { name: "Save to all matching" }));
        expect(await screen.findByText("Rows changed")).toBeInTheDocument();
        expect(screen.getByText("Changed by someone else")).toBeInTheDocument();
    });

    it("shows the detail on a 400", async () => {
        const user = userEvent.setup();
        setup();
        await screen.findByText("Zinc");
        h.post.mockRejectedValue({ response: { status: 400, data: { detail: "Item is inactive" } } });
        await user.click(editBtn(2));
        await user.click(screen.getByText("pick-steel"));
        await user.click(screen.getByRole("button", { name: "Save to all matching" }));
        expect(await screen.findByText("Item is inactive")).toBeInTheDocument();
    });

    it("reverts an override after confirmation", async () => {
        const user = userEvent.setup();
        namesPayload.rows[0] = nameRow(1, {
            items: [{ id: 9, name: "Steel" }], status: "MAPPED", source: "OVERRIDE", overridden: true,
            description_mapping: { id: 3, version: 1, status: "ACTIVE", items: [{ id: 1, name: "Zinc" }] },
        });
        setup();
        await screen.findByText("Steel");
        expect(screen.getAllByRole("button", { name: /Revert to description mapping/ }).length).toBe(1);
        await user.click(screen.getByRole("button", { name: "Revert to description mapping for Desc 1" }));
        h.post.mockResolvedValue({ data: { reverted: 1, rows: [] } });
        const dialog = await screen.findByRole("dialog");
        expect(h.post).not.toHaveBeenCalled();
        await user.click(within(dialog).getByRole("button", { name: "Revert" }));
        await waitFor(() => expect(h.post).toHaveBeenCalledWith("licenses/5/import-item-names/revert/", { import_item_ids: [1] }));
    });

    it("opens row history", async () => {
        const user = userEvent.setup();
        setup();
        await screen.findByText("Zinc");
        await user.click(screen.getByRole("button", { name: "Item Name history for Desc 1" }));
        const dialog = await screen.findByRole("dialog");
        expect(await within(dialog).findByText("OVERRIDE")).toBeInTheDocument();
        expect(within(dialog).getByText(/Not Mapped → Steel/)).toBeInTheDocument();
    });

    it("a row without a usable Description + HSN saves as scope=record", async () => {
        const user = userEvent.setup();
        namesPayload.rows[0] = nameRow(1, { description: null, items: [{ id: 1, name: "Zinc" }], status: "MAPPED", source: "DESCRIPTION_MAPPING" });
        setup();
        await screen.findByText("Zinc");
        h.post.mockResolvedValue(saveResponse);
        await user.click(screen.getByRole("button", { name: "Edit Item Name for import item 1" }));
        await user.click(screen.getByText("pick-steel"));
        await waitFor(() => expect(saveCalls()).toHaveLength(1));
        expect(saveCalls()[0][1]).toEqual({ changes: [{ import_item_id: 1, item_id: 9, expected_item_ids: [1], scope: "record" }] });
    });

    it("shows every approved Item Name when a licence source has several approved names", async () => {
        namesPayload.rows[0] = nameRow(1, {
            items: [{ id: 1, name: "Zinc" }, { id: 2, name: "Tin" }], status: "MULTIPLE", source: "APPROVAL",
            approval: { id: 7, status: "USER_APPROVED", version: 3, item: { id: 1, name: "Zinc" }, records: 5, licences: 2,
                updated_by: "ann", updated_on: "2026-01-01" },
        });
        setup();
        expect(await screen.findByText("Zinc")).toBeVisible();
        expect(screen.getByText("Tin")).toBeVisible();
    });

    it("sends expected_approval_version for an approved row", async () => {
        const user = userEvent.setup();
        namesPayload.rows[0] = nameRow(1, {
            items: [{ id: 1, name: "Zinc" }], status: "MAPPED", source: "APPROVAL",
            approval: { id: 7, status: "USER_APPROVED", version: 3, item: { id: 1, name: "Zinc" }, records: 5, licences: 2, updated_by: "ann", updated_on: "2026-01-01" },
        });
        setup();
        await screen.findByText("Zinc");
        h.post.mockResolvedValue(saveResponse);
        await user.click(editBtn(1));
        await user.click(screen.getByText("pick-steel"));
        await user.click(screen.getByRole("button", { name: "Save to all matching" }));
        await waitFor(() => expect(saveCalls()).toHaveLength(1));
        expect(saveCalls()[0][1]).toEqual({ changes: [{ import_item_id: 1, item_id: 9, expected_item_ids: [1], scope: "global", expected_approval_version: 3 }] });
    });

    it("summarises propagation in a toast and lists conflict licences", async () => {
        const user = userEvent.setup();
        setup();
        await screen.findByText("Zinc");
        saveResponse = { data: { saved: 1, unchanged: 0, mapping_change: null, rows: [], propagation: [{
            import_item_id: 1, combination: { description: "Desc 1", hsn_code: "7208" }, records: 40, licences: 12, applied: 37, unchanged: 0, overridden: 2, conflicts: 1,
            conflict_licences: [{ id: 3, license_number: "0310000099" }] }] } };
        h.post.mockResolvedValue(saveResponse);
        await user.click(editBtn(1));
        await user.click(screen.getByText("pick-steel"));
        await user.click(screen.getByRole("button", { name: "Save to all matching" }));
        await waitFor(() => expect(h.toastSuccess).toHaveBeenCalledWith("Applied to 37 records on 12 licences; 2 overridden; 1 conflict"));
        const alert = await screen.findByRole("status", { name: "Item Name conflicts" });
        expect(within(alert).getByText(/0310000099/)).toBeInTheDocument();
    });

    it("shows Cleared distinct from Not Mapped, and the cleared approval chip", async () => {
        namesPayload.rows[1] = nameRow(2, {
            status: "CLEARED", source: "APPROVAL",
            approval: { id: 8, status: "USER_APPROVED_CLEAR", version: 1, item: null, records: 3, licences: 1, updated_by: null, updated_on: null },
        });
        setup();
        await screen.findByText("Zinc");
        expect(screen.getByText("Cleared")).toBeInTheDocument();
        expect(screen.queryByText("Not Mapped")).toBeNull();
    });
});
