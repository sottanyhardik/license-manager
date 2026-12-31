import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import * as apiModule from "@/services/api/pivotRuleApi";
import ColumnOrderPanel from "./ColumnOrderPanel";

vi.mock("sonner", () => ({ toast: { error: vi.fn(), success: vi.fn() } }));
vi.mock("@/services/api/pivotRuleApi");
const api = vi.mocked(apiModule);

const ROWS: apiModule.PivotNormColumns[] = [
    { id: 1, norm_scope: "A3627", position: 10, categories: ["RUTILE", "SODA ASH"] },
    { id: 2, norm_scope: "E126", position: 20, categories: ["FOOD FLAVOUR", "PKO"] },
];

beforeEach(() => {
    vi.clearAllMocks();
    api.listColumnOrders.mockResolvedValue(ROWS);
    api.updateColumnOrder.mockResolvedValue(ROWS[0]);
});

describe("ColumnOrderPanel", () => {
    it("lists each norm block with its columns in order", async () => {
        render(<ColumnOrderPanel rules={[]} />);
        expect(await screen.findByText("A3627")).toBeInTheDocument();
        expect(screen.getByText("RUTILE")).toBeInTheDocument();
        expect(screen.getByText("PKO")).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Move A3627 block up" })).toBeDisabled();
        expect(screen.getByRole("button", { name: "Move E126 block down" })).toBeDisabled();
    });

    it("saves a reordered column list only after a change", async () => {
        render(<ColumnOrderPanel rules={[]} />);
        await screen.findByText("A3627");
        const [save] = screen.getAllByRole("button", { name: "Save order" });
        expect(save).toBeDisabled();
        fireEvent.click(screen.getByRole("button", { name: "Move SODA ASH up in A3627" }));
        expect(save).toBeEnabled();
        fireEvent.click(save);
        await waitFor(() => expect(api.updateColumnOrder).toHaveBeenCalledWith(1, { categories: ["SODA ASH", "RUTILE"] }));
    });

    it("adds a tidied column from the known categories", async () => {
        render(<ColumnOrderPanel rules={[{ category: "SUGAR" } as apiModule.PivotRule]} />);
        await screen.findByText("A3627");
        fireEvent.change(screen.getByLabelText("Add column to A3627"), { target: { value: " sugar " } });
        fireEvent.click(screen.getByRole("button", { name: "Add to A3627" }));
        expect(await screen.findByText("SUGAR")).toBeInTheDocument();
    });

    it("moves a norm block by renumbering positions", async () => {
        render(<ColumnOrderPanel rules={[]} />);
        await screen.findByText("A3627");
        fireEvent.click(screen.getByRole("button", { name: "Move A3627 block down" }));
        await waitFor(() => expect(api.updateColumnOrder).toHaveBeenCalledTimes(2));
        expect(api.updateColumnOrder).toHaveBeenCalledWith(2, { position: 10 });
        expect(api.updateColumnOrder).toHaveBeenCalledWith(1, { position: 20 });
    });
});
