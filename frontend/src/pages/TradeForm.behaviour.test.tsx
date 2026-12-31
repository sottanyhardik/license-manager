/**
 * C6 characterization (part 2): pins the trade form's non-arithmetic behaviour - transaction and
 * licence types, company autofill, BOE line prefill, invoice-number prefill, copy-to-counterpart,
 * the unsaved-changes guard, backend error mapping and payments - before TradeForm is split or
 * a drawer is added.  Part 1 (TradeForm.characterization.test.tsx) pins the line arithmetic.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { toast } from "sonner";

import TradeForm from "./TradeForm";
import api from "../api/axios";

vi.mock("../api/axios", () => ({ default: { get: vi.fn(), post: vi.fn(), patch: vi.fn() } }));
vi.mock("sonner", () => ({ toast: { error: vi.fn(), loading: vi.fn(() => "toast-id"), success: vi.fn(), warning: vi.fn() } }));
vi.mock("../components/TransferLetterModal", () => ({ default: () => null }));

// Each HybridSelect is a button; clicking it "picks" the next value queued for its endpoint.
// Company selects are told apart by DOM order: first = From Company, second = To Company.
const { picks } = vi.hoisted(() => ({ picks: {} as Record<string, unknown[]> }));
vi.mock("../components/HybridSelect", () => ({
    default: ({ fieldMeta, onChange, placeholder }: any) => (
        <button
            type="button"
            data-endpoint={fieldMeta?.endpoint}
            onClick={(event) => {
                const endpoint = fieldMeta?.endpoint as string;
                const all = Array.from(event.currentTarget.ownerDocument.querySelectorAll(`[data-endpoint="${endpoint}"]`));
                const key = `${endpoint}#${all.indexOf(event.currentTarget)}`;
                onChange((picks[key] ?? picks[endpoint] ?? []).shift());
            }}
        >
            {placeholder || "Select..."}
        </button>
    ),
}));

type Rec = Record<string, unknown>;
const get = api.get as ReturnType<typeof vi.fn>;
const post = api.post as ReturnType<typeof vi.fn>;
const patch = api.patch as ReturnType<typeof vi.fn>;

function where() { return screen.getByTestId("where").textContent; }
function Where() { const l = useLocation(); return <output data-testid="where">{l.pathname}</output>; }

function trade(extra: Rec = {}) {
    return {
        id: 42, direction: "PURCHASE", license_type: "DFIA", from_company: 101, to_company: 202, boes: [],
        invoice_number: "TRD-42", invoice_date: "01-07-2026", remarks: "", purchase_invoice_copy: null,
        from_pan: "", from_gst: "", from_addr_line_1: "", from_addr_line_2: "",
        to_pan: "", to_gst: "", to_addr_line_1: "", to_addr_line_2: "",
        lines: [{ id: 9, sr_number: 501, description: "Line", hsn_code: "49070000", mode: "QTY", qty_kg: 1, rate_inr_per_kg: 100, cif_fc: 0, exc_rate: 0, cif_inr: 0, fob_inr: 0, pct: 0, amount_inr: 100 }],
        payments: [], incentive_lines: [], ...extra,
    };
}

function renderForm(path: string, data?: Rec, handlers: Record<string, (url: string, config?: Rec) => unknown> = {}) {
    get.mockImplementation((url: string, config?: Rec) => {
        if (handlers[url]) return handlers[url](url, config);
        return Promise.resolve({ data: url === "trades/42/" ? data : {} });
    });
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(
        <QueryClientProvider client={queryClient}>
            <MemoryRouter initialEntries={[path]}>
                <Routes>
                    <Route path="/trades/create" element={<><TradeForm /><Where /></>} />
                    <Route path="/trades/:id/edit" element={<><TradeForm /><Where /></>} />
                    <Route path="/trades" element={<><div>Trades list</div><Where /></>} />
                </Routes>
            </MemoryRouter>
        </QueryClientProvider>,
    );
}

const toastTexts = (fn: unknown) => (fn as ReturnType<typeof vi.fn>).mock.calls.map(c => String(c[0]));
const payloadOf = (call: unknown[]) => (call[1] instanceof FormData ? Object.fromEntries((call[1] as FormData).entries()) : call[1]) as Rec;

describe("TradeForm behaviour (characterization)", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        Object.keys(picks).forEach(k => delete picks[k]);
        post.mockResolvedValue({ data: { id: 77 } });
        patch.mockResolvedValue({ data: { id: 42 } });
        sessionStorage.clear();
    });

    describe("transaction and licence type", () => {
        it("a new trade starts as a DFIA purchase", async () => {
            renderForm("/trades/create");
            expect(await screen.findByRole("button", { name: /^Purchase/ })).toBeInTheDocument();
            expect(screen.getByRole("button", { name: /DFIA License/ })).toHaveAttribute("aria-pressed", "true");
            expect(screen.getByRole("button", { name: /Incentive License/ })).toHaveAttribute("aria-pressed", "false");
        });

        it("offers to auto-create the linked opposite trade for a purchase or sale only, and only when creating", async () => {
            const user = userEvent.setup();
            renderForm("/trades/create");
            expect(await screen.findByLabelText(/Auto-create linked Sale trade/)).toBeInTheDocument();
            await user.click(screen.getByRole("button", { name: /^Sale/ }));
            expect(screen.getByLabelText(/Auto-create linked Purchase trade/)).toBeInTheDocument();
            await user.click(screen.getByRole("button", { name: /Commission Purchase/ }));
            expect(screen.queryByLabelText(/Auto-create linked/)).not.toBeInTheDocument();
            await user.click(screen.getByRole("button", { name: /Commission Sale/ }));
            expect(screen.queryByLabelText(/Auto-create linked/)).not.toBeInTheDocument();
        });

        it("does not offer auto-create when editing", async () => {
            renderForm("/trades/42/edit", trade());
            await screen.findByRole("button", { name: /Save Trade/ });
            expect(screen.queryByLabelText(/Auto-create linked/)).not.toBeInTheDocument();
        });

        it("Incentive trades show incentive lines instead of licence-item lines, and send only incentive lines", async () => {
            const user = userEvent.setup();
            renderForm("/trades/42/edit", trade({ license_type: "INCENTIVE", lines: [], incentive_lines: [{ id: 3, incentive_license: 5, license_value: 100000, rate_pct: 1, amount_inr: 1000 }] }));
            await user.click(await screen.findByRole("button", { name: /Save Trade/ }));
            await waitFor(() => expect(patch).toHaveBeenCalled());
            const sent = payloadOf(patch.mock.calls[0]);
            expect(sent.license_type).toBe("INCENTIVE");
            expect(sent.lines).toEqual([]);
            expect((sent.incentive_lines as Rec[]).length).toBe(1);
            expect(String((sent.incentive_lines as Rec[])[0].amount_inr)).toBe("1000");
        });

        it("a DFIA trade sends no incentive lines even if some are held in the form", async () => {
            const user = userEvent.setup();
            renderForm("/trades/42/edit", trade({ incentive_lines: [{ id: 3, incentive_license: 5, license_value: 1, rate_pct: 1, amount_inr: 1 }] }));
            await user.click(await screen.findByRole("button", { name: /Save Trade/ }));
            await waitFor(() => expect(patch).toHaveBeenCalled());
            expect(payloadOf(patch.mock.calls[0]).incentive_lines).toEqual([]);
        });
    });

    describe("company details autofill", () => {
        it("choosing From Company fills its PAN, GST and address lines from the master", async () => {
            const user = userEvent.setup();
            renderForm("/trades/create", undefined, {
                "masters/companies/101/": () => Promise.resolve({ data: { pan: "ABCDE1234F", gst_number: "24ABCDE1234F1Z5", address_line_1: "1 Main Rd", address_line_2: "Surat" } }),
            });
            picks["/masters/companies/#0"] = [101];
            await user.click((await screen.findAllByRole("button", { name: "Search and select company..." }))[0]);
            expect(await screen.findByDisplayValue("ABCDE1234F")).toBeInTheDocument();
            expect(screen.getByDisplayValue("24ABCDE1234F1Z5")).toBeInTheDocument();
            expect(screen.getByDisplayValue("1 Main Rd")).toBeInTheDocument();
            expect(screen.getByDisplayValue("Surat")).toBeInTheDocument();
        });

        it("keeps the chosen company and tells the user when its details cannot be fetched", async () => {
            const user = userEvent.setup();
            renderForm("/trades/create", undefined, { "masters/companies/202/": () => Promise.reject(new Error("boom")) });
            picks["/masters/companies/#1"] = [202];
            await user.click((await screen.findAllByRole("button", { name: "Search and select company..." }))[1]);
            await waitFor(() => expect(toastTexts(toast.error)).toContain("Failed to fetch company details"));
        });
    });

    describe("BOE line prefill", () => {
        const boe = {
            exchange_rate: "83.5",
            item_details: [
                { sr_number: 501, item_description: "Foil", hs_code: "76072090", qty: "10", cif_fc: "100", cif_inr: "8350" },
                { sr_number: 502, item_description: "Film", hs_code: "", qty: "5", cif_fc: "50", cif_inr: "4175" },
            ],
        };
        // The BOE picker is only shown for non-purchase trades, so these tests use a sale.
        const BOE_ENDPOINT = "/bill-of-entries/?available_for_trade=true";
        const addBoe = async (user: ReturnType<typeof userEvent.setup>, id: unknown) => {
            picks[BOE_ENDPOINT] = [id];
            await user.click(await screen.findByRole("button", { name: /Add BOE/ }));
            const selects = await screen.findAllByRole("button", { name: "Search and select BOE..." });
            await user.click(selects[selects.length - 1]); // the newly added, empty picker
        };
        const asSale = async (user: ReturnType<typeof userEvent.setup>) => user.click(await screen.findByRole("button", { name: /^Sale/ }));

        it("adds one line per BOE item in the current billing mode with the default 7.9 %, and amount 0", async () => {
            const user = userEvent.setup();
            renderForm("/trades/create", undefined, { "bill-of-entries/9/": () => Promise.resolve({ data: boe }) });
            await asSale(user);
            await addBoe(user, 9);
            await waitFor(() => expect(toastTexts(toast.success)).toContain("BOE details loaded successfully"));
            const table = screen.getByRole("table", { name: "Trade line items" });
            expect(within(table).getAllByRole("row").length - 2).toBe(2); // header + total row + 2 lines
            const first = within(within(table).getAllByRole("row")[1]).getAllByRole("spinbutton") as HTMLInputElement[];
            // CIF $, Exch Rate, CIF INR, %, Amount
            expect(first.map(i => i.value)).toEqual(["100", "83.5", "8350", "7.9", ""]);
        });

        it("accumulates lines when a second BOE is added", async () => {
            const user = userEvent.setup();
            renderForm("/trades/create", undefined, { "bill-of-entries/9/": () => Promise.resolve({ data: boe }), "bill-of-entries/10/": () => Promise.resolve({ data: boe }) });
            await asSale(user);
            await addBoe(user, 9);
            await waitFor(() => expect(within(screen.getByRole("table", { name: "Trade line items" })).getAllByRole("row").length).toBe(4));
            await addBoe(user, 10);
            await waitFor(() => expect(within(screen.getByRole("table", { name: "Trade line items" })).getAllByRole("row").length).toBe(6));
        });

        it("does not prefill when the user already has lines", async () => {
            const user = userEvent.setup();
            renderForm("/trades/42/edit", trade({ direction: "SALE" }), { "bill-of-entries/9/": () => Promise.resolve({ data: boe }) });
            await waitFor(() => expect(screen.getByLabelText("Invoice number")).toHaveValue("TRD-42"));
            await addBoe(user, 9);
            await new Promise(r => setTimeout(r, 50));
            expect(get).not.toHaveBeenCalledWith("bill-of-entries/9/");
        });

        it("reports a failed BOE fetch", async () => {
            const user = userEvent.setup();
            renderForm("/trades/create", undefined, { "bill-of-entries/9/": () => Promise.reject(new Error("nope")) });
            await asSale(user);
            await addBoe(user, 9);
            await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Failed to fetch BOE details", expect.anything()));
        });
    });

    describe("invoice number prefill", () => {
        it("a purchase uses the To Company (buyer) and puts the generated number in the field", async () => {
            const user = userEvent.setup();
            renderForm("/trades/42/edit", trade({ invoice_number: "" }), {
                "trades/prefill-invoice-number/": () => Promise.resolve({ data: { invoice_number: "P/26-27/0001" } }),
            });
            await user.click(await screen.findByRole("button", { name: /Prefill Invoice Number/ }));
            await waitFor(() => expect(screen.getByLabelText("Invoice number")).toHaveValue("P/26-27/0001"));
            const call = get.mock.calls.find(c => c[0] === "trades/prefill-invoice-number/")!;
            expect(call[1].params).toEqual({ direction: "PURCHASE", company_id: 202, invoice_date: expect.stringMatching(/^\d{4}-\d{2}-\d{2}$/) });
            expect(toast.success).toHaveBeenCalledWith("Invoice number generated: P/26-27/0001");
        });

        it("a sale uses the From Company (seller)", async () => {
            const user = userEvent.setup();
            renderForm("/trades/42/edit", trade({ direction: "SALE", invoice_number: "" }), {
                "trades/prefill-invoice-number/": () => Promise.resolve({ data: { invoice_number: "S/1" } }),
            });
            await user.click(await screen.findByRole("button", { name: /Prefill Invoice Number/ }));
            await waitFor(() => expect(get.mock.calls.some(c => c[0] === "trades/prefill-invoice-number/")).toBe(true));
            const call = get.mock.calls.find(c => c[0] === "trades/prefill-invoice-number/")!;
            expect(call[1].params.company_id).toBe(101);
            expect(call[1].params.direction).toBe("SALE");
        });

        it("is disabled until the relevant company is chosen", async () => {
            renderForm("/trades/create");
            expect(await screen.findByRole("button", { name: /Prefill Invoice Number/ })).toBeDisabled();
        });

        it("shows the server's message when generation fails", async () => {
            const user = userEvent.setup();
            renderForm("/trades/42/edit", trade(), {
                "trades/prefill-invoice-number/": () => Promise.reject({ response: { data: { error: "No series configured" } } }),
            });
            await user.click(await screen.findByRole("button", { name: /Prefill Invoice Number/ }));
            await waitFor(() => expect(toast.error).toHaveBeenCalledWith("No series configured"));
        });
    });

    describe("copy to the linked counterpart", () => {
        const confirm = async (user: ReturnType<typeof userEvent.setup>) => user.click(await screen.findByRole("button", { name: "Create" }));

        it("a sale offers 'Copy to Purchase'; confirming POSTs copy-to-purchase and opens the new trade", async () => {
            const user = userEvent.setup();
            post.mockResolvedValue({ data: { created: true, counterpart: { id: 55, type: "purchase" } } });
            renderForm("/trades/42/edit", trade({ direction: "SALE" }));
            await user.click(await screen.findByRole("button", { name: /Copy to Purchase/ }));
            await confirm(user);
            await waitFor(() => expect(post).toHaveBeenCalledWith("trades/42/copy-to-purchase/"));
            await waitFor(() => expect(where()).toBe("/trades/55/edit"));
            expect(toast.success).toHaveBeenCalledWith("Linked Purchase created");
        });

        it("a purchase offers 'Copy to Sale' and says so when the link already existed", async () => {
            const user = userEvent.setup();
            post.mockResolvedValue({ data: { created: false, counterpart: { id: 56, type: "sale" } } });
            renderForm("/trades/42/edit", trade());
            await user.click(await screen.findByRole("button", { name: /Copy to Sale/ }));
            await confirm(user);
            await waitFor(() => expect(post).toHaveBeenCalledWith("trades/42/copy-to-sale/"));
            expect(toast.success).toHaveBeenCalledWith("Existing linked Sale opened");
        });

        it("does nothing if the confirmation is dismissed", async () => {
            const user = userEvent.setup();
            renderForm("/trades/42/edit", trade());
            await user.click(await screen.findByRole("button", { name: /Copy to Sale/ }));
            await user.click(await screen.findByRole("button", { name: /Cancel/ }));
            expect(post).not.toHaveBeenCalled();
        });

        it("shows the server's error and stays on the trade when the copy fails", async () => {
            const user = userEvent.setup();
            post.mockRejectedValue({ response: { data: { error: "Already linked elsewhere" } } });
            renderForm("/trades/42/edit", trade());
            await user.click(await screen.findByRole("button", { name: /Copy to Sale/ }));
            await confirm(user);
            await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Already linked elsewhere"));
            expect(where()).toBe("/trades/42/edit");
        });

        it("an already linked trade shows a link to its counterpart instead of a copy button", async () => {
            renderForm("/trades/42/edit", trade({ counterpart_info: { id: 60, type: "sale" } }));
            expect(await screen.findByRole("button", { name: /Linked · View Sale/ })).toBeInTheDocument();
            expect(screen.queryByRole("button", { name: /Copy to/ })).not.toBeInTheDocument();
        });

        it("commission trades have no copy button", async () => {
            renderForm("/trades/42/edit", trade({ direction: "COMMISSION_PURCHASE" }));
            // The form starts as a purchase; wait for the loaded commission trade to replace it.
            await waitFor(() => expect(screen.getByLabelText("Invoice number")).toHaveValue("TRD-42"));
            expect(screen.queryByRole("button", { name: /Copy to/ })).not.toBeInTheDocument();
        });
    });

    describe("unsaved changes", () => {
        const beforeUnload = () => {
            const event = new Event("beforeunload", { cancelable: true });
            window.dispatchEvent(event);
            return event.defaultPrevented;
        };

        it("lets the tab close freely until something changes, then asks for confirmation", async () => {
            renderForm("/trades/42/edit", trade());
            const invoice = await screen.findByLabelText("Invoice number");
            await waitFor(() => expect(invoice).toHaveValue("TRD-42"));
            expect(beforeUnload()).toBe(false);
            fireEvent.change(invoice, { target: { value: "TRD-43" } });
            await waitFor(() => expect(beforeUnload()).toBe(true));
        });

        it("stops asking once the edit is saved", async () => {
            const user = userEvent.setup();
            renderForm("/trades/42/edit", trade());
            const invoice = await screen.findByLabelText("Invoice number");
            await waitFor(() => expect(invoice).toHaveValue("TRD-42"));
            fireEvent.change(invoice, { target: { value: "TRD-43" } });
            await waitFor(() => expect(beforeUnload()).toBe(true));
            await user.click(screen.getByRole("button", { name: /Save Trade/ }));
            await waitFor(() => expect(where()).toBe("/trades"));
            expect(beforeUnload()).toBe(false);
        });
    });

    describe("saving", () => {
        it("a successful edit confirms and returns to the trade list", async () => {
            const user = userEvent.setup();
            renderForm("/trades/42/edit", trade());
            await user.click(await screen.findByRole("button", { name: /Save Trade/ }));
            await waitFor(() => expect(where()).toBe("/trades"));
            expect(toast.success).toHaveBeenCalledWith("Trade updated successfully");
        });

        it("maps backend field errors to readable 'Field Name: message' toasts and stays on the form", async () => {
            const user = userEvent.setup();
            patch.mockRejectedValue({ response: { data: { invoice_number: ["Duplicate invoice"], non_field_errors: ["Lines do not balance"] } } });
            renderForm("/trades/42/edit", trade());
            await user.click(await screen.findByRole("button", { name: /Save Trade/ }));
            await waitFor(() => expect(toast.error).toHaveBeenCalled());
            expect(toastTexts(toast.error)[0]).toBe("Invoice Number: Duplicate invoice\nError: Lines do not balance");
            expect(where()).toBe("/trades/42/edit");
        });

        it("falls back to the server's detail, then to a generic message", async () => {
            const user = userEvent.setup();
            patch.mockRejectedValueOnce({ response: { data: "oops" } });
            renderForm("/trades/42/edit", trade());
            await user.click(await screen.findByRole("button", { name: /Save Trade/ }));
            await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Failed to save trade"));
        });

        it("creating with 'auto-create linked trade' ticked sends the flag and says the paired trade was created", async () => {
            const user = userEvent.setup();
            renderForm("/trades/create");
            await user.click(await screen.findByLabelText(/Auto-create linked Sale trade/));
            // Satisfy validation: a From Company, and one line with a licence item and an amount.
            picks["/masters/companies/#0"] = [101];
            await user.click(screen.getAllByRole("button", { name: "Search and select company..." })[0]);
            await user.click(screen.getByRole("button", { name: /Add Row/ }));
            picks["/license-items/"] = [{ id: 501, label: "LIC / SR 1", quantity: 10 }];
            await user.click(await screen.findByRole("button", { name: "Select License SR..." }));
            const table = screen.getByRole("table", { name: "Trade line items" });
            const inputs = within(within(table).getAllByRole("row")[1]).getAllByRole("spinbutton") as HTMLInputElement[];
            fireEvent.change(inputs[inputs.length - 1], { target: { value: "100" } });
            await user.click(screen.getByRole("button", { name: /Save Trade/ }));
            await waitFor(() => expect(post).toHaveBeenCalled());
            expect(post.mock.calls[0][0]).toBe("trades/");
            expect(payloadOf(post.mock.calls[0]).auto_create_paired).toBe(true);
            await waitFor(() => expect(where()).toBe("/trades"));
            expect(toast.success).toHaveBeenCalledWith("Trade created! Linked Sale trade also created automatically.");
        });

        it("creating without it sends the flag as false and the plain success message", async () => {
            const user = userEvent.setup();
            renderForm("/trades/create");
            picks["/masters/companies/#0"] = [101];
            await user.click((await screen.findAllByRole("button", { name: "Search and select company..." }))[0]);
            await user.click(screen.getByRole("button", { name: /Add Row/ }));
            picks["/license-items/"] = [{ id: 501, label: "LIC / SR 1", quantity: 10 }];
            await user.click(await screen.findByRole("button", { name: "Select License SR..." }));
            const table = screen.getByRole("table", { name: "Trade line items" });
            const inputs = within(within(table).getAllByRole("row")[1]).getAllByRole("spinbutton") as HTMLInputElement[];
            fireEvent.change(inputs[inputs.length - 1], { target: { value: "100" } });
            await user.click(screen.getByRole("button", { name: /Save Trade/ }));
            await waitFor(() => expect(post).toHaveBeenCalled());
            expect(payloadOf(post.mock.calls[0]).auto_create_paired).toBe(false);
            expect(toast.success).toHaveBeenCalledWith("Trade created successfully");
        });
    });

    describe("payments", () => {
        const payments = [{ id: 1, amount: 500, mode: "BANK", date: "05-07-2026", reference: "UTR1" }];

        it("sends existing payments back with a save", async () => {
            const user = userEvent.setup();
            renderForm("/trades/42/edit", trade({ payments }));
            await user.click(await screen.findByRole("button", { name: /Save Trade/ }));
            await waitFor(() => expect(patch).toHaveBeenCalled());
            const sent = payloadOf(patch.mock.calls[0]);
            expect(JSON.stringify(sent)).toContain("UTR1");
            expect(JSON.stringify(sent)).toContain("500");
        });

        it("rejects a payment without a positive amount before calling the API", async () => {
            const user = userEvent.setup();
            renderForm("/trades/42/edit", trade({ payments: [{ id: 1, amount: 0, mode: "BANK", date: "05-07-2026" }] }));
            await user.click(await screen.findByRole("button", { name: /Save Trade/ }));
            await waitFor(() => expect(toast.error).toHaveBeenCalled());
            expect(toastTexts(toast.error).join("\n")).toContain("Payment Amount");
            expect(patch).not.toHaveBeenCalled();
        });

        it("rejects a payment without a mode", async () => {
            const user = userEvent.setup();
            renderForm("/trades/42/edit", trade({ payments: [{ id: 1, amount: 10, mode: "", date: "05-07-2026" }] }));
            await user.click(await screen.findByRole("button", { name: /Save Trade/ }));
            await waitFor(() => expect(toast.error).toHaveBeenCalled());
            expect(toastTexts(toast.error).join("\n")).toContain("Payment Mode");
            expect(patch).not.toHaveBeenCalled();
        });
    });
});
