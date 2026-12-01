import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import ItemNameNormMemberships from "./ItemNameNormMemberships";

const { get, remove } = vi.hoisted(() => ({ get: vi.fn(), remove: vi.fn() }));
vi.mock("../../api/axios", () => ({ default: { get, delete: remove } }));
vi.mock("@/components/HybridSelect", () => ({ default: () => null }));

it("requires review of the exact child membership before retiring eligible usage", async () => {
    const user = userEvent.setup();
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    let retired = false;
    get.mockImplementation(async (url: string) => {
        if (url.includes("retirement-preview")) {
            return { data: {
                independent_mappings: 1,
                ambiguous_planning_rows: 0,
                open_planning_rows: 1,
                posted_boe_references: 2,
                posted_allotment_references: 1,
                can_map_to_parent: false,
                can_unmap: true,
                preview_token: "reviewed-scope",
            } };
        }
        if (url.includes("item-name-child-memberships")) {
            return { data: { results: [{ id: 9, product_name: "PP", is_active: !retired }], next: null } };
        }
        return { data: { results: [{ id: 3, norm_code: "E1", is_active: true }], next: null } };
    });
    remove.mockImplementation(async () => { retired = true; });

    render(
        <QueryClientProvider client={queryClient}>
            <ItemNameNormMemberships itemId={4} canWrite />
        </QueryClientProvider>,
    );

    await user.click(await screen.findByRole("button", { name: "Review retirement" }));
    const confirm = await screen.findByRole("button", { name: "Confirm retirement" });
    expect(confirm).toBeDisabled();
    expect(screen.getByRole("radio", { name: "Map verified usage to parent" })).toBeDisabled();
    expect(screen.getByText(/Posted BOEs 2/)).toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: "Unmap eligible usage" }));
    await user.click(confirm);

    await waitFor(() => expect(remove).toHaveBeenCalledWith("masters/item-name-child-memberships/9/", {
        data: { choice: "unmap", preview_token: "reviewed-scope" },
    }));
    expect(await screen.findByText("PP (retired)")).toBeInTheDocument();
});
