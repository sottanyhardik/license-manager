import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

vi.mock("./LicenseLedger", () => ({ default: () => <p>ledger list</p> }));
vi.mock("./LicenseLedgerDetail", () => ({
    default: ({ licenseId, itemId, onClose }: { licenseId?: string; itemId?: string; onClose?: () => void }) => (
        <div>
            <p>statement {licenseId}/{itemId ?? "all"}</p>
            <button type="button" onClick={onClose}>Back</button>
        </div>
    ),
}));

import LicenseLedgerWorkspace from "./LicenseLedgerWorkspace";

function Where() {
    return <output data-testid="path">{useLocation().pathname}</output>;
}

function renderAt(path: string) {
    return render(
        <MemoryRouter initialEntries={[path]}>
            <Routes>
                <Route path="/license-ledger/*" element={<><LicenseLedgerWorkspace /><Where /></>} />
            </Routes>
        </MemoryRouter>,
    );
}

describe("LicenseLedgerWorkspace", () => {
    it("shows only the list at /license-ledger", () => {
        renderAt("/license-ledger");
        expect(screen.getByText("ledger list")).toBeInTheDocument();
        expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });

    it("opens the licence statement over the list, keeping the list mounted", async () => {
        renderAt("/license-ledger/12");
        expect(await screen.findByRole("dialog", { name: /license ledger statement/i })).toBeInTheDocument();
        expect(screen.getByText("statement 12/all")).toBeInTheDocument();
        expect(screen.getByText("ledger list")).toBeInTheDocument();
    });

    it("passes the company id for the licence + company statement", async () => {
        renderAt("/license-ledger/12/34");
        expect(await screen.findByText("statement 12/34")).toBeInTheDocument();
    });

    it("closes back to the list from the statement's Back button and from Escape", async () => {
        const first = renderAt("/license-ledger/12/34");
        fireEvent.click(await screen.findByRole("button", { name: "Back" }));
        await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
        expect(screen.getByTestId("path")).toHaveTextContent("/license-ledger");
        first.unmount();

        renderAt("/license-ledger/12");
        await screen.findByRole("dialog");
        fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape" });
        await waitFor(() => expect(screen.getByTestId("path").textContent).toBe("/license-ledger"));
    });
});
