import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it } from "vitest";

import { AuthContext } from "../context/AuthContext";
import AppSidebar from "./AppSidebar";

const roles = ["LICENSE_MANAGER", "BOE_MANAGER"];
const auth = { hasAnyRole: (r: string[]) => r.some((x) => roles.includes(x)), isSuperAdmin: () => false };
const setup = (path: string) => render(
    <MemoryRouter initialEntries={[path]}><AuthContext.Provider value={auth as never}><AppSidebar /></AuthContext.Provider></MemoryRouter>,
);

describe("AppSidebar", () => {
    beforeEach(() => localStorage.clear());

    it("expands the active section and marks the current page", () => {
        setup("/bill-of-entries");
        expect(screen.getByRole("link", { name: "Bill of Entry" })).toHaveAttribute("aria-current", "page");
        expect(screen.queryByRole("link", { name: "Licenses" })).not.toBeInTheDocument(); // other sections stay closed
    });

    it("toggles a section open and closed", async () => {
        const user = userEvent.setup();
        setup("/dashboard");
        await user.click(screen.getByRole("button", { name: "Licenses" }));
        expect(screen.getByRole("link", { name: "Licenses" })).toBeInTheDocument();
        await user.click(screen.getByRole("button", { name: "Licenses" }));
        expect(screen.queryByRole("link", { name: "Licenses" })).not.toBeInTheDocument();
    });

    it("collapses to an icon rail, remembers it, and lists no duplicate destinations", async () => {
        const user = userEvent.setup();
        setup("/dashboard");
        await user.click(screen.getByRole("button", { name: "Collapse sidebar" }));
        expect(localStorage.getItem("sidebar-collapsed")).toBe("1");
        const nav = screen.getByRole("navigation", { name: "Sidebar" });
        const hrefs = within(nav).getAllByRole("link").map((l) => l.getAttribute("href"));
        expect(new Set(hrefs).size).toBe(hrefs.length);
    });
});
