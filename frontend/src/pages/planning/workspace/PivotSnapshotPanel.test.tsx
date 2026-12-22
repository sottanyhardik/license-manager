import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { PivotSnapshotPanel } from "./PivotSnapshotPanel";

const fetchMock = vi.fn();
vi.mock("@/api/planningRuleApi", () => ({ fetchItemPivotSnapshot: (norm: string) => fetchMock(norm) }));

const wrap = (norm?: string) => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter><PivotSnapshotPanel sionNorm={norm} /></MemoryRouter></QueryClientProvider>);

describe("PivotSnapshotPanel", () => {
    beforeEach(() => fetchMock.mockReset());

    it("renders nothing and does not fetch without a norm", () => {
        wrap(undefined);
        expect(fetchMock).not.toHaveBeenCalled();
        expect(screen.queryByLabelText("Item Pivot snapshot")).toBeNull();
    });

    it("says so when no snapshot exists yet", async () => {
        fetchMock.mockResolvedValue(null);
        wrap("E132");
        expect(await screen.findByText(/No snapshot yet/)).toBeInTheDocument();
    });

    it("shows backend totals verbatim with source and licence count", async () => {
        fetchMock.mockResolvedValue({
            generated_at: "2026-12-22T10:00:00Z", source: "SION_REPLAN", source_ref: "", license_count: 4,
            report: { summary: { total_cif: "1000.00", actual_boe_cif: "100.00", final_balance_cif: "448.00" } },
        });
        wrap("E132");
        expect(await screen.findByText("1000.00")).toBeInTheDocument();
        expect(screen.getByText("448.00")).toBeInTheDocument();
        expect(screen.getByText(/SION replan · 4 licences/)).toBeInTheDocument();
        expect(screen.getByText(/Snapshot, not live/)).toBeInTheDocument();
        expect(screen.getByRole("link", { name: "Open live Item Pivot" })).toHaveAttribute("href", "/reports/item-pivot");
    });
});
