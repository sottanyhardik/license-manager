import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import ItemNameRules from "./ItemNameRules";

vi.mock("@/api/planningRuleApi", () => ({
    fetchSionNormSummaries: vi.fn().mockResolvedValue([{ id: 17, norm_class: "A3627", is_active: true }]),
}));

describe("ItemNameRules", () => {
    it("links Add rule to a prefilled new rule on the item's SION", async () => {
        render(<MemoryRouter><ItemNameRules itemId={9} norms={[17]} canWrite /></MemoryRouter>);
        const link = await screen.findByRole("link", { name: "Add rule" });
        expect(link).toHaveAttribute("href", "/planning?sion=17&view=rules&new_rule=1&item=9");
        expect(await screen.findByText("A3627")).toBeInTheDocument();
    });

    it("offers no link without write access or without a norm", () => {
        const { rerender } = render(<MemoryRouter><ItemNameRules itemId={9} norms={[17]} canWrite={false} /></MemoryRouter>);
        expect(screen.queryByRole("link", { name: "Add rule" })).toBeNull();
        rerender(<MemoryRouter><ItemNameRules itemId={9} norms={[]} canWrite /></MemoryRouter>);
        expect(screen.getByText(/no SION norm/)).toBeInTheDocument();
    });
});
