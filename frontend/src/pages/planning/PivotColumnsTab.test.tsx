import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import PivotColumnsTab from "./PivotColumnsTab";
import * as api from "@/services/api/pivotRuleApi";

vi.mock("@/services/api/pivotRuleApi");
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
const m = vi.mocked(api);

const COLUMNS: api.EffectiveColumn[] = [
    { name: "FOOD FLAVOUR", source: "planning_rule", rule_id: 1, rule_name: "FOOD FLAVOUR" },
    { name: "OLIVE OIL", source: "planning_rule", rule_id: 2, rule_name: "VEG OIL" },
    { name: "YEAST", source: "stored_column", rule_id: null, rule_name: null },
    { name: "ALUMINIUM FOIL", source: "stored_column", rule_id: null, rule_name: null },
];

describe("PivotColumnsTab", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        m.getEffectiveColumns.mockResolvedValue(COLUMNS);
        m.listColumnOrders.mockResolvedValue([{ id: 7, norm_scope: "E126", position: 10, categories: ["YEAST", "OLIVE OIL", "ALUMINIUM FOIL"] }]);
        m.updateColumnOrder.mockResolvedValue({} as never);
    });

    it("shows each column with the planning rule behind it, or none", async () => {
        render(<PivotColumnsTab norm="E126" version="a" />);
        expect(await screen.findByText("Planning rule: VEG OIL")).toBeInTheDocument();
        expect(screen.getAllByText("No planning rule")).toHaveLength(2);
        expect(screen.queryByRole("button", { name: "Move FOOD FLAVOUR up" })).not.toBeInTheDocument(); // rule-driven: reorder the rules
    });

    it("saves a moved rule-less column after the rule-driven ones and reloads", async () => {
        render(<PivotColumnsTab norm="E126" version="a" />);
        fireEvent.click(await screen.findByRole("button", { name: "Move YEAST down" }));
        await waitFor(() => expect(m.updateColumnOrder).toHaveBeenCalledWith(7, { categories: ["OLIVE OIL", "ALUMINIUM FOIL", "YEAST"] }));
        await waitFor(() => expect(m.getEffectiveColumns).toHaveBeenCalledTimes(2));
    });

    it("reloads when the planning rules change", async () => {
        const { rerender } = render(<PivotColumnsTab norm="E126" version="a" />);
        await screen.findByText("YEAST");
        rerender(<PivotColumnsTab norm="E126" version="b" />);
        await waitFor(() => expect(m.getEffectiveColumns).toHaveBeenCalledTimes(2));
    });
});
