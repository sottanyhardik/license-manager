import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { AuthContext } from "@/context/AuthContext";
import ReconciliationWorkspace from "./ReconciliationWorkspace";

vi.mock("../ReconciliationPanel", () => ({ default: ({ embedded }: { embedded?: boolean }) => <div>panel-{String(embedded)}</div> }));
vi.mock("../ReconciliationIssues", () => ({ default: ({ embedded }: { embedded?: boolean }) => <div>issues-{String(embedded)}</div> }));

const renderWs = (tab: "queues" | "issues", roles: string[]) =>
    render(
        <QueryClientProvider client={new QueryClient()}>
            <AuthContext.Provider value={{ hasAnyRole: (r: string[]) => r.some((x) => roles.includes(x)) } as never}>
                <MemoryRouter initialEntries={[tab === "issues" ? "/reconciliation-issues" : "/reconciliation"]}><ReconciliationWorkspace /></MemoryRouter>
            </AuthContext.Provider>
        </QueryClientProvider>,
    );

describe("ReconciliationWorkspace", () => {
    it("shows both tabs and the panel for writers", () => {
        renderWs("queues", ["BOE_MANAGER"]);
        expect(screen.getByText("panel-true")).toBeInTheDocument();
        expect(screen.getByRole("tab", { name: "Issues (read-only)" })).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Refresh" })).toBeInTheDocument();
    });
    it("viewer gets issues only, no tab strip", () => {
        renderWs("issues", ["TRADE_VIEWER"]);
        expect(screen.getByText("issues-true")).toBeInTheDocument();
        expect(screen.queryByRole("tab")).toBeNull();
    });
});
