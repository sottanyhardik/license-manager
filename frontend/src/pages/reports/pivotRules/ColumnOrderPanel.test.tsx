import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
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

const SAME: apiModule.PivotColumnLayout = { changed: false, moved_columns: 0, scanned_licences: 287, norms: [], norm_order_before: ["A3627", "E126"], norm_order_after: ["A3627", "E126"] };
const REORDERED: apiModule.PivotColumnLayout = {
    changed: true, moved_columns: 2, scanned_licences: 287,
    norms: [{ norm: "A3627", before: ["RUTILE", "SODA ASH"], after: ["SODA ASH", "RUTILE"], moved: ["SODA ASH", "RUTILE"] }],
    norm_order_before: ["A3627", "E126"], norm_order_after: ["E126", "A3627"],
};

beforeEach(() => {
    vi.clearAllMocks();
    api.previewColumnChange.mockResolvedValue(SAME); // by default a change alters no visible column, so it applies at once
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
        await waitFor(() => expect(api.updateColumnOrder).toHaveBeenCalledWith(1, { categories: ["RUTILE", "SODA ASH", "SUGAR"] }));
        expect(api.previewColumnChange).toHaveBeenCalledWith({ id: 1, columns: { categories: ["RUTILE", "SODA ASH", "SUGAR"] } });
    });

    it("moves a norm block by renumbering positions", async () => {
        render(<ColumnOrderPanel rules={[]} />);
        await screen.findByText("A3627");
        fireEvent.click(screen.getByRole("button", { name: "Move A3627 block down" }));
        await waitFor(() => expect(api.updateColumnOrder).toHaveBeenCalledTimes(2));
        expect(api.updateColumnOrder).toHaveBeenCalledWith(2, { position: 10 });
        expect(api.updateColumnOrder).toHaveBeenCalledWith(1, { position: 20 });
    });

    describe("preview step", () => {
        it("previews removing a column and saves only once confirmed", async () => {
            api.previewColumnChange.mockResolvedValue(REORDERED);
            render(<ColumnOrderPanel rules={[]} />);
            await screen.findByText("A3627");
            fireEvent.click(screen.getByRole("button", { name: "Remove RUTILE from A3627" }));
            const dialog = await screen.findByRole("dialog");
            expect(within(dialog).getByText("Save the A3627 column order")).toBeInTheDocument();
            expect(api.previewColumnChange).toHaveBeenCalledWith({ id: 1, columns: { categories: ["SODA ASH"] } });
            expect(api.updateColumnOrder).not.toHaveBeenCalled();
            fireEvent.click(within(dialog).getByRole("button", { name: /apply change/i }));
            await waitFor(() => expect(api.updateColumnOrder).toHaveBeenCalledWith(1, { categories: ["SODA ASH"] }));
        });

        it("keeps the column when a removal is cancelled", async () => {
            api.previewColumnChange.mockResolvedValue(REORDERED);
            render(<ColumnOrderPanel rules={[]} />);
            await screen.findByText("A3627");
            fireEvent.click(screen.getByRole("button", { name: "Remove RUTILE from A3627" }));
            fireEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Cancel" }));
            await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
            expect(api.updateColumnOrder).not.toHaveBeenCalled();
            expect(screen.getByText("RUTILE")).toBeInTheDocument();
        });

        it("saves a column list straight away when the pivot would look the same", async () => {
            render(<ColumnOrderPanel rules={[]} />);
            await screen.findByText("A3627");
            fireEvent.click(screen.getByRole("button", { name: "Move SODA ASH up in A3627" }));
            fireEvent.click(screen.getAllByRole("button", { name: "Save order" })[0]);
            await waitFor(() => expect(api.updateColumnOrder).toHaveBeenCalledWith(1, { categories: ["SODA ASH", "RUTILE"] }));
            expect(api.previewColumnChange).toHaveBeenCalledWith({ id: 1, columns: { categories: ["SODA ASH", "RUTILE"] } });
            expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
        });

        it("shows the layout before and after, and saves only once confirmed", async () => {
            api.previewColumnChange.mockResolvedValue(REORDERED);
            render(<ColumnOrderPanel rules={[]} />);
            await screen.findByText("A3627");
            fireEvent.click(screen.getByRole("button", { name: "Move SODA ASH up in A3627" }));
            fireEvent.click(screen.getAllByRole("button", { name: "Save order" })[0]);

            const dialog = await screen.findByRole("dialog");
            expect(within(dialog).getByText("Save the A3627 column order")).toBeInTheDocument();
            expect(dialog).toHaveTextContent("2 columns in 1 norm would change position and the norm blocks would be reordered.");
            expect(dialog).toHaveTextContent("RUTILE · SODA ASH");
            expect(dialog).toHaveTextContent("SODA ASH · RUTILE");
            expect(dialog).toHaveTextContent("E126 · A3627");
            expect(api.updateColumnOrder).not.toHaveBeenCalled();

            fireEvent.click(within(dialog).getByRole("button", { name: /apply change/i }));
            await waitFor(() => expect(api.updateColumnOrder).toHaveBeenCalledWith(1, { categories: ["SODA ASH", "RUTILE"] }));
        });

        it("saves nothing when the user cancels", async () => {
            api.previewColumnChange.mockResolvedValue(REORDERED);
            render(<ColumnOrderPanel rules={[]} />);
            await screen.findByText("A3627");
            fireEvent.click(screen.getByRole("button", { name: "Move SODA ASH up in A3627" }));
            fireEvent.click(screen.getAllByRole("button", { name: "Save order" })[0]);
            fireEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Cancel" }));
            await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
            expect(api.updateColumnOrder).not.toHaveBeenCalled();
        });

        it("previews a block move with the new positions and applies it after confirming", async () => {
            api.previewColumnChange.mockResolvedValue(REORDERED);
            render(<ColumnOrderPanel rules={[]} />);
            await screen.findByText("A3627");
            fireEvent.click(screen.getByRole("button", { name: "Move A3627 block down" }));
            const dialog = await screen.findByRole("dialog");
            expect(api.previewColumnChange).toHaveBeenCalledWith({ positions: { 1: 20, 2: 10 } });
            expect(within(dialog).getByText("Move the A3627 block down")).toBeInTheDocument();
            expect(api.updateColumnOrder).not.toHaveBeenCalled();
            fireEvent.click(within(dialog).getByRole("button", { name: /apply change/i }));
            await waitFor(() => expect(api.updateColumnOrder).toHaveBeenCalledTimes(2));
        });

        it("offers to apply anyway when the layout cannot be checked", async () => {
            api.previewColumnChange.mockRejectedValue({ response: { status: 500 } });
            render(<ColumnOrderPanel rules={[]} />);
            await screen.findByText("A3627");
            fireEvent.click(screen.getByRole("button", { name: "Move SODA ASH up in A3627" }));
            fireEvent.click(screen.getAllByRole("button", { name: "Save order" })[0]);
            const dialog = await screen.findByRole("dialog");
            expect(dialog).toHaveTextContent("The impact could not be checked. Apply anyway?");
            fireEvent.click(within(dialog).getByRole("button", { name: /apply change/i }));
            await waitFor(() => expect(api.updateColumnOrder).toHaveBeenCalledWith(1, { categories: ["SODA ASH", "RUTILE"] }));
        });
    });
});
