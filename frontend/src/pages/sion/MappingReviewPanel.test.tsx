import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import MappingReviewPanel from "./MappingReviewPanel";
import { getMappingReview } from "./sionPlanApi";

vi.mock("./sionPlanApi");

const data = {
    license: { id: 7, license_number: "0311001234" },
    counts: { MAPPED: 1, NOT_VERIFIED: 1, MULTI_MATCH: 1, UNMAPPED: 1 },
    import_items: [
        { import_item_id: 1, serial_number: 1, hs_code: "1513", description: "PKO", status: "MAPPED", items: [{ id: 9, name: "PALM KERNEL OIL" }], reason: "" },
        { import_item_id: 2, serial_number: 2, hs_code: "", description: "X", status: "NOT_VERIFIED", items: [{ id: 3, name: "X" }], reason: "Linked, but HSN missing." },
        { import_item_id: 3, serial_number: 3, hs_code: "0406", description: "Y", status: "MULTI_MATCH", items: [{ id: 4, name: "A" }, { id: 5, name: "B" }], reason: "More than one item name is linked; review needed." },
        { import_item_id: 4, serial_number: 4, hs_code: "0406", description: "Z", status: "UNMAPPED", items: [], reason: "No item name is linked." },
    ],
};

describe("MappingReviewPanel", () => {
    beforeEach(() => vi.mocked(getMappingReview).mockResolvedValue(data as never));

    it("shows a text badge per status, server reasons, and no approve action", async () => {
        render(<MappingReviewPanel licenseId={7} />);
        await screen.findByText("PALM KERNEL OIL");
        expect(getMappingReview).toHaveBeenCalledWith(7);
        for (const label of ["Mapped", "Not verified", "Multiple matches", "Unmapped"]) {
            expect(screen.getAllByText(label).length).toBeGreaterThan(0);
        }
        expect(screen.getByText("Linked, but HSN missing.")).toBeTruthy();
        expect(screen.getByText("A, B")).toBeTruthy();
        expect(screen.queryByRole("button")).toBeNull();
    });

    it("shows an error message when the request fails", async () => {
        vi.mocked(getMappingReview).mockRejectedValueOnce(new Error("boom"));
        render(<MappingReviewPanel licenseId={7} />);
        await waitFor(() => expect(screen.getByRole("alert")).toBeTruthy());
    });
});
