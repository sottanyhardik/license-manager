import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { expect, it, vi } from "vitest";
import { bulkUpsertItemPlans, previewItemPlanPrices } from "../../api/licenseApi";
import PlanningEditor from "./PlanningEditor";

vi.mock("../../api/licenseApi", () => ({
    fetchLicense: vi.fn().mockResolvedValue({
        balance_cif: "400",
        get_balance_cif: "400",
        plan_utilization: [{
            group_id: 10,
            member_ids: [10],
            serials: [1],
            description: "Edible oils",
            item_names: [{ id: 5, name: "Edible oils" }],
            available_quantity: "100",
            total_quantity: "100",
            configured_item_groups: [{
                import_item_id: 10,
                serial_number: 1,
                parent_item_name_id: 5,
                parent_item_name: "Edible oils",
                norm_parent_id: 15,
                norm_code: "E126",
                entitlement_quantity: "100",
                entitlement_cif: "400",
                children: [
                    { id: 6, name: "Olive oil", child_membership_id: 16 },
                    { id: 7, name: "Palm kernel oil", child_membership_id: 17 },
                ],
            }],
        }],
    }),
    fetchItemPlans: vi.fn().mockResolvedValue([{
        id: 20,
        import_item: 10,
        item_name: 6,
        planning_item_name: "Olive oil",
        planned_quantity: "30",
        unit_price: "2",
        planned_cif_fc: "60",
        note: "Existing split",
    }]),
    bulkUpsertItemPlans: vi.fn().mockResolvedValue({}),
    previewItemPlanPrices: vi.fn().mockResolvedValue({ lines: [], remaining_cif: "0" }),
    deleteItemPlan: vi.fn(),
}));

vi.mock("../../api/planningRuleApi", () => ({ autoPlanLicense: vi.fn(), planLicense: vi.fn() }));

it("opens each configured child once and keeps the existing quantity and import source", async () => {
    render(
        <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
            <PlanningEditor licenseId={1} licenseNumber="GROUP-1" canWrite />
        </QueryClientProvider>,
    );

    const edit = await screen.findByRole("button", { name: "Edit planning for Edible oils" });
    fireEvent.click(edit);

    expect(screen.getByText("Palm kernel oil")).toBeInTheDocument();
    expect(screen.getByText("Unallocated Qty")).toBeInTheDocument();
    expect(screen.getByText("Edible oils · S.No 1 · E126")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add Split" })).not.toBeInTheDocument();
    let [savedQty, newQty] = screen.getAllByRole("spinbutton", { name: "Planned quantity" });
    expect(savedQty).toHaveValue(30);
    expect(newQty).toHaveValue(null);

    fireEvent.change(newQty, { target: { value: "15" } });
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    fireEvent.click(screen.getByRole("button", { name: "Edit planning for Edible oils" }));

    [savedQty, newQty] = screen.getAllByRole("spinbutton", { name: "Planned quantity" });
    expect(savedQty).toHaveValue(30);
    expect(newQty).toHaveValue(null);
    fireEvent.change(newQty, { target: { value: "20" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Changes" }));

    await waitFor(() => expect(bulkUpsertItemPlans).toHaveBeenCalledWith(1, [
        expect.objectContaining({ import_item: 10, item_name: 7, child_membership_id: 17, planned_quantity: 20 }),
    ], 10));
});

it("shows the server's reduced price while submitting the original requested price", async () => {
    vi.mocked(previewItemPlanPrices).mockResolvedValueOnce({
        lines: [{ request_index: 0, unit_price: "4.50", planned_cif_fc: "90.00", planned_quantity: "20" }],
        remaining_cif: "0.00",
    });
    render(
        <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
            <PlanningEditor licenseId={1} licenseNumber="GROUP-1" canWrite />
        </QueryClientProvider>,
    );
    fireEvent.click(await screen.findByRole("button", { name: "Edit planning for Edible oils" }));
    const requested = screen.getAllByRole("spinbutton", { name: "Unit price" })[1];
    fireEvent.change(screen.getAllByRole("spinbutton", { name: "Planned quantity" })[1], { target: { value: "20" } });
    fireEvent.change(requested, { target: { value: "5.00" } });
    expect(await screen.findByText("Effective Unit Price $4.50")).toBeInTheDocument();
    expect(screen.getByText("Adjusted to available CIF")).toBeInTheDocument();
    expect(requested).toHaveValue(5);
    fireEvent.click(screen.getByRole("button", { name: "Save Changes" }));
    await waitFor(() => expect(bulkUpsertItemPlans).toHaveBeenLastCalledWith(1, [
        expect.objectContaining({ requested_unit_price: "5.00", planned_quantity: 20 }),
    ], 10));
});
