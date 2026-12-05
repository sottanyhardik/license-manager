import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import { act } from "react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthContext } from "../../context/AuthContext";

const { getSpy, postSpy, deleteSpy, toastSuccess } = vi.hoisted(() => ({
    getSpy: vi.fn(),
    postSpy: vi.fn(),
    deleteSpy: vi.fn(),
    toastSuccess: vi.fn(),
}));
vi.mock("../../api/axios", () => ({ default: { get: getSpy, post: postSpy, patch: vi.fn(), put: vi.fn(), delete: deleteSpy } }));
vi.mock("@/api/axios", () => ({ default: { get: getSpy, post: postSpy, patch: vi.fn(), put: vi.fn(), delete: deleteSpy } }));
vi.mock("../../api", () => ({ boeApi: {}, masterApi: {}, licenseApi: {}, allotmentApi: {} }));
vi.mock("sonner", () => ({ toast: { success: toastSuccess, error: vi.fn(), warning: vi.fn(), info: vi.fn() } }));
vi.mock("react-toastify", () => ({ toast: { success: toastSuccess, error: vi.fn(), warning: vi.fn(), info: vi.fn() } }));
vi.mock("./MasterForm", () => ({ default: () => <form aria-label="Edit item" /> }));

import MasterList from "./MasterList";

const META = {
    list_display: ["name"], form_fields: ["name"], search_fields: ["name"], filter_fields: [], filter_config: {},
    ordering_fields: [], nested_field_defs: [], nested_list_display: {}, field_meta: {}, default_filters: {},
    inline_editable: [], current_page: 1, total_pages: 1, page_size: 25, has_next: false, has_previous: false,
    count: 2, bulk_actions: [],
};
const SOURCE = { id: 11, name: "Old Item", parent: null, is_active: true };
const TARGET = { id: 22, name: "Canonical Item", parent: null, is_active: true };
const authValue = {
    user: { id: 1, username: "manager", is_superuser: true, roles: [] }, loading: false,
    hasRole: () => true, hasAnyRole: () => true, isSuperAdmin: () => true, canManageUsers: () => true,
};

function renderList(path = "/masters/item-names") {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(
        <QueryClientProvider client={client}>
            <AuthContext.Provider value={authValue as never}>
                <MemoryRouter initialEntries={[path]}>
                    <Routes><Route path="/masters/:entity/:id?" element={<MasterList />} /></Routes>
                </MemoryRouter>
            </AuthContext.Provider>
        </QueryClientProvider>,
    );
}

describe("Item Name merge delete workflow", () => {
    beforeEach(() => {
        getSpy.mockReset();
        postSpy.mockReset();
        deleteSpy.mockReset();
        toastSuccess.mockReset();
        getSpy.mockImplementation((url: string, cfg?: { params?: Record<string, unknown> }) => {
            if (url === "masters/item-names/" && cfg?.params?.page_size === 25) {
                return Promise.resolve({ data: { ...META, results: [SOURCE, TARGET] } });
            }
            if (url === "masters/item-names/") {
                return Promise.resolve({ data: { ...META, results: [SOURCE, TARGET] } });
            }
            if (url === "masters/companies/" && cfg?.params?.page_size === 25) {
                return Promise.resolve({ data: { ...META, count: 1, results: [{ id: 33, name: "Acme Exports" }] } });
            }
            if (url === "masters/activity-logs/") return Promise.resolve({ data: [] });
            return Promise.reject({ response: { status: 404 } });
        });
        postSpy.mockResolvedValue({
            data: {
                success: true,
                source: { id: 11, name: "Old Item" },
                target: { id: 22, name: "Canonical Item" },
                summary: { relationships_migrated: 10, relationships_skipped_existing: 2, records_preserved: 12 },
                models: {
                    licence_import_items: { migrated: 1, skipped_existing: 1 },
                    boe_items: { migrated: 2, skipped_existing: 1 },
                    allotment_items: { migrated: 3, skipped_existing: 0 },
                    other_relationships: { migrated: 4, skipped_existing: 0 },
                },
                source_deleted: true,
            },
        });
    });

    it("opens a merge confirmation modal and posts to merge instead of direct delete", async () => {
        const user = userEvent.setup();
        renderList();

        await screen.findByRole("list", { name: "Item Names" });
        await user.click(screen.getByRole("button", { name: "Actions for Old Item" }));
        await user.click(screen.getByRole("menuitem", { name: "Delete" }));

        const dialog = await screen.findByRole("dialog", { name: "Merge & Delete Item Name" });
        expect(dialog).toHaveTextContent("Source Item Name");
        expect(dialog).toHaveTextContent("Old Item");
        expect(dialog).toHaveTextContent("ID 11");
        expect(within(dialog).getByText("Select the Item Name into which you want to merge all records associated with this Item Name.")).toBeInTheDocument();
        await user.selectOptions(within(dialog).getByLabelText("Target Item Name"), "22");
        expect(within(dialog).getByText("Source: Old Item")).toBeInTheDocument();
        expect(within(dialog).getByText("Target: Canonical Item")).toBeInTheDocument();
        await user.click(within(dialog).getByRole("button", { name: "Merge & Delete" }));

        await waitFor(() => expect(postSpy).toHaveBeenCalledWith(
            "masters/item-names/11/merge/",
            { target_item_name_id: 22, confirm: true },
        ));
        expect(deleteSpy).not.toHaveBeenCalledWith("masters/item-names/11/");
        expect(toastSuccess).toHaveBeenCalledWith("Item Name merged and deleted. Migrated 10; skipped 2.");
    });

    it("keeps the merge modal open with structured errors after a failed submit", async () => {
        postSpy.mockRejectedValueOnce({
            response: {
                data: {
                    target_item_name_id: ["Target Item Name is required."],
                    non_field_errors: ["Source and target cannot match."],
                },
            },
        });
        const user = userEvent.setup();
        renderList();

        await screen.findByRole("list", { name: "Item Names" });
        await user.click(screen.getByRole("button", { name: "Actions for Old Item" }));
        await user.click(screen.getByRole("menuitem", { name: "Delete" }));

        const dialog = await screen.findByRole("dialog", { name: "Merge & Delete Item Name" });
        await user.selectOptions(within(dialog).getByLabelText("Target Item Name"), "22");
        await user.click(within(dialog).getByRole("button", { name: "Merge & Delete" }));

        expect(await within(dialog).findByRole("alert")).toHaveTextContent("target_item_name_id: Target Item Name is required.");
        expect(within(dialog).getByRole("alert")).toHaveTextContent("non_field_errors: Source and target cannot match.");
        expect(within(dialog).getByLabelText("Target Item Name")).toHaveValue("22");
        expect(screen.getByRole("dialog", { name: "Merge & Delete Item Name" })).toBeInTheDocument();
    });

    it("does not submit the same merge twice while the first request is pending", async () => {
        let resolveMerge: (value: unknown) => void = () => undefined;
        postSpy.mockReturnValueOnce(new Promise(resolve => {
            resolveMerge = resolve;
        }));
        const user = userEvent.setup();
        renderList();

        await screen.findByRole("list", { name: "Item Names" });
        await user.click(screen.getByRole("button", { name: "Actions for Old Item" }));
        await user.click(screen.getByRole("menuitem", { name: "Delete" }));

        const dialog = await screen.findByRole("dialog", { name: "Merge & Delete Item Name" });
        await user.selectOptions(within(dialog).getByLabelText("Target Item Name"), "22");
        const submit = within(dialog).getByRole("button", { name: "Merge & Delete" });
        await user.dblClick(submit);

        expect(postSpy).toHaveBeenCalledTimes(1);
        expect(within(dialog).getByRole("button", { name: "Merging..." })).toBeDisabled();
        await act(async () => {
            resolveMerge({ data: { summary: { relationships_migrated: 0, relationships_skipped_existing: 0 } } });
        });
    });

    it("leaves non Item Name masters on the existing delete workflow", async () => {
        deleteSpy.mockResolvedValueOnce({ data: {} });
        const user = userEvent.setup();
        renderList("/masters/companies");

        await screen.findByRole("list", { name: "Companies" });
        await user.click(screen.getByRole("button", { name: "Actions for #33" }));
        await user.click(screen.getByRole("menuitem", { name: "Delete" }));
        await user.click(await screen.findByRole("button", { name: "Delete" }));

        await waitFor(() => expect(deleteSpy).toHaveBeenCalledWith("masters/companies/33/"));
        expect(screen.queryByRole("dialog", { name: "Merge & Delete Item Name" })).not.toBeInTheDocument();
    });
});
