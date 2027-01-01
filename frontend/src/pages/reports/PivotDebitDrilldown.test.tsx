import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import PivotDebitDrilldown from "./PivotDebitDrilldown";

const get = vi.fn();
vi.mock("../../api/axios", () => ({ default: { get: (...args: unknown[]) => get(...args) } }));

const drill = { license_number: "L1", item_name: "PALM KERNEL OIL", import_item_ids: [4, 5], target_item_id: 9 };

describe("PivotDebitDrilldown", () => {
    it("requests the cell's source rows and target, and lists BOEs with their total", async () => {
        get.mockResolvedValueOnce({ data: { count: 2, total_qty: "650.000", total_cif_fc: "1300.00", rows: [
            { boe_id: 1, bill_of_entry_number: "B-1", bill_of_entry_date: "2027-01-02", company: "Co", port: "NHAVA", serial_number: 1, qty: "400.000", cif_fc: "800.00", planning_target: "PALM KERNEL OIL" },
            { boe_id: 2, bill_of_entry_number: "B-2", bill_of_entry_date: null, company: null, port: null, serial_number: 1, qty: "250.000", cif_fc: "500.00", planning_target: "PALM KERNEL OIL" },
        ] } });
        render(<PivotDebitDrilldown drill={drill} onClose={() => {}} />);
        await screen.findByText("B-1");
        expect(get).toHaveBeenCalledWith("item-pivot/debits/?import_item_ids=4%2C5&target_item_id=9");
        expect(screen.getByText("B-2")).toBeTruthy();
        expect(screen.getByText("650.000")).toBeTruthy();
    });

    it("shows an empty state and an error state", async () => {
        get.mockResolvedValueOnce({ data: { count: 0, rows: [], total_qty: "0", total_cif_fc: "0" } });
        const { rerender } = render(<PivotDebitDrilldown drill={drill} onClose={() => {}} />);
        await screen.findByText("No BOE debits.");
        get.mockRejectedValueOnce(new Error("x"));
        rerender(<PivotDebitDrilldown drill={{ ...drill, target_item_id: null }} onClose={() => {}} />);
        await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("Could not load"));
    });
});
