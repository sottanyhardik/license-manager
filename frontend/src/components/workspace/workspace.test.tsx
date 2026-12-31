import { describe, expect, it, vi } from "vitest";
import { act, render, renderHook, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { AuthContext } from "../../context/AuthContext";
import { useWorkspaceRoute } from "./useWorkspaceRoute";
import TradesWorkspace from "../../pages/trades/TradesWorkspace";

// The list and form are heavy and covered by their own suites; stubs expose what the workspace hands them.
vi.mock("../../pages/masters/MasterList", () => ({
    default: ({ workspace }: { workspace: { createHref: string; openView: (id: number) => void } }) => (
        <div>
            <span>trades list</span>
            <a href={workspace.createHref}>create-link</a>
            <button onClick={() => workspace.openView(7)}>view 7</button>
        </div>
    ),
}));
vi.mock("../../pages/masters/TradeViewDrawer", () => ({ default: ({ tradeId }: { tradeId: number | null }) => (tradeId ? <div>viewing {tradeId}</div> : null) }));
vi.mock("../../pages/TradeForm", () => ({
    default: ({ recordId, onSaved }: { recordId?: string; onSaved: () => void }) => <button onClick={onSaved}>form {recordId ?? "new"}</button>,
}));

const Where = () => { const l = useLocation(); return <div data-testid="where">{l.pathname}{l.search}</div>; };
const wrap = (path: string, roles: string[] = ["TRADE_MANAGER"]) => ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={new QueryClient()}>
        <AuthContext.Provider value={{ hasAnyRole: (r: string[]) => r.some((x) => roles.includes(x)) } as never}>
            <MemoryRouter initialEntries={[path]}>{children}<Where /></MemoryRouter>
        </AuthContext.Provider>
    </QueryClientProvider>
);

describe("useWorkspaceRoute", () => {
    it.each([
        ["/trades", "list", undefined],
        ["/trades/create", "create", undefined],
        ["/trades/42/edit", "edit", "42"],
        ["/trades/42", "view", "42"],
    ])("maps %s to %s", (path, mode, recordId) => {
        const { result } = renderHook(() => useWorkspaceRoute("/trades"), { wrapper: wrap(path) });
        expect(result.current.mode).toBe(mode);
        expect(result.current.recordId).toBe(recordId);
    });

    it("keeps the query string on every transition", () => {
        const { result } = renderHook(() => useWorkspaceRoute("/trades"), { wrapper: wrap("/trades?page=3&direction=SALE") });
        act(() => result.current.openEdit(5));
        expect(result.current.mode).toBe("edit");
        expect(result.current.search).toBe("?page=3&direction=SALE");
        act(() => result.current.close());
        expect(result.current.mode).toBe("list");
        expect(result.current.search).toBe("?page=3&direction=SALE");
    });
});

describe("TradesWorkspace", () => {
    it("opens create/edit in a drawer over the still-mounted list, filters kept", async () => {
        render(<TradesWorkspace />, { wrapper: wrap("/trades/9/edit?page=2") });
        expect(screen.getByText("trades list")).toBeInTheDocument();
        expect(await screen.findByText("form 9")).toBeInTheDocument();
        expect(screen.getByRole("link", { name: "create-link", hidden: true })).toHaveAttribute("href", "/trades/create?page=2");
        await userEvent.click(screen.getByText("form 9")); // onSaved -> close
        expect(screen.getByTestId("where")).toHaveTextContent("/trades?page=2");
        expect(screen.queryByText("form 9")).not.toBeInTheDocument();
    });

    it("opens the read-only drawer on /trades/:id", async () => {
        render(<TradesWorkspace />, { wrapper: wrap("/trades?page=2") });
        await userEvent.click(screen.getByText("view 7"));
        expect(screen.getByText("viewing 7")).toBeInTheDocument();
        expect(screen.getByTestId("where")).toHaveTextContent("/trades/7?page=2");
    });

    it("redirects viewers away from create/edit", () => {
        render(<TradesWorkspace />, { wrapper: wrap("/trades/create", ["TRADE_VIEWER"]) });
        expect(screen.getByTestId("where")).toHaveTextContent("/403");
    });
});
