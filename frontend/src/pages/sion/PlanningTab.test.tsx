import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AuthContext } from "@/context/AuthContext";
import PlanningTab from "./PlanningTab";

const m = vi.hoisted(() => ({ list: vi.fn(), overview: vi.fn(), views: vi.fn(), auto: vi.fn() }));
vi.mock("@/services/api/licenseApi", () => ({ fetchLicenseList: m.list }));
vi.mock("@/services/api/planningRuleApi", () => ({ autoPlanLicense: m.auto }));
vi.mock("./sionPlanApi", () => ({ getPlanOverview: m.overview, getPlanViews: m.views }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const OVERVIEW = {
    license: { id: 7, license_number: "LIC7" }, warnings: ["MULTI_SION"],
    sions: [{
        norm: "E132", engine_vs_saved: "DIFFERENT", engine_error: null, export_items: [],
        rules: [{ rule_id: 1, name: "CHEESE", priority: 1, strategy: "X", outcome: "MATCHED", shadowed_by: null }],
        import_items: [{
            id: 1, hs_code: "0406", description: "CHEESE", quantity: "10.000", available_quantity: "10.000",
            mapping: { status: "NOT_VERIFIED", items: [], reason: "" },
            engine_plan: [{ target_item: "CHEESE", quantity: "10.000", cif: "5.00", rule_id: 1 }],
            saved_plan: [{ target_item: "CHEESE", quantity: "4.000", cif: "2.00", plan_id: 1, stage: "PLANNED", allotted_quantity: "1.000", remaining_quantity: "3.000" }],
        }],
    }],
};

const renderTab = (roles: string[]) => render(
    <AuthContext.Provider value={{ hasAnyRole: (r: string[]) => r.some((x) => roles.includes(x)) } as never}>
        <MemoryRouter initialEntries={["/sion/planning?licence=7"]}><PlanningTab /></MemoryRouter>
    </AuthContext.Provider>);

describe("PlanningTab", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        m.overview.mockResolvedValue(OVERVIEW);
        m.views.mockResolvedValue({ group_by: "licence", stage: "PLANNED", summary: { lines: 1, planned_quantity: "4.000", planned_cif_fc: "2.00", allotted_quantity: "1.000", remaining_quantity: "3.000" }, results: [] });
        m.auto.mockResolvedValue({ message: "done" });
    });

    it("shows engine and saved plan side by side with server strings and warnings", async () => {
        renderTab(["LICENSE_MANAGER"]);
        expect(await screen.findByText("CHEESE: 10.000 / 5.00")).toBeTruthy();
        expect(screen.getByText(/CHEESE: 4.000 \/ 2.00 \(allotted 1.000, remaining 3.000\)/)).toBeTruthy();
        expect(screen.getByText("Saved plan differs from engine")).toBeTruthy();
        expect(screen.getByText(/more than one SION/)).toBeTruthy();
        expect(screen.getByText("NOT VERIFIED")).toBeTruthy();
    });

    it("group-by switch calls plan views", async () => {
        renderTab(["LICENSE_MANAGER"]);
        await screen.findByText("Saved plan total: 1 lines, qty 4.000, allotted 1.000, remaining 3.000, CIF 2.00");
        fireEvent.click(screen.getByRole("button", { name: "Rule" }));
        await waitFor(() => expect(m.views).toHaveBeenLastCalledWith({ group_by: "rule", license_number: "LIC7" }));
    });

    it("Auto plan needs confirmation and states no allotment is created", async () => {
        renderTab(["LICENSE_MANAGER"]);
        await screen.findByText("Saved plan differs from engine");
        fireEvent.click(screen.getByRole("button", { name: "Auto plan" }));
        expect(m.auto).not.toHaveBeenCalled();
        expect(screen.getByText(/creates no allotment/)).toBeTruthy();
        fireEvent.click(screen.getByRole("button", { name: "Replace saved plan" }));
        await waitFor(() => expect(m.auto).toHaveBeenCalledWith(7));
    });

    it("hides Auto plan without LICENSE_MANAGER", async () => {
        renderTab(["LICENSE_VIEWER"]);
        await screen.findByText("Saved plan differs from engine");
        expect(screen.queryByRole("button", { name: "Auto plan" })).toBeNull();
    });
});
