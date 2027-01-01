import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { AuthContext } from "../../context/AuthContext";
import ActivityLog from "./ActivityLog";
import api from "../../api/axios";

vi.mock("sonner", () => ({ toast: { error: vi.fn(), success: vi.fn() } }));
vi.mock("../../api/axios", () => ({ default: { get: vi.fn() } }));

const rows = Array.from({ length: 120 }, (_, i) => ({
    id: i + 1, timestamp: "2026-01-01T10:00:00Z", username: "admin", action: "VIEW", module: "licenses",
    description: `row ${i + 1}`, status_code: 200, ip_address: "127.0.0.1",
}));

describe("ActivityLog", () => {
    it("renders 50 rows at a time and reveals more on demand", async () => {
        vi.mocked(api.get).mockResolvedValue({ data: rows });
        const auth = { user: { is_superuser: true }, hasAnyRole: () => true } as never;
        render(<AuthContext.Provider value={auth}><MemoryRouter><ActivityLog /></MemoryRouter></AuthContext.Provider>);

        await screen.findByText("row 1");
        expect(screen.getAllByRole("row")).toHaveLength(51); // header + 50
        expect(screen.getByText(/Showing 50 of 120/)).toBeInTheDocument();

        fireEvent.click(screen.getByRole("button", { name: "Show more" }));
        await waitFor(() => expect(screen.getAllByRole("row")).toHaveLength(101));
        fireEvent.click(screen.getByRole("button", { name: "Show more" }));
        await waitFor(() => expect(screen.getAllByRole("row")).toHaveLength(121));
        expect(screen.queryByRole("button", { name: "Show more" })).toBeNull();
    });
});
