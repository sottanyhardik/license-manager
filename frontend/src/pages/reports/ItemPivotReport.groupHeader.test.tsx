import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import api from "../../api/axios";
import ItemPivotReport from "./ItemPivotReport";

vi.mock("react-router-dom", async (importOriginal) => ({
    ...(await importOriginal<typeof import("react-router-dom")>()),
    useNavigate: () => vi.fn(),
    useSearchParams: () => [new URLSearchParams(""), vi.fn()],
}));
vi.mock("../../api/axios", () => ({ default: { get: vi.fn() } }));
vi.mock("sonner", () => ({ toast: { dismiss: vi.fn(), error: vi.fn(), info: vi.fn(), success: vi.fn() } }));

const GROUP = "CHEESE CREAM BUTTER GROUP";
const item = (name: string, planning_group_name?: string | null) =>
    ({ key: name, name, product_category: name, planning_group_name });

function payload(itemGroups: ReturnType<typeof item>[]) {
    const totals = { items: {}, total_cif: "10", debited_cif: "0", allotted_cif: "0", planned_cif: "0", balance_cif: "10" };
    return {
        items: [{ id: 1, name: "X", has_restriction: false }],
        groups: [{
            notification_number: "NOTIF-1", purchase_status: { id: 1, name: "Global Exim" }, license_count: 1,
            licenses: [{ license_id: 1, license_number: "LIC-1", expiry_date: "2027-06-03", ...totals }],
            item_groups: itemGroups, totals, item_summary: [], item_summary_totals: {},
        }],
        grand_total: { license_count: 1, item_summary: [], item_summary_totals: {} },
    };
}

async function renderPivot(itemGroups: ReturnType<typeof item>[]) {
    vi.mocked(api.get).mockImplementation((url: string) => {
        if (url.startsWith("item-pivot/available-norms/")) return Promise.resolve({ data: [{ norm_class: "E1", description: "t" }] });
        if (url.startsWith("masters/")) return Promise.resolve({ data: { results: [] } });
        if (url.startsWith("reports/item-pivot/")) return Promise.resolve({ data: payload(itemGroups) });
        return Promise.resolve({ data: {} });
    });
    render(<MemoryRouter><ItemPivotReport /></MemoryRouter>);
    fireEvent.click((await screen.findAllByRole("button", { name: /E1/ }))[0]);
    fireEvent.click(await screen.findByRole("button", { name: "Notification NOTIF-1 · Global Exim (1)" }));
    await screen.findByText("LIC-1");
}

describe("ItemPivotReport planning group header", () => {
    beforeEach(() => vi.clearAllMocks());

    it("spans one group header over the unchanged item columns", async () => {
        await renderPivot([item("CHEESE", GROUP), item("CREAM", GROUP), item("BUTTER", GROUP)]);
        const headers = screen.getAllByText(GROUP);
        expect(headers).toHaveLength(1);
        const span = Number(headers[0].getAttribute("colspan"));
        expect(span).toBeGreaterThan(0);
        for (const name of ["CHEESE", "CREAM", "BUTTER"]) {
            expect(screen.getByText(name).getAttribute("colspan")).not.toBeNull();
        }
        const itemSpans = ["CHEESE", "CREAM", "BUTTER"].map((n) => Number(screen.getByText(n).getAttribute("colspan")));
        expect(span).toBe(itemSpans.reduce((a, b) => a + b, 0));
    });

    it("renders no group header when no column has a group (or the key is absent)", async () => {
        await renderPivot([item("CHEESE", null), item("CREAM")]);
        expect(screen.queryByTestId("planning-group-header-row")).not.toBeInTheDocument();
        expect(screen.getByText("CHEESE")).toBeInTheDocument();
    });
});
