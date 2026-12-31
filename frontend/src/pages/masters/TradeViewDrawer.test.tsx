import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import api from "../../api/axios";
import TradeViewDrawer from "./TradeViewDrawer";

vi.mock("../../api/axios", () => ({ default: { get: vi.fn() } }));

const trade = {
    id: 12, direction: "PURCHASE", direction_label: "Purchase", invoice_number: "PUR-12", invoice_date: "2026-08-01",
    license_type_label: "DFIA", from_company_label: "Seller Ltd", to_company_label: "Us Ltd",
    total_amount: "1000", paid_or_received: "400", due_amount: "600",
    boes: [{ bill_of_entry_number: "BOE-7" }],
    lines: [{ id: 1, sr_number_label: "3", description: "Film", hsn_code: "3920", qty_kg: "10", cif_fc: "5", cif_inr: "400", amount_inr: "1000" }],
};

function renderDrawer(props: Partial<React.ComponentProps<typeof TradeViewDrawer>> = {}) {
    const onEdit = vi.fn();
    const onClose = vi.fn();
    render(
        <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
            <TradeViewDrawer tradeId={12} canWrite={false} onClose={onClose} onEdit={onEdit} {...props} />
        </QueryClientProvider>,
    );
    return { onEdit, onClose };
}

describe("TradeViewDrawer", () => {
    beforeEach(() => { vi.clearAllMocks(); vi.mocked(api.get).mockResolvedValue({ data: trade }); });

    it("shows the trade read-only: parties, amounts, BOE and lines", async () => {
        renderDrawer();
        expect(await screen.findByRole("dialog", { name: "Trade PUR-12" })).toBeInTheDocument();
        expect(await screen.findByText("Seller Ltd")).toBeInTheDocument();
        expect(screen.getAllByText("₹1,000")).toHaveLength(2); // header total and the line amount
        expect(screen.getByText("Paid INR")).toBeInTheDocument();
        expect(screen.getByText("BOE-7")).toBeInTheDocument();
        expect(screen.getByText("Film")).toBeInTheDocument();
        expect(api.get).toHaveBeenCalledWith("trades/12/");
    });

    it("offers the full edit form only to writers", async () => {
        const first = renderDrawer({ canWrite: true });
        fireEvent.click(await screen.findByRole("button", { name: "Edit this trade" }));
        expect(first.onEdit).toHaveBeenCalledWith(12);
    });

    it("has no edit button for a read-only user", async () => {
        renderDrawer({ canWrite: false });
        await screen.findByText("Seller Ltd");
        expect(screen.queryByRole("button", { name: "Edit this trade" })).not.toBeInTheDocument();
    });

    it("stays closed with no trade id and fetches nothing", () => {
        renderDrawer({ tradeId: null });
        expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
        expect(api.get).not.toHaveBeenCalled();
    });

    it("says so when the trade cannot be loaded", async () => {
        vi.mocked(api.get).mockRejectedValue(new Error("nope"));
        renderDrawer();
        expect(await screen.findByRole("alert")).toHaveTextContent("Failed to load this trade.");
    });
});
