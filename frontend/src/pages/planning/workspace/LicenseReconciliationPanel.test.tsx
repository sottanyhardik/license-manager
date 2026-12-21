import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";

import { LicenseReconciliationPanel } from "./LicenseReconciliationPanel";

const fetchMock = vi.fn();
vi.mock("@/api/planningRuleApi", () => ({ fetchLicenseReconciliation: (id: number) => fetchMock(id) }));

const kpis = {
    license_total_cif: "1000.00", actual_boe_cif: "100.00", actual_allotment_cif: "50.00", total_actual_used_cif: "150.00",
    actual_balance_cif: "850.00", new_planned_cif: "402.00", total_accounted_cif: "552.00", final_balance_cif: "448.00", overdrawn_cif: "0.00",
};
const wrap = (id: number | null) => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <LicenseReconciliationPanel licenseId={id} /></QueryClientProvider>);

describe("LicenseReconciliationPanel", () => {
    it("renders nothing and does not fetch without a licence", () => {
        wrap(null);
        expect(fetchMock).not.toHaveBeenCalled();
        expect(screen.queryByLabelText("Licence reconciliation")).toBeNull();
    });

    it("shows backend KPIs, items and exceptions verbatim", async () => {
        fetchMock.mockResolvedValue({
            license_id: 5, license_number: "LIC-5", kpis,
            items: [{ plan_id: 1, item_name: "CHEESE", import_item_id: 1, serial_number: 1, planned_quantity: "60.000", remaining_quantity: "60.000",
                unit_price: "5.50", planned_cif_fc: "330.00", remaining_cif_fc: "330.00", actual_boe_quantity: "0.000", actual_boe_cif: "0.00",
                allotment_quantity: "0.000", allotment_cif: "0.00", rule_id: 2, rule_name: "VEG OIL v2", rule_effective_from: "2026-12-21" }],
            exceptions: [{ source: "BOE", record_id: 9, record_number: "B9", source_item_id: 3, quantity: "1.000", cif_fc: "7.00", mapping_status: "AMBIGUOUS" }],
        });
        wrap(5);
        expect(await screen.findByText("Reconciliation · LIC-5")).toBeInTheDocument();
        expect(screen.getByText("552.00")).toBeInTheDocument();
        expect(screen.getByText("VEG OIL v2 (2026-12-21)")).toBeInTheDocument();
        expect(screen.getByText(/BOE attribution exceptions \(1\)/)).toBeInTheDocument();
    });
});
