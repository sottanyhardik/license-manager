import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { AuthContext } from "@/context/AuthContext";
import SionWorkspace from "./SionWorkspace";

vi.mock("@/services/api/sionRuleApi");

const renderAt = (path: string, roles: string[]) => render(
    <AuthContext.Provider value={{ hasAnyRole: (r: string[]) => r.some((x) => roles.includes(x)) } as never}>
        <MemoryRouter initialEntries={[path]}><Routes><Route path="/sion/:tab?" element={<SionWorkspace />} /></Routes></MemoryRouter>
    </AuthContext.Provider>);

describe("SionWorkspace", () => {
    it("redirects bare /sion to Overview and lists all seven tabs", () => {
        renderAt("/sion", []);
        expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual(
            ["Overview", "Planning", "Rules", "Item Mapping", "Allocations", "Validation", "History"]);
    });
    it("hides the activity-log link without USER_MANAGER", () => {
        renderAt("/sion/history", ["LICENSE_MANAGER"]);
        expect(screen.queryByRole("link", { name: "Open" })).toBeNull();
        expect(screen.getByText(/limited to user administrators/)).toBeTruthy();
    });
    it("validation tab renders the explain panel", () => {
        renderAt("/sion/validation", ["LICENSE_MANAGER"]);
        expect(screen.getByRole("button", { name: "Explain" })).toBeTruthy();
    });
});
