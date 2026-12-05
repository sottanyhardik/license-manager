import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/axios", () => ({
    default: {
        get: vi.fn(),
        post: vi.fn(),
    },
}));

vi.mock("sonner", () => ({
    toast: {
        error: vi.fn(),
        success: vi.fn(),
        info: vi.fn(),
        warning: vi.fn(),
        loading: vi.fn(() => "toast-id"),
    },
}));

import api from "@/api/axios";
import ReconciliationPanel from "./ReconciliationPanel";

// Only the summary card query + the default ("Missing BOE") tab's query fire
// on mount — the other 7 tabs are lazy (Radix `Tabs.Content` doesn't mount
// inactive panels), so this smoke test only needs to stub those two plus the
// always-visible audit log section.
function mockGet(url: string) {
    if (url === "reconciliation/summary/") {
        return Promise.resolve({
            data: {
                total_boe: 10,
                total_import_invoices: 8,
                matched: 5,
                unmatched_boe: 2,
                unmatched_invoice: 1,
                duplicate_debits: 0,
                duplicate_sources: 1,
                missing_direct_sale_source: 1,
                stale_cached_balances: 1,
                cif_difference: 0,
            },
        });
    }
    if (url === "reconciliation/missing-boe/") {
        return Promise.resolve({
            data: {
                results: [
                    {
                        trade_id: 1,
                        invoice_number: "INV-1",
                        company_name: "Acme Exports",
                        invoice_date: "01-01-2026",
                        cif_fc: 1000,
                        qty_kg: 50,
                        licence_number: "LIC-001",
                        sr_number_id: 5,
                    },
                ],
                count: 1,
            },
        });
    }
    if (url === "reconciliation/duplicate-sources/") {
        return Promise.resolve({
            data: {
                results: [
                    {
                        exception_type: "DUPLICATE_SOURCE",
                        duplicate_type: "DUPLICATE_TRADE_SOURCE_REFERENCE",
                        source_reference: "SALE:SRC-DUP-001",
                        source_ids: [41, 42],
                        canonical_source_id: 41,
                        status: "REVIEW_REQUIRED",
                        reason: "Multiple trade records carry the same authoritative source document reference.",
                        recommended_action: "Review the duplicate trade source group and keep one canonical consumption record.",
                        evidence: { source_document_number: "SRC-DUP-001", direction: "SALE" },
                    },
                ],
                count: 1,
            },
        });
    }
    if (url === "reconciliation/missing-direct-sale-source/") {
        return Promise.resolve({
            data: {
                results: [
                    {
                        exception_type: "MISSING_DIRECT_SALE_SOURCE",
                        id: "missing-direct-sale-source:31",
                        import_item_id: 31,
                        license_id: 12,
                        license_number: "LIC-DS-001",
                        sr_number_label: "1",
                        quantity_unit: "KGS",
                        canonical_item_name: "WPC 80",
                        hsn: "035022000",
                        stored_available_quantity: "999999999999999999999.001",
                        canonical_available_quantity: "1000000000000000000000.002",
                        stored_available_cif: "900.00",
                        canonical_available_cif: "1000.00",
                        direct_sale_source_status: "INCOMPLETE",
                        reason: "Stored availability differs from canonical recalculation but no traceable direct-sale source rows exist.",
                        recommended_action: "Link or import the authoritative direct-sale source.",
                        warnings: ["MISSING_DIRECT_SALE_SOURCE", "STORED_AVAILABLE_QUANTITY_MISMATCH"],
                        source_transaction_refs: { direct_sale_lines: [], direct_sale_trades: [], legacy_trade_ids: ["T-44"] },
                    },
                    {
                        exception_type: "MISSING_DIRECT_SALE_SOURCE",
                        import_item_id: 32,
                        license_id: null,
                        license_number: "LIC-DS-002",
                        sr_number_label: "2",
                        quantity_unit: "PCS",
                        canonical_item_name: "Verified zero sample",
                        hsn: "000123",
                        stored_available_quantity: "10.125",
                        canonical_available_quantity: null,
                        stored_available_cif: "100.25",
                        canonical_available_cif: null,
                        direct_sale_source_status: "VERIFIED_ZERO",
                        reason: "No direct-sale consumption exists.",
                        recommended_action: "No source action required.",
                        warnings: [],
                        source_transaction_refs: {},
                    },
                ],
                count: 2,
            },
        });
    }

    if (url === "reconciliation/stale-cached-balances/") {
        return Promise.resolve({
            data: {
                results: [
                    {
                        exception_type: "STALE_CACHED_BALANCE",
                        import_item_id: 51,
                        license_id: 21,
                        license_number: "LIC-ST-001",
                        sr_number_label: "3",
                        canonical_item_name: "Whey Protein",
                        hsn: "04041000",
                        original_quantity: "100.000",
                        verified_debited_quantity: "10.000",
                        outstanding_allotted_quantity: "5.000",
                        verified_direct_sale_quantity: "2.000",
                        planned_not_committed_quantity: "1.000",
                        unlinked_or_unresolved_quantity: "0.000",
                        stored_available_quantity: "90.000",
                        canonical_available_quantity: "83.000",
                        source_completeness: "VERIFIED_SOURCE_ROWS",
                        formula: "max(0, qty - debited_qty - outstanding_allotted_qty - direct_sale_qty)",
                        discrepancies: { stored_available_quantity: { stored: "90.000", canonical: "83.000", difference: "-7.000" } },
                        warnings: ["STORED_AVAILABLE_QUANTITY_MISMATCH"],
                        recommended_action: "Run dry-run reconciliation, verify source completeness, then apply audited recalculation if the canonical snapshot is accepted.",
                    },
                ],
                count: 1,
            },
        });
    }
    if (url === "reconciliation/audit-log/") {
        return Promise.resolve({ data: [] });
    }
    return Promise.resolve({ data: [] });
}

function renderPanel() {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(
        <QueryClientProvider client={queryClient}>
            <MemoryRouter initialEntries={["/reconciliation"]}>
                <ReconciliationPanel />
            </MemoryRouter>
        </QueryClientProvider>,
    );
}

describe("ReconciliationPanel smoke", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        (api.get as ReturnType<typeof vi.fn>).mockImplementation(mockGet);
    });

    it("mounts, loads the summary cards and the default tab without crashing", async () => {
        renderPanel();

        expect(await screen.findByText("BOE / Invoice Reconciliation")).toBeInTheDocument();
        expect(await screen.findByText("Total BOE")).toBeInTheDocument();

        await waitFor(() => {
            expect(screen.getByText("INV-1")).toBeInTheDocument();
        });

        expect(screen.getByText("Missing BOE")).toBeInTheDocument();
        expect(screen.getByText("Duplicate BOEs (Merge)")).toBeInTheDocument();
        expect(screen.getByText("Recalculate Licence Balance")).toBeInTheDocument();
    });

    it("shows and loads the duplicate-source queue without fake correction actions", async () => {
        renderPanel();

        const tab = await screen.findByRole("tab", { name: "Duplicate Sources" });
        expect(tab).toBeInTheDocument();
        const cards = screen.getAllByText("Duplicate Sources");
        expect(cards.length).toBeGreaterThanOrEqual(2);
        await userEvent.click(tab);

        expect(await screen.findByText("DUPLICATE_TRADE_SOURCE_REFERENCE")).toBeInTheDocument();
        expect(screen.getByText("SALE:SRC-DUP-001")).toBeInTheDocument();
        expect(screen.getByText("41, 42")).toBeInTheDocument();
        expect(screen.getByText("41")).toBeInTheDocument();
        expect(screen.getByText("REVIEW_REQUIRED")).toBeInTheDocument();
        expect(screen.getByText(/Multiple trade records carry/)).toBeInTheDocument();
        expect(screen.getByText(/Review the duplicate trade source group/)).toBeInTheDocument();
        expect(screen.getByText(/source_document_number/)).toBeInTheDocument();
        const table = screen.getByRole("region", { name: "Data table" });
        expect(within(table).queryByText(/Resolve|Delete|Keep Canonical/)).not.toBeInTheDocument();
    });

    it("shows and loads the missing direct-sale source queue without fake resolution actions", async () => {
        renderPanel();

        const tab = await screen.findByRole("tab", { name: "Missing Direct-Sale Source" });
        expect(tab).toBeInTheDocument();
        const cards = screen.getAllByText("Missing Direct-Sale Source");
        expect(cards.length).toBeGreaterThanOrEqual(2);
        const missingSourceCard = cards[0].closest(".app-stat-card");
        expect(missingSourceCard).not.toBeNull();
        await waitFor(() => {
            expect(within(missingSourceCard as HTMLElement).getByText("1")).toBeInTheDocument();
        });

        await userEvent.click(tab);

        expect(await screen.findByText("LIC-DS-001")).toBeInTheDocument();
        expect(screen.getByText("WPC 80")).toBeInTheDocument();
        expect(screen.getByText("035022000")).toBeInTheDocument();
        expect(screen.getByText("Source incomplete")).toBeInTheDocument();
        expect(screen.getByText("999999999999999999999.001")).toBeInTheDocument();
        expect(screen.getByText("1000000000000000000000.002")).toBeInTheDocument();
        expect(screen.getByText("1.001")).toBeInTheDocument();
        expect(screen.getByText(/Stored availability differs/)).toBeInTheDocument();
        expect(screen.getByText(/Link or import/)).toBeInTheDocument();
        expect(screen.getByText("MISSING_DIRECT_SALE_SOURCE, STORED_AVAILABLE_QUANTITY_MISMATCH")).toBeInTheDocument();
        expect(screen.getByRole("link", { name: "LIC-DS-001" })).toHaveAttribute("href", "/licenses/12/overview");
        expect(screen.getByRole("link", { name: "SR 1" })).toHaveAttribute("href", "/licenses/12/overview?tab=items");
        expect(screen.getByText("Verified zero")).toBeInTheDocument();
        expect(screen.getByText("000123")).toBeInTheDocument();
        expect(screen.getAllByText("—")).not.toHaveLength(0);
        expect(screen.queryByText(/Resolved|Resolve|Ignore|Mark Pending/)).not.toBeInTheDocument();
    });

    it("expands missing direct-sale rows with traceable source references and no broken links", async () => {
        renderPanel();
        await userEvent.click(await screen.findByRole("tab", { name: "Missing Direct-Sale Source" }));

        await userEvent.click(await screen.findByRole("button", { name: "Show direct-sale source details for LIC-DS-001 SR 1" }));

        const details = await screen.findByRole("region", { name: "Direct-sale source details for LIC-DS-001 SR 1" });
        expect(within(details).getByText("legacy_trade_ids")).toBeInTheDocument();
        expect(within(details).getByText("T-44")).toBeInTheDocument();
        expect(within(details).getByText(/Stored availability differs/)).toBeInTheDocument();

        expect(screen.queryByRole("link", { name: "LIC-DS-002" })).not.toBeInTheDocument();
        expect(screen.queryByRole("link", { name: "SR 2" })).not.toBeInTheDocument();
    });

    it("fails safely and retries when the missing direct-sale response is malformed", async () => {
        (api.get as ReturnType<typeof vi.fn>).mockImplementation((url: string) => {
            if (url === "reconciliation/duplicate-sources/") {
        return Promise.resolve({
            data: {
                results: [
                    {
                        exception_type: "DUPLICATE_SOURCE",
                        duplicate_type: "DUPLICATE_TRADE_SOURCE_REFERENCE",
                        source_reference: "SALE:SRC-DUP-001",
                        source_ids: [41, 42],
                        canonical_source_id: 41,
                        status: "REVIEW_REQUIRED",
                        reason: "Multiple trade records carry the same authoritative source document reference.",
                        recommended_action: "Review the duplicate trade source group and keep one canonical consumption record.",
                        evidence: { source_document_number: "SRC-DUP-001", direction: "SALE" },
                    },
                ],
                count: 1,
            },
        });
    }
    if (url === "reconciliation/missing-direct-sale-source/") {
                return Promise.resolve({ data: { results: [{ import_item_id: 31, license_number: "LIC-BAD" }], count: 1 } });
            }
            return mockGet(url);
        });

        renderPanel();
        await userEvent.click(await screen.findByRole("tab", { name: "Missing Direct-Sale Source" }));

        expect(await screen.findByText("Missing direct-sale source response could not be displayed safely.")).toBeInTheDocument();

        (api.get as ReturnType<typeof vi.fn>).mockImplementation(mockGet);
        await userEvent.click(screen.getByRole("button", { name: "Retry missing direct-sale source queue" }));

        expect(await screen.findByText("LIC-DS-001")).toBeInTheDocument();
    });

    it("fails safely when the missing direct-sale response has no results array", async () => {
        (api.get as ReturnType<typeof vi.fn>).mockImplementation((url: string) => {
            if (url === "reconciliation/duplicate-sources/") {
        return Promise.resolve({
            data: {
                results: [
                    {
                        exception_type: "DUPLICATE_SOURCE",
                        duplicate_type: "DUPLICATE_TRADE_SOURCE_REFERENCE",
                        source_reference: "SALE:SRC-DUP-001",
                        source_ids: [41, 42],
                        canonical_source_id: 41,
                        status: "REVIEW_REQUIRED",
                        reason: "Multiple trade records carry the same authoritative source document reference.",
                        recommended_action: "Review the duplicate trade source group and keep one canonical consumption record.",
                        evidence: { source_document_number: "SRC-DUP-001", direction: "SALE" },
                    },
                ],
                count: 1,
            },
        });
    }
    if (url === "reconciliation/missing-direct-sale-source/") {
                return Promise.resolve({ data: { count: 1 } });
            }
            return mockGet(url);
        });

        renderPanel();
        await userEvent.click(await screen.findByRole("tab", { name: "Missing Direct-Sale Source" }));

        expect(await screen.findByText("Missing direct-sale source response could not be displayed safely.")).toBeInTheDocument();
        expect(screen.queryByText("No missing direct-sale source exceptions found")).not.toBeInTheDocument();
    });

    it("shows an error when the missing direct-sale source queue is unauthorized", async () => {
        (api.get as ReturnType<typeof vi.fn>).mockImplementation((url: string) => {
            if (url === "reconciliation/duplicate-sources/") {
        return Promise.resolve({
            data: {
                results: [
                    {
                        exception_type: "DUPLICATE_SOURCE",
                        duplicate_type: "DUPLICATE_TRADE_SOURCE_REFERENCE",
                        source_reference: "SALE:SRC-DUP-001",
                        source_ids: [41, 42],
                        canonical_source_id: 41,
                        status: "REVIEW_REQUIRED",
                        reason: "Multiple trade records carry the same authoritative source document reference.",
                        recommended_action: "Review the duplicate trade source group and keep one canonical consumption record.",
                        evidence: { source_document_number: "SRC-DUP-001", direction: "SALE" },
                    },
                ],
                count: 1,
            },
        });
    }
    if (url === "reconciliation/missing-direct-sale-source/") {
                return Promise.reject({ response: { status: 403, data: { detail: "You do not have permission to perform this action." } } });
            }
            return mockGet(url);
        });

        renderPanel();
        const tab = await screen.findByRole("tab", { name: "Missing Direct-Sale Source" });
        await userEvent.click(tab);

        expect(await screen.findByText("You do not have permission to perform this action.")).toBeInTheDocument();
        expect(screen.queryByText("LIC-DS-001")).not.toBeInTheDocument();
    });

    it("shows stale cached balances and uses the audited dry-run endpoint", async () => {
        (api.post as ReturnType<typeof vi.fn>).mockResolvedValue({
            data: {
                dry_run: true,
                import_item_id: 51,
                before: { available_quantity: "90.000" },
                after: { available_quantity: "83.000" },
                warnings: ["DIRECT_SALE_SOURCE_VERIFIED"],
                discrepancies: { stored_available_quantity: { stored: "90.000", canonical: "83.000", difference: "-7.000" } },
            },
        });

        renderPanel();

        const tab = await screen.findByRole("tab", { name: "Stale Cached Balances" });
        expect(tab).toBeInTheDocument();
        const cards = screen.getAllByText("Stale Cached Balances");
        expect(cards.length).toBeGreaterThanOrEqual(2);
        await userEvent.click(tab);

        expect(await screen.findByText("LIC-ST-001")).toBeInTheDocument();
        expect(screen.getByText("Whey Protein")).toBeInTheDocument();
        expect(screen.getByText("04041000")).toBeInTheDocument();
        expect(screen.getByText("100.000")).toBeInTheDocument();
        expect(screen.getByText("10.000")).toBeInTheDocument();
        expect(screen.getByText("5.000")).toBeInTheDocument();
        expect(screen.getByText("2.000")).toBeInTheDocument();
        expect(screen.getByText("90.000")).toBeInTheDocument();
        expect(screen.getByText("83.000")).toBeInTheDocument();
        expect(screen.getByText("-7.000")).toBeInTheDocument();
        expect(screen.getByText("Verified source rows")).toBeInTheDocument();
        expect(screen.getByText(/STORED_AVAILABLE_QUANTITY_MISMATCH/)).toBeInTheDocument();

        await userEvent.click(screen.getByRole("button", { name: "Dry run cached balance reconciliation for LIC-ST-001 SR 3" }));

        expect(api.post).toHaveBeenCalledWith("reconciliation/reconcile-cached-balance/", { import_item_id: 51, dry_run: true });
        const evidence = await screen.findByRole("region", { name: "Cached balance dry-run evidence" });
        expect(within(evidence).getByText("Dry-run evidence")).toBeInTheDocument();
        expect(within(evidence).getByText(/available_quantity: 90.000/)).toBeInTheDocument();
        expect(within(evidence).getByText(/available_quantity: 83.000/)).toBeInTheDocument();
        expect(within(evidence).getByText(/DIRECT_SALE_SOURCE_VERIFIED/)).toBeInTheDocument();
    });

    it("fails safely when the stale cached balances response is malformed", async () => {
        (api.get as ReturnType<typeof vi.fn>).mockImplementation((url: string) => {
            if (url === "reconciliation/stale-cached-balances/") {
                return Promise.resolve({ data: { count: 1 } });
            }
            return mockGet(url);
        });

        renderPanel();
        await userEvent.click(await screen.findByRole("tab", { name: "Stale Cached Balances" }));

        expect(await screen.findByText("Stale cached balances response could not be displayed safely.")).toBeInTheDocument();
        expect(screen.queryByText("No stale cached balance exceptions found")).not.toBeInTheDocument();
    });

});
