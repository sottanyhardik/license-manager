/**
 * C3 characterization: pins the licence overview's tab <-> URL contract (deep links,
 * legacy aliases, preserved query params) so the page can absorb the old balance modal's
 * role without breaking bookmarks or browser history.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import api from "@/api/axios";
import { AuthContext } from "@/context/AuthContext";
import LicenseOverviewPage from "./LicenseOverviewPage";

vi.mock("@/api/axios", () => ({ default: { get: vi.fn() } }));
vi.mock("@/utils/documentDownload", () => ({ openDocument: vi.fn(), openAuthedFile: vi.fn() }));
vi.mock("@/utils/pdfPreview", () => ({ openPdfPreview: vi.fn() }));
vi.mock("sonner", () => ({ toast: { error: vi.fn(), success: vi.fn() } }));
vi.mock("@/components/PageHeader", () => ({ default: ({ title }: { title: string }) => <header><h1>{title}</h1></header> }));
vi.mock("@/components/PermissionGate", () => ({ default: ({ children }: { children: React.ReactNode }) => <>{children}</> }));
// Each tab renders a marker carrying the isActive flag the page passes it (tabs fetch only when active).
const { marker } = vi.hoisted(() => ({
    marker: (name: string) => ({ default: ({ isActive }: { isActive?: boolean }) => <div data-testid={`tab-${name}`}>{String(isActive)}</div> }),
}));
vi.mock("./OverviewTab", () => marker("overview"));
vi.mock("./BoesTab", () => marker("boes"));
vi.mock("./AllotmentsTab", () => marker("allotments"));
vi.mock("./ItemsTab", () => marker("items"));
vi.mock("@/pages/LicenseLedgerDetail", () => ({ default: () => <div>ledger</div> }));
vi.mock("./InvoiceLedgerTab", () => marker("invoice-ledger"));
vi.mock("./ReplanStatus", () => ({ default: () => null }));
vi.mock("@/components/planning/PlanningEditor", () => marker("planning"));

const summary = {
    license_number: "5611004566", authorisation_number: null, file_number: null, license_date: null, license_expiry_date: null,
    importer: null, status: "Active" as const, purchase_status_id: null, purchase_status_code: null, purchase_status_label: null,
    port_code: null, port_name: null,
    summary: { total_boes: 0, total_allotments: 0, total_planned_cif: 0, total_cif: 0, total_debited_cif: 0, total_allotted_cif: 0, total_balance_cif: 0 },
};

function Where() {
    const location = useLocation();
    return <output data-testid="where">{location.pathname + location.search}</output>;
}

function renderAt(url: string) {
    vi.mocked(api.get).mockImplementation((path: string) =>
        path === "licenses/2260/overview-summary/" ? Promise.resolve({ data: summary }) : Promise.resolve({ data: {} }));
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(
        <QueryClientProvider client={queryClient}>
            <AuthContext.Provider value={{ hasRole: () => true, hasAnyRole: () => true } as never}>
                <MemoryRouter initialEntries={[url]}>
                    <Routes><Route path="/licenses/:id/overview" element={<><LicenseOverviewPage /><Where /></>} /></Routes>
                </MemoryRouter>
            </AuthContext.Provider>
        </QueryClientProvider>,
    );
}

const selectedTab = async () => {
    const tabs = await screen.findAllByRole("tab");
    return tabs.filter(t => t.getAttribute("aria-selected") === "true").map(t => t.textContent);
};

describe("LicenseOverviewPage tabs and URL", () => {
    beforeEach(() => vi.clearAllMocks());

    it("offers exactly these tabs, in this order", async () => {
        renderAt("/licenses/2260/overview");
        expect((await screen.findAllByRole("tab")).map(t => t.textContent)).toEqual(
            ["Overview", "BOEs & Allotments", "Planning", "Items", "Invoice Ledger", "Ledger"]);
    });

    it("opens on Overview when no tab is given", async () => {
        renderAt("/licenses/2260/overview");
        expect(await selectedTab()).toEqual(["Overview"]);
    });

    it.each([
        ["items", "Items"],
        ["invoice-ledger", "Invoice Ledger"],
        ["ledger", "Ledger"],
        ["planning", "Planning"],
        ["boes-allotments", "BOEs & Allotments"],
    ])("deep link ?tab=%s opens %s", async (tab, label) => {
        renderAt(`/licenses/2260/overview?tab=${tab}`);
        expect(await selectedTab()).toEqual([label]);
    });

    it.each([
        ["plan", "Planning"],
        ["boes", "BOEs & Allotments"],
        ["allotments", "BOEs & Allotments"],
    ])("legacy deep link ?tab=%s still lands on %s", async (tab, label) => {
        renderAt(`/licenses/2260/overview?tab=${tab}`);
        expect(await selectedTab()).toEqual([label]);
    });

    it("falls back to Overview for an unknown tab", async () => {
        renderAt("/licenses/2260/overview?tab=nope");
        expect(await selectedTab()).toEqual(["Overview"]);
    });

    it("writes the chosen tab to the URL, and removes the param again for Overview", async () => {
        const user = userEvent.setup();
        renderAt("/licenses/2260/overview");
        await user.click(await screen.findByRole("tab", { name: "Items" }));
        await waitFor(() => expect(screen.getByTestId("where").textContent).toBe("/licenses/2260/overview?tab=items"));
        await user.click(screen.getByRole("tab", { name: "Overview" }));
        await waitFor(() => expect(screen.getByTestId("where").textContent).toBe("/licenses/2260/overview"));
    });

    it("keeps other query parameters when switching tabs", async () => {
        const user = userEvent.setup();
        renderAt("/licenses/2260/overview?item=7");
        await user.click(await screen.findByRole("tab", { name: "Items" }));
        await waitFor(() => expect(screen.getByTestId("where").textContent).toBe("/licenses/2260/overview?item=7&tab=items"));
    });

    it("only the active tab is told it is active (tabs fetch lazily)", async () => {
        renderAt("/licenses/2260/overview?tab=items");
        expect(await screen.findByTestId("tab-items")).toHaveTextContent("true");
        expect(screen.queryByTestId("tab-invoice-ledger")?.textContent ?? "false").toBe("false");
    });
});
