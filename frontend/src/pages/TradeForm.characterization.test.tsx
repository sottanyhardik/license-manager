/**
 * C6 characterization: pins how the trade form's line billing behaves TODAY (calculations,
 * rounding, payload, validation) so TradeForm can be split or moved into a drawer without a
 * silent change to financial figures.  Expected values are what the code does now; if one
 * fails after a refactor, the refactor changed behaviour.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import TradeForm from "./TradeForm";
import api from "../api/axios";
import { toast } from "sonner";

vi.mock("../api/axios", () => ({ default: { get: vi.fn(), post: vi.fn(), patch: vi.fn() } }));
vi.mock("sonner", () => ({ toast: { error: vi.fn(), loading: vi.fn(() => "toast-id"), success: vi.fn(), warning: vi.fn() } }));
vi.mock("../components/TransferLetterModal", () => ({ default: () => null }));
vi.mock("../components/HybridSelect", () => ({
    default: ({ placeholder }: any) => <button type="button">{placeholder || "Select..."}</button>,
}));

type Line = Record<string, unknown>;

function trade(mode: string, line: Line, extra: Line = {}) {
    return {
        id: 42, direction: "PURCHASE", license_type: "DFIA", from_company: 101, to_company: 202, boes: [],
        invoice_number: "TRD-42", invoice_date: "01-07-2026", remarks: "", purchase_invoice_copy: null,
        from_pan: "", from_gst: "", from_addr_line_1: "", from_addr_line_2: "",
        to_pan: "", to_gst: "", to_addr_line_1: "", to_addr_line_2: "",
        lines: [{ id: 9, sr_number: 501, description: "Line", hsn_code: "49070000", mode, qty_kg: 0, rate_inr_per_kg: 0, cif_fc: 0, exc_rate: 0, cif_inr: 0, fob_inr: 0, pct: 0, amount_inr: 0, ...line }],
        payments: [], incentive_lines: [], ...extra,
    };
}

function renderEdit(data: unknown) {
    (api.get as ReturnType<typeof vi.fn>).mockImplementation((url: string) =>
        Promise.resolve({ data: url === "trades/42/" ? data : {} }));
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(
        <QueryClientProvider client={queryClient}>
            <MemoryRouter initialEntries={["/trades/42/edit"]}>
                <Routes>
                    <Route path="/trades/:id/edit" element={<TradeForm />} />
                    <Route path="/trades" element={<div>Trades list</div>} />
                </Routes>
            </MemoryRouter>
        </QueryClientProvider>,
    );
}

/** The line inputs have no accessible names today, so address them by column order within the first row. */
async function firstRowInputs() {
    const table = await screen.findByRole("table", { name: "Trade line items" });
    // The table renders before the trade has loaded; wait for its data row.
    await waitFor(() => expect(within(table).getAllByRole("row").length).toBeGreaterThan(1));
    const row = within(table).getAllByRole("row")[1];
    await waitFor(() => expect(within(row).queryAllByRole("spinbutton").length).toBeGreaterThan(2));
    return within(row).getAllByRole("spinbutton") as HTMLInputElement[];
}

const set = (input: HTMLInputElement, value: string) => fireEvent.change(input, { target: { value } });
const values = (inputs: HTMLInputElement[]) => inputs.map(i => i.value);

describe("TradeForm line billing (characterization)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        (api.post as ReturnType<typeof vi.fn>).mockResolvedValue({ data: { id: 77 } });
        (api.patch as ReturnType<typeof vi.fn>).mockResolvedValue({ data: { id: 42 } });
        sessionStorage.clear();
    });

    describe("By CIF INR (%)", () => {
        it("derives CIF INR from CIF $ x exchange rate, then amount = CIF INR x % rounded to a whole rupee", async () => {
            renderEdit(trade("CIF_INR", { pct: 7.9 }));
            let [cifFc, exc] = await firstRowInputs();
            set(cifFc, "100");
            [cifFc, exc] = await firstRowInputs();
            set(exc, "83");
            // columns: CIF $, Exch Rate, CIF INR, %, Amount
            expect(values(await firstRowInputs())).toEqual(["100", "83", "8300", "7.9", "656"]);
        });

        it("derives the exchange rate (2 dp) from CIF INR and CIF $ when CIF INR is typed", async () => {
            renderEdit(trade("CIF_INR", { cif_fc: 100, pct: 10 }));
            const [, , cifInr] = await firstRowInputs();
            set(cifInr, "8333");
            const row = await firstRowInputs();
            expect(row[1].value).toBe("83.33");
            expect(row[4].value).toBe("833"); // round(8333 x 10%)
        });

        it("editing the amount back-calculates the % to 3 dp and leaves the amount as typed", async () => {
            renderEdit(trade("CIF_INR", { cif_fc: 100, exc_rate: 83, cif_inr: 8300, pct: 7.9, amount_inr: 656 }));
            const row = await firstRowInputs();
            set(row[4], "830");
            const after = await firstRowInputs();
            expect(after[3].value).toBe("10");
            expect(after[4].value).toBe("830");
        });
    });

    describe("By Quantity (KG x Rate)", () => {
        it("amount = qty x rate rounded to a whole rupee", async () => {
            renderEdit(trade("QTY", {}));
            // columns: CIF $, Qty, Rate, Amount
            let row = await firstRowInputs();
            set(row[1], "12.5");
            row = await firstRowInputs();
            set(row[2], "3.3");
            expect(values(await firstRowInputs())).toEqual(["", "12.5", "3.3", "41"]);
        });

        it("editing the amount back-calculates the rate to 3 dp", async () => {
            renderEdit(trade("QTY", { qty_kg: 3 }));
            const row = await firstRowInputs();
            set(row[3], "10");
            const after = await firstRowInputs();
            expect(after[2].value).toBe("3.333");
            expect(after[3].value).toBe("10");
        });
    });

    describe("By FOB INR (%)", () => {
        it("amount = FOB INR x % rounded to a whole rupee", async () => {
            renderEdit(trade("FOB_INR", { pct: 7.9 }));
            // columns: CIF $, FOB INR, %, Amount
            const row = await firstRowInputs();
            set(row[1], "10000");
            expect((await firstRowInputs())[3].value).toBe("790");
        });
    });

    it("shows the total as the sum of line amounts", async () => {
        renderEdit(trade("CIF_INR", { cif_inr: 8300, pct: 7.9, amount_inr: 656 }));
        await firstRowInputs();
        expect(screen.getByText(/Total Amount/)).toBeInTheDocument();
        expect(screen.getAllByText(/656/).length).toBeGreaterThan(0);
    });

    it("saves an edited trade with PATCH trades/42/ carrying the calculated line values", async () => {
        const user = userEvent.setup();
        renderEdit(trade("CIF_INR", { cif_fc: 100, exc_rate: 83, cif_inr: 8300, pct: 7.9, amount_inr: 656 }));
        await firstRowInputs();
        await user.click(await screen.findByRole("button", { name: /Save Trade/ }));
        await waitFor(() => expect(api.patch).toHaveBeenCalled());
        const [url, body] = (api.patch as ReturnType<typeof vi.fn>).mock.calls[0];
        expect(url).toBe("trades/42/");
        const sent = body instanceof FormData ? Object.fromEntries(body.entries()) : body;
        expect(JSON.stringify(sent)).toContain("656");
    });
    describe("validation (blocks the save before any API call)", () => {
        const save = async () => {
            const user = userEvent.setup();
            await firstRowInputs().catch(() => undefined);
            await user.click(await screen.findByRole("button", { name: /Save Trade/ }));
        };
        const errorsShown = () => (toast.error as ReturnType<typeof vi.fn>).mock.calls.map(c => String(c[0]));

        it("a purchase needs a From Company", async () => {
            renderEdit(trade("QTY", { amount_inr: 100 }, { from_company: null }));
            await save();
            expect(errorsShown().join("\n")).toContain("From Company");
            expect(api.patch).not.toHaveBeenCalled();
        });

        it("a sale needs a To Company, not a From Company", async () => {
            renderEdit(trade("QTY", { amount_inr: 100 }, { direction: "SALE", from_company: null, to_company: null }));
            await save();
            const shown = errorsShown().join("\n");
            expect(shown).toContain("To Company");
            expect(shown).not.toContain("From Company");
            expect(api.patch).not.toHaveBeenCalled();
        });

        it("every DFIA line needs a licence item", async () => {
            renderEdit(trade("QTY", { sr_number: null, amount_inr: 100 }));
            await save();
            expect(errorsShown().join("\n")).toContain("Line 1");
            expect(api.patch).not.toHaveBeenCalled();
        });

        it("a DFIA trade with no lines is rejected", async () => {
            renderEdit({ ...trade("QTY", {}), lines: [] });
            const user = userEvent.setup();
            await user.click(await screen.findByRole("button", { name: /Save Trade/ }));
            expect(errorsShown().join("\n")).toContain("At least one trade line must be added");
            expect(api.patch).not.toHaveBeenCalled();
        });
    });

    describe("Incentive licence lines", () => {
        const incentive = (line: Line) => trade("QTY", {}, { license_type: "INCENTIVE", lines: [], incentive_lines: [{ id: 3, incentive_license: 5, license_value: 0, rate_pct: 0, amount_inr: 0, ...line }] });
        // Re-query on every poll: the table is re-created when the loaded trade replaces the initial state.
        const incentiveInputs = () => waitFor(() => {
            const table = screen.getByRole("table", { name: "Trade line items" });
            const inputs = within(within(table).getAllByRole("row")[1]).getAllByRole("spinbutton") as HTMLInputElement[];
            if (inputs.length < 3) throw new Error("incentive row not rendered yet");
            return inputs;
        });

        it("amount = licence value x rate % rounded to a whole rupee", async () => {
            renderEdit(incentive({}));
            let [value, rate] = await incentiveInputs();
            set(value, "100000");
            [value, rate] = await incentiveInputs();
            set(rate, "1.234");
            expect(values(await incentiveInputs())).toEqual(["100000", "1.234", "1234"]);
        });

        it("editing the amount back-calculates the rate to 3 dp", async () => {
            renderEdit(incentive({ license_value: 100000 }));
            const inputs = await incentiveInputs();
            set(inputs[2], "1500");
            const after = await incentiveInputs();
            expect(after[1].value).toBe("1.5");
            expect(after[2].value).toBe("1500");
        });
    });
});
