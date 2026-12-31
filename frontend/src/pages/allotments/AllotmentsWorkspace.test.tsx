import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { AuthContext } from "../../context/AuthContext";
import AllotmentsWorkspace from "./AllotmentsWorkspace";

vi.mock("../masters/MasterList", () => ({ default: ({ workspace }: { workspace: { createHref: string; mode: string; recordId?: string } }) => <p>allotment list {workspace.mode} {workspace.recordId ?? ""} {workspace.createHref}</p> }));

function renderAt(path: string, roles: string[]) {
    const auth = { hasAnyRole: (rs: string[]) => rs.some((r) => roles.includes(r)) };
    return render(
        <AuthContext.Provider value={auth as never}>
            <MemoryRouter initialEntries={[path]}>
                <Routes>
                    <Route path="/allotments/*" element={<AllotmentsWorkspace />} />
                    <Route path="/403" element={<p>forbidden</p>} />
                </Routes>
            </MemoryRouter>
        </AuthContext.Provider>,
    );
}

describe("AllotmentsWorkspace", () => {
    it("lets a viewer see the list", () => {
        renderAt("/allotments", ["ALLOTMENT_VIEWER"]);
        expect(screen.getByText(/allotment list/)).toBeInTheDocument();
    });

    it.each(["/allotments/create", "/allotments/9722/edit"])("sends a viewer from %s to /403", (path) => {
        renderAt(path, ["ALLOTMENT_VIEWER"]);
        expect(screen.getByText("forbidden")).toBeInTheDocument();
    });

    it.each(["/allotments/create", "/allotments/9722/edit"])("lets an ALLOTMENT_MANAGER open %s", (path) => {
        renderAt(path, ["ALLOTMENT_MANAGER"]);
        expect(screen.getByText(/allotment list/)).toBeInTheDocument();
    });
});

describe("AllotmentsWorkspace route state", () => {
    it("bare /allotments/:id tells the list to show details (view), edit stays at /:id/edit", () => {
        renderAt("/allotments/9?page=2", ["ALLOTMENT_VIEWER"]);
        expect(screen.getByText(/allotment list view 9/)).toBeInTheDocument();
        renderAt("/allotments/9/edit", ["ALLOTMENT_MANAGER"]);
        expect(screen.getByText(/allotment list edit 9/)).toBeInTheDocument();
    });

    it("hands the list a create link that keeps the filters", () => {
        renderAt("/allotments?page=2&search=x", ["ALLOTMENT_MANAGER"]);
        expect(screen.getByText("allotment list list /allotments/create?page=2&search=x")).toBeInTheDocument();
    });
});
