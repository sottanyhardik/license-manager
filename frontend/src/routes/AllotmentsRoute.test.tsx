import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { AuthContext } from "../context/AuthContext";
import AllotmentsRoute from "./AllotmentsRoute";

vi.mock("../pages/masters/MasterList", () => ({ default: () => <p>allotment list</p> }));

function renderAt(path: string, roles: string[]) {
    const auth = { hasAnyRole: (rs: string[]) => rs.some((r) => roles.includes(r)) };
    return render(
        <AuthContext.Provider value={auth as never}>
            <MemoryRouter initialEntries={[path]}>
                <Routes>
                    <Route path="/allotments/*" element={<AllotmentsRoute />} />
                    <Route path="/403" element={<p>forbidden</p>} />
                </Routes>
            </MemoryRouter>
        </AuthContext.Provider>,
    );
}

describe("AllotmentsRoute", () => {
    it("lets a viewer see the list", () => {
        renderAt("/allotments", ["ALLOTMENT_VIEWER"]);
        expect(screen.getByText("allotment list")).toBeInTheDocument();
    });

    it.each(["/allotments/create", "/allotments/9722/edit"])("sends a viewer from %s to /403", (path) => {
        renderAt(path, ["ALLOTMENT_VIEWER"]);
        expect(screen.getByText("forbidden")).toBeInTheDocument();
    });

    it.each(["/allotments/create", "/allotments/9722/edit"])("lets an ALLOTMENT_MANAGER open %s", (path) => {
        renderAt(path, ["ALLOTMENT_MANAGER"]);
        expect(screen.getByText("allotment list")).toBeInTheDocument();
    });
});
