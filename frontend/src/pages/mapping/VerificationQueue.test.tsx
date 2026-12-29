import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, expect, it, vi } from "vitest";
import api from "@/api/axios";
import VerificationQueue from "./VerificationQueue";

vi.mock("@/api/axios", () => ({ default: { get: vi.fn(), post: vi.fn() } }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const base = { hsn_code: "09083110", sion: "E5", import_item_ids: [1, 2], license_numbers: ["L1"], conflicts: [], candidates: [], history: [], explanation: "" };
const high1 = { ...base, source_key: "k-high-1", description: "Food flavour orange", band: "HIGH", action: "BULK_REVIEW", confidence: 97, suggestion: { item_id: 175, name: "FOOD FLAVOUR" },
    explanation: "Exact normalised description", candidates: [{ item_id: 175, name: "FOOD FLAVOUR", score: 97, reasons: ["Approved alias"] }] };
const high2 = { ...base, source_key: "k-high-2", description: "Citric acid", band: "HIGH", action: "BULK_REVIEW", confidence: 96, suggestion: { item_id: 143, name: "ANTI OXIDANT" } };
const multi = { ...high1, source_key: "k-multi", description: "Milk and cheese", confidence: 95, segments: [{}, {}] };
const strong = { ...base, source_key: "k-strong", description: "Palm oil refined", band: "STRONG", action: "APPROVE_REQUIRED", confidence: 91, suggestion: { item_id: 155, name: "RBD PALMOLEIN OIL" } };
const conflict = { ...base, source_key: "k-conflict", description: "Sunflower oil", band: "CONFLICT", action: "REVIEW_CONFLICT", confidence: 99, suggestion: { item_id: 9, name: "SUNFLOWER OIL" }, conflicts: ["HSN chapter mismatch"] };
const unmatched = { ...base, source_key: "k-none", description: "Mystery item", band: "UNMATCHED", action: "MASTER_DATA_REVIEW", confidence: 0, suggestion: null };
const policy = { bulk_min: 95, review_min: 80, bands: [{ band: "HIGH", min: 95, max: 100 }, { band: "STRONG", min: 90, max: 94 }, { band: "REVIEW", min: 80, max: 89 }, { band: "UNCLASSIFIED", min: 0, max: 79 }] };

function setup(canApprove = true) {
    const suggestions = [high1, high2, multi, strong, conflict, unmatched];
    vi.mocked(api.get).mockResolvedValue({ data: { can_approve: canApprove, summary: { HIGH: 3, STRONG: 1, CONFLICT: 1, UNMATCHED: 1 }, band_policy: policy, suggestions } });
    vi.mocked(api.post).mockResolvedValue({ data: { recorded: [1] } });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><MemoryRouter><VerificationQueue /></MemoryRouter></QueryClientProvider>);
}

async function load() {
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("SION norm"), "e5");
    await user.click(screen.getByRole("button", { name: "Load suggestions" }));
    await screen.findByText("Food flavour orange");
    return user;
}

beforeEach(() => vi.clearAllMocks());

it("loads nothing until a SION is chosen", () => {
    setup();
    expect(screen.getByText("Choose a SION to load its suggestions")).toBeInTheDocument();
    expect(api.get).not.toHaveBeenCalled();
});

it("loads one SION, shows band + confidence + evidence, and pre-selects nothing", async () => {
    setup();
    const user = await load();
    expect(api.get).toHaveBeenCalledWith("item-pivot/matching/", expect.objectContaining({ params: { sion_norm: "E5", license_status: "active", min_balance: -1000000000 } }));
    expect(screen.getByText("HIGH · 97%")).toBeInTheDocument();
    expect(screen.getByText(/Bands: HIGH 95–100/)).toBeInTheDocument();
    for (const box of screen.getAllByRole("checkbox")) expect(box).not.toBeChecked();
    await user.click(screen.getAllByRole("button", { name: "Evidence" })[0]);
    expect(screen.getByRole("region", { name: "Evidence for Food flavour orange" })).toHaveTextContent("Approved alias");
});

it("filters the queue and keeps conflicts and unmapped rows away from approval", async () => {
    setup();
    const user = await load();
    expect(screen.queryByText("Sunflower oil")).not.toBeInTheDocument(); // default view = needs verification
    await user.click(screen.getByRole("button", { name: /^Conflicts/ }));
    expect(screen.getByText("HSN chapter mismatch")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Use suggestion" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /^Unmapped/ }));
    expect(screen.getByText("No suggestion")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Use suggestion" })).not.toBeInTheDocument();
});

it("Use suggestion asks for confirmation and sends the explicit Item Name id", async () => {
    setup();
    const user = await load();
    const row = screen.getByText("Palm oil refined").closest("li")!;
    await user.click(within(row).getByRole("button", { name: "Use suggestion" }));
    expect(api.post).not.toHaveBeenCalled();
    await user.click(await screen.findByRole("button", { name: "Approve" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("item-pivot/matching/decide/", {
        source_keys: ["k-strong"], decision: "APPROVED", item_ids: { "k-strong": 155 },
        filters: { sion_norm: "E5", license_status: "active", min_balance: -1000000000 },
    }));
});

it("bulk approves only HIGH-band, conflict-free, single-product rows", async () => {
    setup();
    const user = await load();
    expect(screen.getAllByRole("checkbox")).toHaveLength(2); // high-1, high-2 (not multi-product, strong, conflict, unmapped)
    await user.click(screen.getByRole("button", { name: /Select all bulk-eligible \(2\)/ }));
    await user.click(screen.getByRole("button", { name: "Approve selected (2)" }));
    await user.click(await screen.findByRole("button", { name: "Approve" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("item-pivot/matching/decide/", expect.objectContaining({
        source_keys: ["k-high-1", "k-high-2"], decision: "APPROVED", item_ids: { "k-high-1": 175, "k-high-2": 143 },
    })));
});

it("a reviewer without approval rights sees evidence but no actions", async () => {
    setup(false);
    await load();
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Use suggestion" })).not.toBeInTheDocument();
    expect(screen.getByText(/You can review but not approve/)).toBeInTheDocument();
});
