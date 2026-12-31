import { fireEvent, render, screen } from "@testing-library/react";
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

        expect(screen.getByRole("button", { name: /reports/i })).toBeInTheDocument();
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
