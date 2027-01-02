import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { AuthContext } from "@/context/AuthContext";
import SionWorkspace from "./SionWorkspace";

vi.mock("@/services/api/sionRuleApi");
vi.mock("./PlanningTab", () => ({ default: () => <p>planning-tab</p> }));
vi.mock("./MappingReviewPanel", () => ({ default: ({ licenseId }: { licenseId: number }) => <p>mapping-{licenseId}</p> }));
vi.mock("@/pages/planning/LicensePlanningWorkspace", () => ({ default: () => <p>rules-by-sion</p> }));

const renderAt = (path: string, roles: string[]) => render(
    <AuthContext.Provider value={{ hasAnyRole: (r: string[]) => r.some((x) => roles.includes(x)) } as never}>
        <MemoryRouter initialEntries={[path]}><Routes><Route path="/sion/:tab?" element={<SionWorkspace />} /></Routes></MemoryRouter>
    </AuthContext.Provider>);

describe("SionWorkspace", () => {
    it("redirects bare /sion to Overview and lists its six tabs", () => {
        renderAt("/sion", []);
        expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual(
            ["Overview", "Planning", "Item Mapping", "Allocations", "Validation", "History"]);
    });
    it("sends the old /sion/rules URL into the Planning workbench's classification-rules tab", async () => {
        render(<AuthContext.Provider value={{ hasAnyRole: () => true } as never}><MemoryRouter initialEntries={["/sion/rules"]}><Routes>
            <Route path="/sion/:tab?" element={<SionWorkspace />} /></Routes></MemoryRouter></AuthContext.Provider>);
        expect(await screen.findByText("rules-by-sion")).toBeTruthy(); // Planning tab (workbench is mocked here)
        expect(screen.getByRole("tab", { name: "Planning", selected: true })).toBeTruthy();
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
    it("planning tab shows the licence plan above the SION rules", async () => {
        renderAt("/sion/planning", ["LICENSE_MANAGER"]);
        expect(screen.getByText("planning-tab")).toBeTruthy();
        expect(await screen.findByText("rules-by-sion")).toBeTruthy();
    });
    it("item mapping uses the chosen licence, else prompts for one", () => {
        renderAt("/sion/item-mapping?licence=7", ["LICENSE_MANAGER"]);
        expect(screen.getByText("mapping-7")).toBeTruthy();
    });
    it("item mapping without a licence prompts to choose one", () => {
        renderAt("/sion/item-mapping", ["LICENSE_MANAGER"]);
        expect(screen.getByText(/Choose a licence/)).toBeTruthy();
    });
});
