import { describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import TradesListView, { type TradeGroup } from "./TradesListView";

vi.mock("../../api/axios", () => ({ default: { get: vi.fn() } }));

const singleTrade = {
  id: 9,
  direction: "SALE",
  direction_label: "Sale",
  invoice_number: "INV-009",
  invoice_date: "2026-08-22",
  license_type_label: "Advance Authorisation",
  from_company_label: "Exporter One",
  to_company_label: "Buyer Two",
  total_amount: "0",
  paid_or_received: "1500.50",
  due_amount: "0",
  boes: [{ bill_of_entry_number: "BOE-1" }],
  lines: [{ id: 4, sr_number: 1, description: "Item one", qty_kg: "0", cif_fc: "0", cif_inr: "0", amount_inr: "0" }],
};

function renderView(groups: TradeGroup[] = [{ type: "single", trade: singleTrade, pairKey: "single-9" }], onEdit?: (id: number) => void) {
  return render(<TradesListView
    loading={false}
    data={[singleTrade]}
    tradeGroups={groups}
    canWrite
    entityName="trades"
    filterParams={{}}
    currentPage={1}
    pageSize={25}
    navigate={vi.fn()}
    onEdit={onEdit}
    onDelete={vi.fn()}
    onOpenLink={vi.fn()} onViewTrade={vi.fn()}
    onCopyToCounterpart={vi.fn()}
    onTransferLetter={vi.fn()}
    expandedTrades={new Set()}
    onToggleTrade={vi.fn()}
    expandedPairs={new Set()}
    onTogglePair={vi.fn()}
  />);
}

describe("TradesListView", () => {
  it("Edit uses the workspace onEdit (which keeps the list query string) when provided", () => {
    const onEdit = vi.fn();
    renderView(undefined, onEdit);
    fireEvent.click(screen.getByTitle("Edit"));
    expect(onEdit).toHaveBeenCalledWith(9);
  });

  it("renders explicit zero values together with all trade identity, counterparty, BOE, amount, and action information", () => {
    renderView();
    expect(screen.getByText("INV-009")).toBeInTheDocument();
    expect(screen.getByText("Exporter One")).toBeInTheDocument();
    expect(screen.getAllByText("Buyer Two").length).toBeGreaterThan(0);
    expect(screen.getByText("BOE-1")).toBeInTheDocument();
    expect(screen.getAllByText("₹0").length).toBeGreaterThan(0);
    expect(screen.getByTitle("Transfer Letter")).toBeInTheDocument();
    expect(screen.getByTitle("Edit")).toBeInTheDocument();
  });

  it("uses an accessible paired-trade disclosure instead of a clickable div", () => {
    const sale = { ...singleTrade, id: 10, invoice_number: "SALE-10" };
    const purchase = { ...singleTrade, id: 11, direction: "PURCHASE", invoice_number: "PURCHASE-11" };
    const onTogglePair = vi.fn();
    render(<TradesListView
      loading={false} data={[sale, purchase]}
      tradeGroups={[{ type: "pair", sale, purchase, pairKey: "pair-10" }]}
      canWrite entityName="trades" filterParams={{}} currentPage={1} pageSize={25}
      navigate={vi.fn()} onDelete={vi.fn()} onOpenLink={vi.fn()} onViewTrade={vi.fn()} onCopyToCounterpart={vi.fn()} onTransferLetter={vi.fn()}
      expandedTrades={new Set()} onToggleTrade={vi.fn()} expandedPairs={new Set()} onTogglePair={onTogglePair}
    />);
    const button = screen.getByRole("button", { name: /sale.*purchase/i });
    expect(button).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(button);
    expect(onTogglePair).toHaveBeenCalledWith("pair-10");
  });

  describe("row actions (characterization)", () => {
    const handlers = () => ({
      navigate: vi.fn(), onDelete: vi.fn(), onOpenLink: vi.fn(), onViewTrade: vi.fn(), onCopyToCounterpart: vi.fn(), onTransferLetter: vi.fn(),
      onToggleTrade: vi.fn(), onTogglePair: vi.fn(),
    });
    const draw = (trade: Record<string, unknown>, canWrite: boolean, h = handlers()) => {
      render(<TradesListView
        loading={false} data={[trade as never]} tradeGroups={[{ type: "single", trade: trade as never, pairKey: "s" }]}
        canWrite={canWrite} entityName="trades" filterParams={{}} currentPage={1} pageSize={25}
        {...h} expandedTrades={new Set()} expandedPairs={new Set()}
      />);
      return h;
    };

    it("sends Edit to the full-form edit route and Delete / Transfer Letter to their handlers", () => {
      const h = draw(singleTrade, true);
      fireEvent.click(screen.getByTitle("Edit"));
      expect(h.navigate).toHaveBeenCalledWith("/trades/9/edit");
      fireEvent.click(screen.getByTitle("Delete"));
      expect(h.onDelete).toHaveBeenCalledWith(expect.objectContaining({ id: 9 }));
      fireEvent.click(screen.getByTitle("Transfer Letter"));
      expect(h.onTransferLetter).toHaveBeenCalledWith(expect.objectContaining({ id: 9 }));
    });

    it("offers Copy and Link only to writers, and only while the trade is unlinked", () => {
      const h = draw(singleTrade, true);
      fireEvent.click(screen.getByTitle("Copy this Sale to a linked Purchase"));
      expect(h.onCopyToCounterpart).toHaveBeenCalled();
      fireEvent.click(screen.getByTitle("Link to existing trade"));
      expect(h.onOpenLink).toHaveBeenCalled();
    });

    it("hides every write action from a read-only user but keeps Transfer Letter", () => {
      draw(singleTrade, false);
      for (const title of ["Edit", "Delete", "Link to existing trade", "Copy this Sale to a linked Purchase"]) {
        expect(screen.queryByTitle(title)).not.toBeInTheDocument();
      }
      expect(screen.getByTitle("Transfer Letter")).toBeInTheDocument();
    });

    it("replaces Copy and Link with a Linked action once the trade has a counterpart", () => {
      draw({ ...singleTrade, counterpart_info: { id: 12, type: "purchase" } }, true);
      expect(screen.getByTitle("View Linked Purchase")).toBeInTheDocument();
      expect(screen.queryByTitle("Link to existing trade")).not.toBeInTheDocument();
      expect(screen.queryByTitle("Copy this Sale to a linked Purchase")).not.toBeInTheDocument();
    });

    it("opens the linked trade in the read-only drawer, for writers and read-only users alike, without navigating", () => {
      for (const canWrite of [true, false]) {
        const h = draw({ ...singleTrade, counterpart_info: { id: 12, type: "purchase" } }, canWrite);
        fireEvent.click(screen.getByTitle("View Linked Purchase"));
        expect(h.onViewTrade).toHaveBeenCalledWith(12);
        expect(h.navigate).not.toHaveBeenCalled();
        cleanup();
      }
    });
  });
});

