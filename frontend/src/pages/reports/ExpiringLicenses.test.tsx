import { MemoryRouter } from "react-router-dom";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import ExpiringLicenses from "./ExpiringLicenses";
import { openAuthedFile } from "@/utils/documentDownload";

vi.mock("@/utils/documentDownload", () => ({
    openAuthedFile: vi.fn().mockResolvedValue(undefined),
}));

const mockedOpenAuthedFile = vi.mocked(openAuthedFile);

describe("ExpiringLicenses", () => {
    it("renders expiring-license export copy and default lookahead", () => {
        render(<ExpiringLicenses />, { wrapper: MemoryRouter });

        expect(screen.getByRole("heading", { name: "Expiring Licenses Report" })).toBeInTheDocument();
        expect(screen.getByText("Export licenses expiring within the specified number of days")).toBeInTheDocument();
        expect(screen.getByLabelText("Days from today")).toHaveValue(30);
        expect(screen.getByText("Licenses expiring between today and 30 days from now")).toBeInTheDocument();
        expect(screen.getByText("Excludes licenses with balance < 100")).toBeInTheDocument();
    });

    it("downloads the expiring-license report using the normalized lookahead period", async () => {
        render(<ExpiringLicenses />, { wrapper: MemoryRouter });

        fireEvent.change(screen.getByLabelText("Days from today"), { target: { value: "60" } });
        fireEvent.click(screen.getByRole("button", { name: /download excel report/i }));

        await waitFor(() => {
            expect(mockedOpenAuthedFile).toHaveBeenCalledWith(
                "reports/expiring-licenses/?format=excel&days=60&license_type=all",
                expect.stringMatching(/^expiring-licenses_\d{4}-\d{2}-\d{2}\.xlsx$/),
            );
        });
    });

    it("includes the selected licence type in the expiring-license export URL", async () => {
        render(<ExpiringLicenses />, { wrapper: MemoryRouter });

        fireEvent.change(screen.getByLabelText("Licence type"), { target: { value: "dfia" } });
        fireEvent.click(screen.getByRole("button", { name: /download excel report/i }));

        await waitFor(() => {
            expect(mockedOpenAuthedFile).toHaveBeenCalledWith(
                "reports/expiring-licenses/?format=excel&days=30&license_type=dfia",
                expect.stringMatching(/^expiring-licenses_\d{4}-\d{2}-\d{2}\.xlsx$/),
            );
        });
    });
});
