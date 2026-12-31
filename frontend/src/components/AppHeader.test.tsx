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

    it("opens a group with the keyboard, moves with arrow keys, and returns focus on Escape", async () => {
        const user = setup();
        const trigger = screen.getByRole("button", { name: /^reports$/i });
        trigger.focus();
        await user.keyboard("{Enter}");

        const menu = await screen.findByRole("menu");
        const items = within(menu).getAllByRole("menuitem");
        expect(items.length).toBeGreaterThan(1);
        items.forEach(i => expect(i.getAttribute("href")).toMatch(/^\//));

        await user.keyboard("{ArrowDown}");
        const first = document.activeElement;
        expect(items).toContain(first);
        await user.keyboard("{ArrowDown}");
        expect(document.activeElement).toBe(items[items.indexOf(first as HTMLElement) + 1]);

        await user.keyboard("{Escape}");
        await waitFor(() => expect(screen.queryByRole("menu")).not.toBeInTheDocument());
        expect(trigger).toHaveFocus();
    });

    it("opens on click as well (touch parity) and not on hover alone", async () => {
        const user = setup();
        const trigger = screen.getByRole("button", { name: /^licenses$/i });
        await user.hover(trigger);
        expect(screen.queryByRole("menu")).not.toBeInTheDocument();
        await user.click(trigger);
        expect(await screen.findByRole("menu")).toBeInTheDocument();
    });

    it("lists only the destinations the role may enter", async () => {
        const user = setup();
        await user.click(screen.getByRole("button", { name: /^licenses$/i }));
        const items = within(await screen.findByRole("menu")).getAllByRole("menuitem");
        expect(items.map(i => i.textContent)).toEqual(["Licenses"]); // LICENSE_VIEWER cannot enter ledger/planning
    });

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
        await userEvent.setup().click(screen.getByRole("button", { name: /operations/i }));
        const names = within(await screen.findByRole("menu")).getAllByRole("menuitem").map(i => i.textContent);
        expect(names).toContain("Reconciliation Issues");
        expect(names).not.toContain("Reconciliation");
    });
});
