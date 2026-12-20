import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { CustomsLedgerRow, CustomsLedgerSummary, ReconciliationSummary } from "@/pages/license-balance/types";
import { fmtNum } from "@/pages/license-balance/licenseBalanceHelpers";
import CustomsLedgerTable from "./CustomsLedgerTable";
import FinalReconciliationSection from "./FinalReconciliationSection";

const summary: CustomsLedgerSummary = {
    opening_balance: 50000,
    total_boe_cif: 20000,
    remaining_after_boe: 30000,
    total_pending_allotment_cif: 0,
    computed_balance: 30000,
    customs_available_cif: 30000,
    engine_balance: 30000,
    difference: 0,
    mismatched: false,
    tolerance: 0.01,
};

const rows: CustomsLedgerRow[] = [];

function renderTable(s: CustomsLedgerSummary) {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(
        <QueryClientProvider client={client}>
            <CustomsLedgerTable rows={rows} summary={s} licenseId={1} showHidden={false} onShowHiddenChange={vi.fn()} />
        </QueryClientProvider>,
    );
}

/** Value text rendered next to every element whose label is exactly `label`. */
const valuesFor = (label: string) =>
    screen.getAllByText(label).map((el) => el.parentElement?.textContent?.replace(label, "") ?? "");

describe("CustomsLedgerTable (OD-02)", () => {
    it("labels the customs figure Customs Available CIF, never Available Balance", () => {
        renderTable(summary);

        // Flow strip + summary card.
        expect(screen.getAllByText("Customs Available CIF")).toHaveLength(2);
        expect(screen.queryByText("Available Balance")).toBeNull();
        expect(screen.queryByText(/^Available CIF$/)).toBeNull();
        for (const value of valuesFor("Customs Available CIF")) {
            expect(value).toBe(fmtNum(30000));
        }
    });

    it("reads customs_available_cif, falling back to computed_balance for older payloads", () => {
        const { unmount } = renderTable({ ...summary, customs_available_cif: 12345, computed_balance: 30000 });
        for (const value of valuesFor("Customs Available CIF")) {
            expect(value).toBe(fmtNum(12345));
        }
        unmount();

        const legacy: CustomsLedgerSummary = { ...summary, computed_balance: 777 };
        delete legacy.customs_available_cif;
        renderTable(legacy);
        for (const value of valuesFor("Customs Available CIF")) {
            expect(value).toBe(fmtNum(777));
        }
    });
});

describe("FinalReconciliationSection (OD-02)", () => {
    const rec: ReconciliationSummary = {
        financial_ledger_balance: -5000,
        customs_ledger_balance: 0,
        customs_available_cif: 0,
        balance_engine: -5000,
        difference: 0,
        tolerance: 0.01,
        matched: true,
    };
    const rowValue = (label: string) => {
        const row = screen.getByText(label).closest("tr");
        return row ? within(row).getAllByRole("cell")[1]?.textContent : undefined;
    };

    it("shows financial and customs figures under distinct labels", () => {
        render(<FinalReconciliationSection reconciliation={rec} />);
        expect(rowValue("Financial Ledger Balance")).toBe(fmtNum(-5000));
        expect(rowValue("Customs Available CIF")).toBe(fmtNum(0));
        expect(screen.queryByText("Customs Ledger Balance")).toBeNull();
    });

    it("falls back to customs_ledger_balance when the additive key is absent", () => {
        const legacy: ReconciliationSummary = { ...rec, customs_ledger_balance: 42 };
        delete legacy.customs_available_cif;
        render(<FinalReconciliationSection reconciliation={legacy} />);
        expect(rowValue("Customs Available CIF")).toBe(fmtNum(42));
    });
});
