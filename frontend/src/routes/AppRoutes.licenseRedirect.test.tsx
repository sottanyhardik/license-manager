import { render, screen } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { AuthContext } from "../context/AuthContext";
import type { AuthContextValue } from "../types";
import AppRoutes from "./AppRoutes";

vi.mock("../layout/AdminLayout", () => ({ default: ({ children }: { children: React.ReactNode }) => <>{children}</> }));
vi.mock("../pages/license-overview/useLicenseOverviewSummary", () => ({
    useLicenseOverviewSummary: () => ({ data: { license_number: "0310000005" }, isPending: false }),
}));
vi.mock("../pages/masters/MasterList", () => ({ default: function MockMasterList() {
    const target = useLocation().state?.licenceTarget;
    return <div>{target ? `LICENCES ${target.id} ${target.tab}` : "LICENCES"}</div>;
} }));
vi.mock("../pages/masters/MasterForm", () => ({ default: () => <div>MASTER FORM</div> }));
vi.mock("../pages/Forbidden", () => ({ default: () => <div>FORBIDDEN</div> }));
vi.mock("../pages/mapping/ProductMappingWorkspace", () => ({ default: () => <div>MAPPING WORKSPACE</div> }));
vi.mock("../pages/planning/LicensePlanningWorkspace", () => ({ default: () => <div>PLANNING WORKSPACE</div> }));

function Where() {
    const l = useLocation();
    return <div data-testid="where">{l.pathname + l.search + l.hash}</div>;
}

function renderAt(url: string, allowed = true) {
    const ctx: AuthContextValue = {
        user: { id: 1, username: "u" } as AuthContextValue["user"],
        loading: false,
        loginSuccess: () => {},
        updateUser: () => {},
        logout: async () => {},
        hasRole: () => allowed,
        hasAnyRole: () => allowed,
        isSuperAdmin: () => false,
        canManageUsers: () => false,
    };
    return render(
        <AuthContext.Provider value={ctx}>
            <MemoryRouter initialEntries={[url]}>
                <AppRoutes />
                <Where />
            </MemoryRouter>
        </AuthContext.Provider>,
    );
}

describe("/licenses/:id redirect", () => {
    it("opens the licence Planning tab in the list and preserves the hash", async () => {
        renderAt("/licenses/5?tab=planning#x");
        expect(await screen.findByText("LICENCES 5 plan")).toBeTruthy();
        expect(screen.getByTestId("where").textContent).toBe("/licenses#x");
    });

    it("does not shadow /licenses/create or /licenses/:id/edit", async () => {
        const a = renderAt("/licenses/create");
        expect(await screen.findByText("MASTER FORM")).toBeTruthy();
        expect(screen.getByTestId("where").textContent).toBe("/licenses/create");
        a.unmount();
        renderAt("/licenses/5/edit");
        expect(await screen.findByText("MASTER FORM")).toBeTruthy();
        expect(screen.getByTestId("where").textContent).toBe("/licenses/5/edit");
    });

    it("gives unauthorised roles the same result as /overview", async () => {
        const a = renderAt("/licenses/5/overview", false);
        expect(await screen.findByText("FORBIDDEN")).toBeTruthy();
        expect(screen.getByTestId("where").textContent).toBe("/403");
        a.unmount();
        renderAt("/licenses/5?tab=planning", false);
        expect(await screen.findByText("FORBIDDEN")).toBeTruthy();
        expect(screen.getByTestId("where").textContent).toBe("/403");
    });

    it("SionNormReport link target (/licenses/:id/overview) resolves", async () => {
        renderAt("/licenses/9/overview");
        expect(await screen.findByText("LICENCES 9 overview")).toBeTruthy();
    });

    it("opens the Invoices tab from an old transactions bookmark", async () => {
        renderAt("/licenses/312/overview?tab=transactions");
        expect(await screen.findByText("LICENCES 312 invoices")).toBeTruthy();
        expect(screen.getByTestId("where").textContent).toBe("/licenses");
    });

    it("routes /mapping to the Mapping workspace for report roles only", async () => {
        renderAt("/mapping");
        expect(await screen.findByText("MAPPING WORKSPACE")).toBeTruthy();
    });

    it("redirects the old tools bookmark to the single mapping workspace", async () => {
        renderAt("/mapping/tools");
        expect(await screen.findByText("MAPPING WORKSPACE")).toBeTruthy();
        expect(screen.getByTestId("where").textContent).toBe("/mapping");
    });

    it("redirects the old Norm Designer URL into Planning rules and preserves context", async () => {
        renderAt("/masters/norm-designer?sion=A3627&license_id=25#designer");
        expect(await screen.findByText("PLANNING WORKSPACE")).toBeTruthy();
        expect(screen.getByTestId("where").textContent).toBe("/planning?sion=A3627&license_id=25&view=rules#designer");
    });
});
