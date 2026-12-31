import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import api from "@/api/axios";
import { AuthContext } from "@/context/AuthContext";
import { toast } from "sonner";
import ItemsTab from "./ItemsTab";
import LicenseNotesSection from "./LicenseNotesSection";

// The edits moved here from the old LicenseBalanceModal; these pin the exact requests it made.

vi.mock("@/api/axios", () => ({ default: { get: vi.fn(), patch: vi.fn(), post: vi.fn() } }));
vi.mock("sonner", () => ({ toast: { error: vi.fn(), success: vi.fn(), info: vi.fn() } }));

const get = vi.mocked(api.get);
const patch = vi.mocked(api.patch);

beforeAll(() => {
    // Radix Select needs these in jsdom.
    Element.prototype.hasPointerCapture = () => false;
    Element.prototype.setPointerCapture = () => undefined;
    Element.prototype.releasePointerCapture = () => undefined;
    Element.prototype.scrollIntoView = () => undefined;
});

const licenseRecord = () => ({
    id: 5,
    condition_sheet: "Existing sheet",
    balance_report_notes: "",
    get_norm_class: "E1",
    export_license: [],
    import_license: [
        { id: 11, items: [1, 2], items_detail: [{ id: 1, name: "BOPP" }, { id: 2, name: "FOIL" }], condition_type: "5%" },
    ],
});

const overviewItems = {
    rows: [{
        id: 11, description: "Plastic film", hs_code: "3920", unit: "KGS",
        total_qty: 100, total_cif: 1000, debited_qty: 0, debited_cif: 0, allotted_qty: 0, allotted_cif: 0,
        balance_qty: 100, balance_cif: 1000,
    }],
};

function mockGets() {
    get.mockImplementation((url: string) => {
        if (url === "licenses/5/") return Promise.resolve({ data: licenseRecord() });
        if (url === "licenses/5/overview-items/") return Promise.resolve({ data: overviewItems });
        if (url === "masters/item-names/") return Promise.resolve({ data: { results: [{ id: 3, name: "CHEESE" }] } });
        return Promise.reject(new Error(`Unexpected GET ${url}`));
    });
}

function renderWith(ui: ReactNode, roles: string[]) {
    const auth = {
        user: { id: 1, username: "u", is_superuser: false, roles },
        loading: false, loginSuccess: vi.fn(), logout: vi.fn(),
        hasRole: (r: string) => roles.includes(r),
        hasAnyRole: (rs: string[]) => rs.some((r) => roles.includes(r)),
        isSuperAdmin: () => false, canManageUsers: () => false,
    };
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(
        <QueryClientProvider client={client}>
            <AuthContext.Provider value={auth as never}>{ui}</AuthContext.Provider>
        </QueryClientProvider>,
    );
}

const MANAGER = ["LICENSE_MANAGER"];

describe("Condition sheet and notes", () => {
    beforeEach(() => { vi.clearAllMocks(); mockGets(); });

    it("saves the condition sheet with PATCH licenses/<id>/ { condition_sheet }", async () => {
        patch.mockResolvedValue({ data: {} });
        renderWith(<LicenseNotesSection licenseId={5} isActive />, MANAGER);

        fireEvent.click(await screen.findByRole("button", { name: "Edit Condition Sheet" }));
        fireEvent.change(screen.getByLabelText("Condition Sheet"), { target: { value: "New sheet" } });
        fireEvent.click(screen.getByRole("button", { name: "Save" }));

        await waitFor(() => expect(patch).toHaveBeenCalledWith("licenses/5/", { condition_sheet: "New sheet" }));
        expect(toast.success).toHaveBeenCalledWith("Condition Sheet saved successfully");
        expect(await screen.findByText("New sheet")).toBeInTheDocument();
    });

    it("saves notes with { balance_report_notes } and keeps the editor open when the save fails", async () => {
        patch.mockRejectedValue(new Error("no"));
        renderWith(<LicenseNotesSection licenseId={5} isActive />, MANAGER);

        fireEvent.click(await screen.findByRole("button", { name: "Edit Notes" }));
        fireEvent.change(screen.getByLabelText("Notes"), { target: { value: "check duty" } });
        fireEvent.click(screen.getByRole("button", { name: "Save" }));

        await waitFor(() => expect(patch).toHaveBeenCalledWith("licenses/5/", { balance_report_notes: "check duty" }));
        await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Failed to save Notes"));
        expect(screen.getByLabelText("Notes")).toHaveValue("check duty");
    });

    it("shows the text read-only, with no edit button, to a user without LICENSE_MANAGER", async () => {
        renderWith(<LicenseNotesSection licenseId={5} isActive />, ["LICENSE_VIEWER"]);
        expect(await screen.findByText("Existing sheet")).toBeInTheDocument();
        expect(screen.queryByRole("button", { name: /^Edit / })).not.toBeInTheDocument();
    });
});

describe("Items tab: item names and marking", () => {
    beforeEach(() => { vi.clearAllMocks(); mockGets(); });

    it("shows each item's names and marking next to its balance row", async () => {
        renderWith(<ItemsTab licenseId={5} isActive />, MANAGER);
        expect(await screen.findByText("Plastic film")).toBeInTheDocument();
        expect(await screen.findByText("BOPP")).toBeInTheDocument();
        expect(screen.getByText("FOIL")).toBeInTheDocument();
        expect(screen.getByRole("combobox", { name: "License marking for item 11" })).toHaveTextContent("5%");
    });

    it("removes a tag with PATCH license-items/<id>/ { items: [remaining ids] }", async () => {
        patch.mockResolvedValue({ data: {} });
        renderWith(<ItemsTab licenseId={5} isActive />, MANAGER);

        fireEvent.click(await screen.findByRole("button", { name: "Remove BOPP" }));

        await waitFor(() => expect(patch).toHaveBeenCalledWith("license-items/11/", { items: [2] }));
        await waitFor(() => expect(screen.queryByText("BOPP")).not.toBeInTheDocument());
    });

    it("puts the tag back and shows the server message when removal fails", async () => {
        patch.mockRejectedValue({ response: { data: { detail: "Not allowed" } } });
        renderWith(<ItemsTab licenseId={5} isActive />, MANAGER);

        fireEvent.click(await screen.findByRole("button", { name: "Remove BOPP" }));

        await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Not allowed"));
        expect(await screen.findByText("BOPP")).toBeInTheDocument();
    });

    it("adds a tag from the picker, filtered by the licence's norm class", async () => {
        patch.mockResolvedValue({ data: {} });
        const user = userEvent.setup();
        renderWith(<ItemsTab licenseId={5} isActive />, MANAGER);

        await user.click(await screen.findByRole("button", { name: "Add item name" }));
        await user.keyboard("{ArrowDown}");
        await user.click(await screen.findByText("CHEESE"));

        await waitFor(() => expect(patch).toHaveBeenCalledWith("license-items/11/", { items: [1, 2, 3] }));
        expect(get).toHaveBeenCalledWith("masters/item-names/", { params: expect.objectContaining({ norm_class: "E1" }) });
    });

    it("changes the marking with PATCH { condition_type } and reverts it if that fails", async () => {
        patch.mockRejectedValue({ response: { data: { condition_type: ["Invalid marking"] } } });
        const user = userEvent.setup();
        renderWith(<ItemsTab licenseId={5} isActive />, MANAGER);

        await user.click(await screen.findByRole("combobox", { name: "License marking for item 11" }));
        await user.click(await screen.findByRole("option", { name: "AU" }));

        await waitFor(() => expect(patch).toHaveBeenCalledWith("license-items/11/", { condition_type: "AU" }));
        await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Invalid marking"));
        await waitFor(() => expect(screen.getByRole("combobox", { name: "License marking for item 11" })).toHaveTextContent("5%"));
    });

    it("clears the marking by sending an empty string for None", async () => {
        patch.mockResolvedValue({ data: {} });
        const user = userEvent.setup();
        renderWith(<ItemsTab licenseId={5} isActive />, MANAGER);

        await user.click(await screen.findByRole("combobox", { name: "License marking for item 11" }));
        await user.click(await screen.findByRole("option", { name: "None" }));

        await waitFor(() => expect(patch).toHaveBeenCalledWith("license-items/11/", { condition_type: "" }));
    });

    it("is read-only for a user without LICENSE_MANAGER", async () => {
        renderWith(<ItemsTab licenseId={5} isActive />, ["LICENSE_VIEWER"]);
        expect(await screen.findByText("BOPP")).toBeInTheDocument();
        expect(screen.queryByRole("button", { name: "Remove BOPP" })).not.toBeInTheDocument();
        expect(screen.queryByRole("button", { name: "Add item name" })).not.toBeInTheDocument();
        expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
        expect(screen.getByText("5%")).toBeInTheDocument();
    });
});

describe("Items tab: usage drill-down and export items", () => {
    const usage = {
        boes: [{ id: 1, bill_of_entry_number: "BOE-100", date: "2025-01-02", port: "INNSA", company: "Acme", quantity: "10", cif_fc: "100.5", cif_inr: "8000" }],
        allotments: [{ id: 2, company: "Beta Co", quantity: "5", cif_fc: "50", cif_inr: "4000" }],
    };

    beforeEach(() => {
        vi.clearAllMocks();
        const record = { ...licenseRecord(), balance_cif: "900", export_license: [{ id: 7, description: "Plastic goods", cif_fc: "1000", fob_fc: "950" }] };
        get.mockImplementation((url: string, config?: any) => {
            if (url === "licenses/5/") return Promise.resolve({ data: record });
            if (url === "licenses/5/overview-items/") return Promise.resolve({ data: overviewItems });
            if (url === "licenses/5/item-usage/") return Promise.resolve({ data: config?.params?.type === "export" ? { boes: [], allotments: [] } : usage });
            return Promise.reject(new Error(`Unexpected GET ${url}`));
        });
    });

    it("opens the BOEs and allotments that used an import item, asking for item_id and type=import", async () => {
        renderWith(<ItemsTab licenseId={5} isActive />, MANAGER);
        fireEvent.click(await screen.findByRole("button", { name: "Usage of Plastic film" }));

        expect(await screen.findByText("BOE-100")).toBeInTheDocument();
        expect(screen.getByText("Beta Co")).toBeInTheDocument();
        expect(get).toHaveBeenCalledWith("licenses/5/item-usage/", { params: { item_id: 11, type: "import" } });
        expect(screen.getByRole("button", { name: "Usage of Plastic film" })).toHaveAttribute("aria-expanded", "true");

        fireEvent.click(screen.getByRole("button", { name: "Usage of Plastic film" }));
        expect(screen.queryByText("BOE-100")).not.toBeInTheDocument();
    });

    it("says so when an item has no usage", async () => {
        renderWith(<ItemsTab licenseId={5} isActive />, MANAGER);
        fireEvent.click(await screen.findByRole("button", { name: "Usage of Plastic goods" }));
        expect(await screen.findByText("No BOE usage found")).toBeInTheDocument();
        expect(screen.getByText("No allotment usage found")).toBeInTheDocument();
        expect(get).toHaveBeenCalledWith("licenses/5/item-usage/", { params: { item_id: 7, type: "export" } });
    });

    it("lists the export items with total and balance CIF", async () => {
        renderWith(<ItemsTab licenseId={5} isActive />, ["LICENSE_VIEWER"]);
        expect(await screen.findByText("Plastic goods")).toBeInTheDocument();
        expect(screen.getByText("1000.00")).toBeInTheDocument();
        expect(screen.getByText("900.00")).toBeInTheDocument();
    });
});

describe("Overview header: exporter and latest transfer", () => {
    it("shows the exporter and latest transfer from the licence record", async () => {
        const { default: OverviewTab } = await import("./OverviewTab");
        get.mockImplementation((url: string) => {
            if (url === "licenses/5/") return Promise.resolve({ data: { ...licenseRecord(), exporter_name: "Sun Exports", latest_transfer: "To Acme on 2025-02-01" } });
            if (url === "licenses/5/overview-summary/") return Promise.resolve({ data: { license_number: "LIC-5", status: "Active", summary: { total_boes: 0, total_allotments: 0, total_planned_cif: 0, total_cif: 0, total_debited_cif: 0, total_allotted_cif: 0, total_balance_cif: 0 } } });
            return Promise.reject(new Error(`skip ${url}`));
        });
        renderWith(<OverviewTab licenseId={5} isActive showHiddenBoe={false} onShowHiddenBoeChange={vi.fn()} />, ["LICENSE_VIEWER"]);
        expect(await screen.findByText("Sun Exports")).toBeInTheDocument();
        expect(screen.getByText("To Acme on 2025-02-01")).toBeInTheDocument();
    });
});
