import { fireEvent, render, screen, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";
import { fetchItemPlans, fetchLicense } from "../../api/licenseApi";
import PlanningEditor from "./PlanningEditor";
import { autoPlanLicense, type AutoPlanResponse } from "../../api/planningRuleApi";

vi.mock("../../api/licenseApi", () => ({
    fetchLicense: vi.fn().mockResolvedValue({
        balance_cif: "2772554.16",
        total_cif: "2772554.16",
        export_license: [{ cif_fc: "2772554.16" }],
        plan_utilization: [{
            group_id: 10,
            description: "Fats and oils",
            serials: [1],
            member_ids: [10],
            item_names: [{ id: 126, name: "PALM KERNEL OIL - E126" }],
            available_quantity: "642277",
            // Quantity remains operationally available; CIF exhaustion alone
            // must still make the planner complete.
            effective_available_quantity: "642277.000",
            license_balance_cif: "499.99",
            effective_license_balance_cif: "0.00",
            total_quantity: "642277",
            balance_cif_fc: "2183743.40",
            has_plan: true,
            original_quantity: "321138",
            used_quantity: "25000",
            remaining_quantity: "296138",
            original_cif_fc: "578048.40",
            used_cif_fc: "50000",
            remaining_cif_fc: "528048.40",
            status: "FEASIBLE",
        }],
    }),
    fetchItemPlans: vi.fn().mockResolvedValue([{
        id: 99,
        import_item: 10,
        item_name: 126,
        planning_item_name: "PALM KERNEL OIL - E126",
        planned_quantity: "321138.000",
        unit_price: "1.80",
        planned_cif_fc: "578048.40",
        boe_used_quantity: "0.000",
        boe_used_cif: "0.00",
        unlinked_allotment_quantity: "0.000",
        unlinked_allotment_cif: "0.00",
        effective_used_quantity: "0.000",
        effective_used_cif: "0.00",
        reconciled_planned_quantity: "321138.000",
        reconciled_planned_cif: "578048.40",
        remaining_quantity: "321138.000",
        remaining_cif: "578048.40",
        excess_quantity: "0.000",
        excess_cif: "0.00",
        reconciliation_status: "NOT_USED",
        split_percentage: "40.00",
        percentage_utilization: {
            target_quantity: "256911.188", target_cif: "462440.14",
            utilized_quantity: "0.000", utilized_cif: "0.00",
            remaining_quantity: "256911.188", remaining_cif: "462440.14",
            over_utilized: false, issue: null,
        },
        percentage_theoretical_quantity: "256911.188",
        percentage_theoretical_cif: "462440.14",
        remaining_entitlement_qty: "256911.188",
        effective_planned_cif: "462440.14",
        effective_unit_price: "1.80",
    }, {
        id: 100,
        import_item: 10,
        item_name: 127,
        planning_item_name: "OLIVE OIL - E126",
        planned_quantity: "321139.000",
        unit_price: "5.00",
        planned_cif_fc: "1605695.00",
        boe_used_quantity: "51286.840",
        boe_used_cif: "284982.98",
        unlinked_allotment_quantity: "26711.000",
        unlinked_allotment_cif: "130033.87",
        effective_used_quantity: "77997.840",
        effective_used_cif: "415016.85",
        reconciled_planned_quantity: "321139.000",
        reconciled_planned_cif: "1605695.00",
        remaining_quantity: "243141.160",
        remaining_cif: "1190678.15",
        excess_quantity: "0.000",
        excess_cif: "0.00",
        reconciliation_status: "PARTIALLY_UTILIZED",
        split_percentage: "60.00",
        percentage_utilization: {
            target_quantity: "425810.130", target_cif: "2341955.72",
            utilized_quantity: "74107.620", utilized_cif: "407591.91",
            remaining_quantity: "351702.510", remaining_cif: "1934363.81",
            over_utilized: false, issue: null,
        },
        percentage_theoretical_quantity: "385366.782",
        percentage_theoretical_cif: "1610678.05",
        remaining_entitlement_qty: "307368.942",
        effective_planned_cif: "1284678.47",
        effective_unit_price: "4.179597527",
    }]),
    bulkUpsertItemPlans: vi.fn(),
    previewItemPlanPrices: vi.fn().mockResolvedValue({ lines: [], remaining_cif: "0" }),
    deleteItemPlan: vi.fn(),
}));

vi.mock("../../api/planningRuleApi", () => ({
    autoPlanLicense: vi.fn(),
    planLicense: vi.fn(),
}));

const renderEditor = (ui: React.ReactElement) =>
    render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>{ui}</QueryClientProvider>);

describe("PlanningEditor reconciliation", () => {
    it("takes group totals from the backend, not from summing child rows", async () => {
        const base = await vi.mocked(fetchLicense)(1) as Record<string, unknown>;
        const group = (base.plan_utilization as Record<string, unknown>[])[0];
        // Children above still have remaining quantity; the backend group aggregate says fully used.
        vi.mocked(fetchLicense).mockResolvedValueOnce({
            ...base,
            plan_utilization: [{ ...group, effective_license_balance_cif: "100000.00", effective_available_quantity: "1000.000", reconciled_totals: {
                original_quantity: "642277.000", original_cif_fc: "2183743.40", used_quantity: "642277.000",
                used_cif_fc: "2183743.40", remaining_quantity: "0.000", remaining_cif_fc: "0.00", manual_required: false,
            } }],
        } as never);
        renderEditor(<PlanningEditor licenseId={1} licenseNumber="BACKEND-TOTALS" canWrite />);
        expect(await screen.findByText("Planned")).toBeInTheDocument();
        expect(screen.queryByText("Partially Planned")).not.toBeInTheDocument();
    });

    it("shows unresolved BOE totals, the reason, and a link to the record", async () => {
        vi.mocked(fetchItemPlans).mockResolvedValueOnce([{
            id: 123, import_item: 10, item_name: 153, planning_item_name: "Olive diagnostic",
            planned_quantity: "100", unit_price: "4.50", split_percentage: "50",
            percentage_utilization: {
                target_quantity: "100", target_cif: "450", utilized_quantity: null,
                utilized_cif: null, remaining_quantity: null, remaining_cif: null,
                over_utilized: null, issue: "BOE_ATTRIBUTION_REQUIRED",
                boe_diagnostics: {
                    count: 1, quantity: "10", cif: "50",
                    records: [{ row_id: 899, boe_id: 87, boe_number: "DIAG-BOE", reason: "UNMAPPED_AMBIGUOUS" }],
                },
            },
        }]);
        renderEditor(<PlanningEditor licenseId={1} licenseNumber="LEVEL2" canWrite />);
        expect(await screen.findByText("BOE attribution required")).toBeInTheDocument();
        expect(screen.getByText(/1 unresolved BOE debit row/)).toHaveTextContent("$50.00");
        fireEvent.click(screen.getByText(/1 unresolved BOE debit row/));
        expect(screen.getByText(/BOE DIAG-BOE/)).toHaveTextContent("No confirmed target among possible matches");
        expect(screen.getByRole("link", { name: "Review BOE" })).toHaveAttribute("href", "/bill-of-entries/87");
        expect(screen.getAllByText("Attribution required")).toHaveLength(4);
        const cellLink = screen.getAllByRole("link", { name: "Attribution required" })[0];
        expect(cellLink).toHaveAttribute("href", expect.stringMatching(/^#boe-unresolved-/));
        fireEvent.click(cellLink);
        expect(document.getElementById(cellLink.getAttribute("href")!.slice(1))).toHaveAttribute("open");
    });

    it("shows only approved percentage-split business fields", async () => {
        renderEditor(<PlanningEditor licenseId={1} licenseNumber="LEVEL2" canWrite />);

        expect(await screen.findByText("PALM KERNEL OIL - E126")).toBeInTheDocument();
        expect(screen.getByText("OLIVE OIL - E126")).toBeInTheDocument();
        expect(screen.getAllByText("Percentage Target Qty")).toHaveLength(2);
        expect(screen.getAllByText("Percentage Target CIF")).toHaveLength(2);
        expect(screen.getAllByText("Utilized Qty")).toHaveLength(2);
        expect(screen.getAllByText("Utilized CIF")).toHaveLength(2);
        expect(screen.queryByText("Unlinked Allotment Qty")).not.toBeInTheDocument();
        expect(screen.getAllByText("Remaining Qty")).toHaveLength(2);
        expect(screen.getAllByText("Unit Price")).toHaveLength(3); // plus table header
        expect(screen.getAllByText("Remaining CIF")).toHaveLength(2);
        expect(screen.getByText("425,810.130")).toBeInTheDocument();
        expect(screen.getByText("$2,341,955.72")).toBeInTheDocument();
        expect(screen.getByText("351,702.510")).toBeInTheDocument();
        expect(screen.getByText("$1,934,363.81")).toBeInTheDocument();
        expect(screen.getByText("74,107.620")).toBeInTheDocument();
        expect(screen.getByText("$407,591.91")).toBeInTheDocument();
        for (const hidden of [
            "Candidate Planned CIF", "CIF Cap Adjustment", "Effective Planned CIF",
            "Unfilled Target Qty", "Unfilled Target CIF", "Excess Qty", "Excess CIF",
        ]) expect(screen.queryByText(hidden)).not.toBeInTheDocument();

        const parentRow = screen.getByText("Fats and oils").closest("tr");
        expect(parentRow).not.toBeNull();
        const parent = within(parentRow!);
        // The parent reconciliation shows total eligible, live available and
        // effective available quantity.  With no quantity cap all three are
        // intentionally equal; asserting all three prevents a duplicate or a
        // missing live-balance field from being hidden by the coincidence.
        expect(parent.getAllByText("642,277.000")).toHaveLength(3);
        expect(parent.getByText("$1,747,118.61")).toBeInTheDocument();
        expect(parent.getByText("77,997.840")).toBeInTheDocument();
        expect(parent.queryByText("Over Planned")).not.toBeInTheDocument();
        expect(parent.getByText("Planned")).toBeInTheDocument();

    });

    it("refreshes and highlights signed balances after underlying values change", async () => {
        renderEditor(<PlanningEditor licenseId={1} licenseNumber="LEVEL2" canWrite />);
        expect(await screen.findByText("351,702.510")).toBeInTheDocument();
        const rows = await fetchItemPlans<Record<string, unknown>[]>(1);
        vi.mocked(fetchItemPlans).mockResolvedValueOnce([
            rows[0],
            {
                ...rows[1],
                percentage_utilization: {
                    target_quantity: "425810.130", target_cif: "2341955.72",
                    utilized_quantity: "425811.130", utilized_cif: "2341957.72",
                    remaining_quantity: "-1.000", remaining_cif: "-2.00",
                    over_utilized: true, issue: null,
                },
            },
        ]);
        vi.mocked(autoPlanLicense).mockResolvedValueOnce({
            license_id: 1,
            license_number: "LEVEL2",
            planning_state: "CURRENT",
            message: "Planning complete.",
            result: {},
        });
        fireEvent.click(screen.getByRole("button", { name: "Auto Plan" }));
        expect(await screen.findByText("Over-utilized")).toBeInTheDocument();
        expect(screen.getByText("(1.000)")).toHaveClass("text-destructive");
        expect(screen.getByText("($2.00)")).toHaveClass("text-destructive");
        expect(screen.queryByText("351,702.510")).not.toBeInTheDocument();
        vi.mocked(autoPlanLicense).mockClear();
    });

    it("keeps Auto Plan disabled until the synchronous forced request completes", async () => {
        let resolvePlan!: (value: AutoPlanResponse) => void;
        vi.mocked(autoPlanLicense).mockReturnValueOnce(new Promise((resolve) => {
            resolvePlan = resolve;
        }) as ReturnType<typeof autoPlanLicense>);

        renderEditor(<PlanningEditor licenseId={430} licenseNumber="SYNC" canWrite />);
        const button = await screen.findByRole("button", { name: "Auto Plan" });
        fireEvent.click(button);

        expect(autoPlanLicense).toHaveBeenCalledTimes(1);
        expect(autoPlanLicense).toHaveBeenCalledWith(430);
        expect(button).toBeDisabled();
        expect(screen.getByRole("button", { name: "Planning…" })).toBeDisabled();

        // A second click during the in-flight transaction is ignored.
        fireEvent.click(button);
        expect(autoPlanLicense).toHaveBeenCalledTimes(1);

        resolvePlan({
            license_id: 430,
            license_number: "SYNC",
            planning_state: "CURRENT",
            message: "Auto Plan completed.",
            result: {},
        });
        expect(await screen.findByRole("button", { name: "Auto Plan" })).toBeEnabled();
    });

    it("recovers the Auto Plan action after a synchronous failure", async () => {
        vi.mocked(autoPlanLicense).mockRejectedValueOnce({
            response: { data: { detail: "Planning transaction failed" } },
        });
        renderEditor(<PlanningEditor licenseId={431} licenseNumber="SYNC-ERROR" canWrite />);

        const button = await screen.findByRole("button", { name: "Auto Plan" });
        fireEvent.click(button);

        expect(await screen.findByRole("button", { name: "Auto Plan" })).toBeEnabled();
        expect(autoPlanLicense).toHaveBeenCalledWith(431);
    });
});
