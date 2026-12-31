import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

import { AuthContext } from "../../context/AuthContext";
import { REPORT_CATALOG } from "../../routes/reportCatalog";
import ReportsHub from "./ReportsHub";

const renderAs = (roles: string[]) =>
    render(
        <MemoryRouter>
            <AuthContext.Provider value={{ hasAnyRole: (r: string[]) => r.some(x => roles.includes(x)) } as never}>
                <ReportsHub />
            </AuthContext.Provider>
        </MemoryRouter>,
    );

describe("ReportsHub", () => {
    it("lists every report for a report-role user except the ledger-only one", () => {
        renderAs(["REPORT_VIEWER"]);
        const links = screen.getAllByRole("link");
        expect(links).toHaveLength(REPORT_CATALOG.length - 1);
        expect(screen.queryByRole("link", { name: "License Downloads" })).not.toBeInTheDocument();
        expect(screen.getByRole("link", { name: /SION Norm E126/ })).toHaveAttribute("href", "/reports/parle/sion-e126");
        expect(screen.getByRole("heading", { level: 2, name: "SION norms (Parle)" })).toBeInTheDocument();
    });

    it("shows License Downloads to ledger roles", () => {
        renderAs(["LEDGER_MANAGER"]);
        expect(screen.getAllByRole("link").map(a => a.textContent)).toEqual(["License Downloads"]);
    });

    it("says so when no report is available", () => {
        renderAs(["BOE_VIEWER"]);
        expect(screen.getByText(/No reports are available/)).toBeInTheDocument();
        expect(screen.queryByRole("link")).not.toBeInTheDocument();
    });

    it("keeps catalog paths unique", () => {
        expect(new Set(REPORT_CATALOG.map(r => r.path)).size).toBe(REPORT_CATALOG.length);
    });
});
