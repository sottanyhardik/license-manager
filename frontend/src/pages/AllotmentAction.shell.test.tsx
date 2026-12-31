import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import api from "../api/axios";
import AllotmentAction from "./AllotmentAction";

// Characterization tests for everything on this screen EXCEPT the allocation
// maths (covered by AllotmentAction.test.tsx): header actions, copy, PDF
// download, transfer-letter button, allotted-item removal, progress status and
// initialization failure.  They pin current behaviour so the file can be split.

const navigate = vi.fn();

vi.mock("react-router-dom", () => ({
    useLocation: () => ({ state: null }),
    useNavigate: () => navigate,
    useParams: () => ({ id: "9722" }),
}));
vi.mock("../api/axios", () => ({ default: { get: vi.fn(), post: vi.fn(), delete: vi.fn() } }));
vi.mock("sonner", () => ({ toast: { error: vi.fn(), success: vi.fn(), warning: vi.fn() } }));
vi.mock("../hooks/useBackButton", () => ({ useBackButton: vi.fn() }));
vi.mock("../hooks/useMasterOptions", () => ({ usePurchaseStatusOptions: () => ({ options: [] }) }));
vi.mock("../components/HybridSelect", () => ({ default: () => null }));
vi.mock("../components/ConditionBadge", () => ({ default: () => null }));
vi.mock("../components/TransferLetterForm", () => ({ default: () => null }));
vi.mock("../components/planning/LicensePlanningPanel", () => ({ default: () => null }));
vi.mock("../utils/pdfPreview", () => ({ openPdfPreview: vi.fn() }));
vi.mock("./AllotmentFilters", () => ({ default: () => null }));

import { toast } from "sonner";

const mockedGet = vi.mocked(api.get);
const mockedPost = vi.mocked(api.post);
const mockedDelete = vi.mocked(api.delete);

const baseAllotment = {
    id: 9722,
    item_name: "BOPP",
    invoice: "INV-77",
    planning_target_item: 216,
    planning_target_item_name: "ALUMINIUM FOIL",
    unit_value_per_unit: "8.821",
    required_quantity: "500",
    required_value: "5000",
    alloted_quantity: "0",
    allotted_value: "0",
    balanced_quantity: "500",
    allotment_details: [] as Record<string, unknown>[],
};

const detail = (id: number, serial: string) => ({
    id,
    license_number: "0311054264",
    serial_number: serial,
    product_description: `Item ${serial}`,
    qty: "100.000",
    cif_fc: "882.10",
    license_date: "2024-01-01",
    license_expiry: "2026-01-01",
    ledger: true,
});

const initialization = {
    default_search_mode: "PLAN",
    default_allocation_basis: "PLAN",
    default_item: { id: 216, name: "ALUMINIUM FOIL" },
    planning_target_item: { id: 216, name: "ALUMINIUM FOIL" },
    sion: "E1",
    has_active_plan: true,
    plan_status: "ACTIVE",
    plan_message: null,
};

function mockApi(allotment: Record<string, unknown> = baseAllotment, init: () => Promise<unknown> = () => Promise.resolve({ data: initialization })) {
    mockedGet.mockImplementation((url: string) => {
        if (url === "masters/notification-numbers/") return Promise.resolve({ data: { results: [] } });
        if (url === "item-report/available-items/") return Promise.resolve({ data: [] });
        if (url === "item-report/planned-item-names/") return Promise.resolve({ data: [] });
        if (url === "allotments/9722/") return Promise.resolve({ data: allotment });
        if (url === "allotment-actions/9722/allocation-initialization/") return init() as never;
        if (url === "allotment-actions/9722/available-licenses/") return Promise.resolve({ data: { count: 0, available_items: [] } });
        return Promise.reject(new Error(`Unexpected GET ${url}`));
    });
}

function renderScreen() {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
    return render(<QueryClientProvider client={client}><AllotmentAction allotmentId={9722} onClose={vi.fn()} /></QueryClientProvider>);
}

describe("AllotmentAction page shell", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        sessionStorage.clear();
        mockApi();
    });

    it("shows the allotment item and invoice, and Edit / Back navigate to the matching routes", async () => {
        renderScreen();
        expect(await screen.findByText(/Invoice #INV-77/)).toBeInTheDocument();

        fireEvent.click(screen.getByTitle("Edit Allotment"));
        expect(navigate).toHaveBeenCalledWith("/allotments/9722/edit");
        expect(JSON.parse(sessionStorage.getItem("allotmentListFilters")!).returnTo).toBe("edit");

        fireEvent.click(screen.getByRole("button", { name: /^back$/i }));
        expect(navigate).toHaveBeenCalledWith("/allotments");
        expect(JSON.parse(sessionStorage.getItem("allotmentListFilters")!).returnTo).toBe("list");
    });

    it("copies the allotment only after confirmation and opens the copy for editing", async () => {
        mockedPost.mockResolvedValue({ data: { id: 55 } });
        renderScreen();
        fireEvent.click(await screen.findByTitle("Create a copy of this allotment"));
        expect(mockedPost).not.toHaveBeenCalled();

        const dialog = await screen.findByRole("alertdialog");
        fireEvent.click(within(dialog).getByRole("button", { name: "Copy" }));

        await waitFor(() => expect(mockedPost).toHaveBeenCalledWith("allotments/9722/copy/"));
        await waitFor(() => expect(navigate).toHaveBeenCalledWith("/allotments/55/edit"));
    });

    it("stays on the page and toasts the server message when copy fails", async () => {
        mockedPost.mockRejectedValue({ response: { data: { error: "Cannot copy closed allotment" } } });
        renderScreen();
        fireEvent.click(await screen.findByTitle("Create a copy of this allotment"));
        fireEvent.click(within(await screen.findByRole("alertdialog")).getByRole("button", { name: "Copy" }));

        await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Cannot copy closed allotment"));
        expect(navigate).not.toHaveBeenCalled();
    });

    it("does not copy when the confirmation is cancelled", async () => {
        renderScreen();
        fireEvent.click(await screen.findByTitle("Create a copy of this allotment"));
        fireEvent.click(within(await screen.findByRole("alertdialog")).getByRole("button", { name: /cancel/i }));
        await waitFor(() => expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument());
        expect(mockedPost).not.toHaveBeenCalled();
    });

    it("shows an alert when the PDF download fails", async () => {
        renderScreen();
        const pdf = await screen.findByTitle("Download Allotment PDF");
        mockedGet.mockImplementation((url: string) =>
            url === "allotment-actions/9722/generate-pdf/" ? Promise.reject(new Error("boom")) : Promise.resolve({ data: { count: 0, available_items: [] } }));
        fireEvent.click(pdf);
        await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Failed to download PDF"));
    });

    it("offers the Transfer Letter button only once something has been allotted", async () => {
        const { unmount } = renderScreen();
        await screen.findByTitle("Edit Allotment");
        expect(screen.queryByTitle("Generate Transfer Letter")).not.toBeInTheDocument();
        unmount();

        mockApi({ ...baseAllotment, alloted_quantity: "100", allotted_value: "882.1", allotment_details: [detail(41, "3")] });
        renderScreen();
        expect(await screen.findByTitle("Generate Transfer Letter")).toBeInTheDocument();
    });

    it("reports In Progress below 100% and Complete at 100%", async () => {
        const { unmount } = renderScreen();
        expect(await screen.findByText("In Progress")).toBeInTheDocument();
        expect(screen.getByText("0%")).toBeInTheDocument();
        unmount();

        mockApi({ ...baseAllotment, alloted_quantity: "500", allotted_value: "5000", balanced_quantity: "0" });
        renderScreen();
        expect(await screen.findByText("✓ Complete")).toBeInTheDocument();
        expect(screen.getByText("100%")).toBeInTheDocument();
    });
});

describe("AllotmentAction allotted-item removal", () => {
    const withTwo = { ...baseAllotment, alloted_quantity: "200", allotted_value: "1764.2", allotment_details: [detail(41, "3"), detail(42, "4")] };

    beforeEach(() => {
        vi.clearAllMocks();
        mockApi(withTwo);
    });

    it("asks first, then deletes exactly the chosen allocation and reports the server message", async () => {
        mockedDelete.mockResolvedValue({ data: { message: "Allocation removed" } });
        renderScreen();
        const removeButtons = await screen.findAllByRole("button", { name: "Remove this allocation" });
        expect(removeButtons).toHaveLength(2);

        fireEvent.click(removeButtons[1]);
        expect(mockedDelete).not.toHaveBeenCalled();
        fireEvent.click(within(await screen.findByRole("alertdialog")).getByRole("button", { name: "Remove" }));

        await waitFor(() => expect(mockedDelete).toHaveBeenCalledWith("allotment-actions/9722/delete-item/42/"));
        expect(mockedDelete).toHaveBeenCalledTimes(1);
        await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Allocation removed"));
    });

    it("does not delete when the confirmation is cancelled", async () => {
        renderScreen();
        fireEvent.click((await screen.findAllByRole("button", { name: "Remove this allocation" }))[0]);
        fireEvent.click(within(await screen.findByRole("alertdialog")).getByRole("button", { name: /cancel/i }));
        await waitFor(() => expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument());
        expect(mockedDelete).not.toHaveBeenCalled();
    });

    it("shows the server error when removal fails", async () => {
        mockedDelete.mockRejectedValue({ response: { data: { error: "Allocation already used in a transfer letter" } } });
        renderScreen();
        fireEvent.click((await screen.findAllByRole("button", { name: "Remove this allocation" }))[0]);
        fireEvent.click(within(await screen.findByRole("alertdialog")).getByRole("button", { name: "Remove" }));
        await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Allocation already used in a transfer letter"));
    });
});

describe("AllotmentAction initialization failure", () => {
    it("blocks licence selection with a retry, and recovers when the retry succeeds", async () => {
        vi.clearAllMocks();
        let attempts = 0;
        mockApi(baseAllotment, () => (++attempts === 1 ? Promise.reject(new Error("down")) : Promise.resolve({ data: initialization })));
        renderScreen();

        expect(await screen.findByText(/Unable to load allocation rules/)).toBeInTheDocument();
        expect(screen.queryByPlaceholderText("Qty")).not.toBeInTheDocument();

        fireEvent.click(screen.getByRole("button", { name: "Retry" }));
        await waitFor(() => expect(screen.queryByText(/Unable to load allocation rules/)).not.toBeInTheDocument());
        expect(attempts).toBe(2);
    });
});
