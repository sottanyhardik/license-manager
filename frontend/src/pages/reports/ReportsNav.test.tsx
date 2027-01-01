import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";

import { AuthContext } from "../../context/AuthContext";
import ReportsNav from "./ReportsNav";

const renderAt = (path: string, roles: string[]) => render(
    <MemoryRouter initialEntries={[path]}>
        <AuthContext.Provider value={{ hasAnyRole: (r: string[]) => r.some((x) => roles.includes(x)) } as never}><ReportsNav /></AuthContext.Provider>
    </MemoryRouter>,
);

describe("ReportsNav", () => {
    it("lists the reports for the role and marks the current one", () => {
        renderAt("/reports/item-report", ["REPORT_VIEWER"]);
        expect(screen.getByRole("link", { name: "Item Report" })).toHaveAttribute("aria-current", "page");
        expect(screen.getByRole("link", { name: "SION Norm E1" })).not.toHaveAttribute("aria-current");
        expect(screen.getByRole("link", { name: "All reports" })).toHaveAttribute("href", "/reports");
    });
    it("renders nothing without report access", () => {
        const { container } = renderAt("/reports/item-report", []);
        expect(container).toBeEmptyDOMElement();
    });
});
