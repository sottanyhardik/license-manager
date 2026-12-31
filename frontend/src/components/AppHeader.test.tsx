import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { AuthContext } from "../context/AuthContext";
import { ThemeContext } from "../context/ThemeContext";
import AppHeader from "./AppHeader";

vi.mock("./CommandPalette", () => ({
    default: () => null,
}));

const authValue = {
    user: {
        id: 1,
        username: "viewer",
        email: "viewer@example.com",
        first_name: "",
        last_name: "",
        is_superuser: false,
        is_staff: false,
        roles: ["LICENSE_VIEWER", "REPORT_VIEWER"],
    },
    loading: false,
    loginSuccess: vi.fn(),
    logout: vi.fn(),
    hasRole: vi.fn((role: string) => ["LICENSE_VIEWER", "REPORT_VIEWER"].includes(role)),
    hasAnyRole: vi.fn((roles: string[]) => roles.some(r => ["LICENSE_VIEWER", "REPORT_VIEWER"].includes(r))),
    isSuperAdmin: vi.fn(() => false),
    canManageUsers: vi.fn(() => false),
};

describe("AppHeader authorization visibility", () => {
    it("shows Reports when the user has a report-route role", () => {
        render(
            <MemoryRouter>
                <ThemeContext.Provider value={{ theme: "light", toggleTheme: vi.fn() }}>
                    <AuthContext.Provider value={authValue as never}>
                        <AppHeader />
                    </AuthContext.Provider>
                </ThemeContext.Provider>
            </MemoryRouter>,
        );

        fireEvent.click(screen.getByTestId("mobile-nav-toggle"));
        expect(within(screen.getByTestId("mobile-nav-drawer")).getByRole("link", { name: "All reports" })).toBeInTheDocument();
    });

    it("provides an accessible mobile drawer without changing the available destinations", () => {
        render(
            <MemoryRouter>
                <ThemeContext.Provider value={{ theme: "light", toggleTheme: vi.fn() }}>
                    <AuthContext.Provider value={authValue as never}>
                        <AppHeader />
                    </AuthContext.Provider>
                </ThemeContext.Provider>
            </MemoryRouter>,
        );

        const trigger = screen.getByTestId("mobile-nav-toggle");
        fireEvent.click(trigger);
        expect(screen.getByTestId("mobile-nav-drawer")).toBeInTheDocument();
        expect(screen.getAllByRole("link", { name: /licenses/i }).length).toBeGreaterThan(0);

        fireEvent.keyDown(document, { key: "Escape" });
        expect(screen.queryByTestId("mobile-nav-drawer")).not.toBeInTheDocument();
    });
});

describe("AppHeader navigation menus", () => {
    const setup = () => {
        const user = userEvent.setup();
        render(
            <MemoryRouter>
                <ThemeContext.Provider value={{ theme: "light", toggleTheme: vi.fn() }}>
                    <AuthContext.Provider value={authValue as never}>
                        <AppHeader />
                    </AuthContext.Provider>
                </ThemeContext.Provider>
            </MemoryRouter>,
        );
        return user;
    };

    it("signs out from the user menu", async () => {
        const user = setup();
        await user.click(screen.getByRole("button", { name: /viewer/i }));
        await user.click(await screen.findByRole("menuitem", { name: /sign out/i }));
        expect(authValue.logout).toHaveBeenCalled();
    });
});

describe("AppHeader reconciliation entries", () => {
    it("offers only the read-only issues page to a trade viewer", async () => {
        const roles = ["TRADE_VIEWER"];
        const value = { ...authValue, hasAnyRole: (r: string[]) => r.some(x => roles.includes(x)) };
        render(
            <MemoryRouter>
                <ThemeContext.Provider value={{ theme: "light", toggleTheme: vi.fn() }}>
                    <AuthContext.Provider value={value as never}>
                        <AppHeader />
                    </AuthContext.Provider>
                </ThemeContext.Provider>
            </MemoryRouter>,
        );
        await userEvent.setup().click(screen.getByTestId("mobile-nav-toggle"));
        const names = within(screen.getByTestId("mobile-nav-drawer")).getAllByRole("link").map(i => i.textContent?.trim());
        expect(names).toContain("Reconciliation Issues");
        expect(names).not.toContain("Reconciliation");
    });
});
