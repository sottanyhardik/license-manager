import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import api from "@/api/axios";
import PlanningGroupWorkspace from "./PlanningGroupWorkspace";

vi.mock("@/api/axios", () => ({ default: { get: vi.fn(), post: vi.fn() } }));

const groupResponse = {
    results: [
        {
            id: 7,
            name: "Milk planning group",
            planning_mode: "FLEXIBLE_RATE_SPLIT",
            priority: 1,
            owner_approved: true,
            is_active: true,
            items: [
                { id: 11, canonical_item_name: "WPC", priority: 1, rate_mode: "INHERIT" },
            ],
        },
    ],
};

const previewResponse = {
    planning_group: 7,
    planning_mode: "FLEXIBLE_RATE_SPLIT",
    utilized_quantity: "500.000",
    utilized_cif: "600.00",
    remaining_quantity: "0.000",
    remaining_cif: "0.00",
    is_feasible: true,
    residual_explanation: "All entitlement allocated.",
    input_fingerprint: "preview-fingerprint-123",
    allocations: [
        {
            key: "import-item:31",
            canonical_item_name: "WPC",
            sion_norm: "E5",
            quantity: "500.000",
            cif: "600.00",
            rate: "1.20",
            status: "allocated",
            reason: "",
            provenance: { planning_group_item: 11, import_item_id: 31 },
        },
    ],
};

describe("PlanningGroupWorkspace", () => {
    it("previews and confirms with the returned fingerprint", async () => {
        const get = vi.mocked(api.get);
        const post = vi.mocked(api.post);
        get.mockResolvedValueOnce({ data: groupResponse } as never);
        post.mockResolvedValueOnce({ data: previewResponse } as never);
        post.mockResolvedValueOnce({ data: { idempotency_key: "ui-key", plan_lines: [{ id: 1 }] } } as never);

        render(<PlanningGroupWorkspace />);

        expect(await screen.findAllByText("Milk planning group")).toHaveLength(2);
        fireEvent.change(screen.getByLabelText("Total quantity"), { target: { value: "500.000" } });
        fireEvent.change(screen.getByLabelText("Total CIF"), { target: { value: "600.00" } });
        fireEvent.click(screen.getByRole("button", { name: "Preview allocations" }));

        expect(await screen.findByText("preview-fingerprint-123")).toBeInTheDocument();
        expect(screen.getByText("WPC")).toBeInTheDocument();
        fireEvent.click(screen.getByRole("button", { name: "Confirm preview" }));

        await waitFor(() => expect(post).toHaveBeenLastCalledWith("planning-groups/7/confirm/", expect.objectContaining({
            total_quantity: "500.000",
            total_cif: "600.00",
            preview_fingerprint: "preview-fingerprint-123",
        })));
        expect(await screen.findByText("Confirmed 1 plan line." )).toBeInTheDocument();
    });

    it("shows stale-preview conflicts without pretending confirmation succeeded", async () => {
        const get = vi.mocked(api.get);
        const post = vi.mocked(api.post);
        get.mockResolvedValueOnce({ data: groupResponse } as never);
        post.mockResolvedValueOnce({ data: previewResponse } as never);
        post.mockRejectedValueOnce({ response: { status: 409, data: { code: "STALE_PREVIEW", detail: "Generate a fresh preview." } } });

        render(<PlanningGroupWorkspace />);

        expect(await screen.findAllByText("Milk planning group")).toHaveLength(2);
        fireEvent.change(screen.getByLabelText("Total quantity"), { target: { value: "500.000" } });
        fireEvent.change(screen.getByLabelText("Total CIF"), { target: { value: "600.00" } });
        fireEvent.click(screen.getByRole("button", { name: "Preview allocations" }));
        expect(await screen.findByText("preview-fingerprint-123")).toBeInTheDocument();
        fireEvent.click(screen.getByRole("button", { name: "Confirm preview" }));

        expect(await screen.findByText("Generate a fresh preview.")).toBeInTheDocument();
        expect(screen.queryByText(/Confirmed/)).not.toBeInTheDocument();
    });

    it("shows direct-sale source completeness warnings from allocation provenance", async () => {
        const get = vi.mocked(api.get);
        const post = vi.mocked(api.post);
        get.mockResolvedValueOnce({ data: groupResponse } as never);
        post.mockResolvedValueOnce({
            data: {
                ...previewResponse,
                allocations: [
                    {
                        ...previewResponse.allocations[0],
                        provenance: {
                            planning_group_item: 11,
                            import_item_id: 31,
                            direct_sale_source_status: "INCOMPLETE",
                            warnings: ["MISSING_DIRECT_SALE_SOURCE"],
                        },
                    },
                ],
            },
        } as never);

        render(<PlanningGroupWorkspace />);

        expect(await screen.findAllByText("Milk planning group")).toHaveLength(2);
        fireEvent.click(screen.getByRole("button", { name: "Preview allocations" }));

        expect(await screen.findByText("Direct-sale source incomplete")).toBeInTheDocument();
    });

});
