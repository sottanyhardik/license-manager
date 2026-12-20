import { render, screen } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { AuthContext } from "../context/AuthContext";
import type { AuthContextValue } from "../types";
import AppRoutes from "./AppRoutes";

vi.mock("../layout/AdminLayout", () => ({ default: ({ children }: { children: React.ReactNode }) => <>{children}</> }));
vi.mock("../pages/bill-of-entry/BoeDetailPage", () => ({ default: () => <div>BOE DETAIL PAGE</div> }));
vi.mock("../pages/Forbidden", () => ({ default: () => <div>FORBIDDEN</div> }));

function Where() {
    return <div data-testid="where">{useLocation().pathname}</div>;
}

function renderAs(roles: string[]) {
    const has = (r: string) => roles.includes(r);
    const ctx: AuthContextValue = {
        user: { id: 1, username: "u", is_superuser: false, roles } as unknown as AuthContextValue["user"],
        loading: false,
        loginSuccess: () => {},
        updateUser: () => {},
        logout: async () => {},
        hasRole: has,
        hasAnyRole: (rs: readonly string[]) => rs.some(has),
        isSuperAdmin: () => false,
        canManageUsers: () => false,
    };
    return render(
        <AuthContext.Provider value={ctx}>
            <MemoryRouter initialEntries={["/bill-of-entries/7"]}>
                <AppRoutes />
                <Where />
            </MemoryRouter>
        </AuthContext.Provider>,
    );
}

describe("/bill-of-entries/:id route guard", () => {
    it("redirects a user without any BOE role to /403", async () => {
        renderAs(["TRADE_MANAGER"]);
        expect(await screen.findByText("FORBIDDEN")).toBeTruthy();
        expect(screen.getByTestId("where").textContent).toBe("/403");
        expect(screen.queryByText("BOE DETAIL PAGE")).toBeNull();
    });

    it("renders the detail page for BOE_VIEWER", async () => {
        renderAs(["BOE_VIEWER"]);
        expect(await screen.findByText("BOE DETAIL PAGE")).toBeTruthy();
        expect(screen.getByTestId("where").textContent).toBe("/bill-of-entries/7");
    });
});
