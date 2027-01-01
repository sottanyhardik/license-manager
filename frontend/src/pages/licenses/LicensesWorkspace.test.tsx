import { describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthContext } from "../../context/AuthContext";
import LicensesWorkspace from "./LicensesWorkspace";

vi.mock("../masters/MasterList", () => ({ default: () => <span>license list</span> }));
vi.mock("../masters/MasterForm", () => ({
    default: ({ recordId, entityName, onDirtyChange, onSuccess, onClose }: { recordId?: string; entityName: string; onDirtyChange?: (d: boolean) => void; onSuccess?: (id: number) => void; onClose?: () => void }) => (
        <div>form {entityName} {recordId ?? "new"}<button onClick={() => onDirtyChange?.(true)}>make dirty</button><button onClick={() => { onSuccess?.(1); onClose?.(); }}>save</button></div>
    ),
}));

const Where = () => { const l = useLocation(); return <div data-testid="where">{l.pathname}{l.search}</div>; };
const at = (path: string, roles: string[] = ["LICENSE_MANAGER"]) =>
    render(
        <QueryClientProvider client={new QueryClient()}>
            <AuthContext.Provider value={{ hasAnyRole: (r: string[]) => r.some((x) => roles.includes(x)) } as never}>
                <MemoryRouter initialEntries={[path]}>
                    <Routes>
                        <Route path="/licenses/*" element={<><LicensesWorkspace /><Where /></>} />
                        <Route path="*" element={<Where />} />
                    </Routes>
                </MemoryRouter>
            </AuthContext.Provider>
        </QueryClientProvider>
    );

describe("LicensesWorkspace", () => {
    it("list: no drawer", () => {
        at("/licenses");
        expect(screen.getByText("license list")).toBeInTheDocument();
        expect(screen.queryByText(/^form/)).toBeNull();
    });
    it("create and edit open the licence form in a drawer over the list", async () => {
        at("/licenses/create");
        expect(await screen.findByText("form licenses new")).toBeInTheDocument();
        expect(screen.getByText("license list")).toBeInTheDocument();
    });
    it("edit passes the record id", async () => {
        at("/licenses/12/edit");
        expect(await screen.findByText("form licenses 12")).toBeInTheDocument();
    });
    it("a viewer is bounced from create/edit", () => {
        at("/licenses/12/edit", ["LICENSE_VIEWER"]);
        expect(screen.getByTestId("where")).toHaveTextContent("/403");
    });
    it("a bare /licenses/:id opens that licence in the list, keeping the query string", () => {
        at("/licenses/12?tab=items");
        expect(screen.getByTestId("where")).toHaveTextContent("/licenses?id=12&tab=items");
    });
    it("a dirty drawer asks before closing; a save closes without asking and returns to the list", async () => {
        const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
        at("/licenses/create");
        await userEvent.click(await screen.findByText("make dirty"));
        await userEvent.keyboard("{Escape}");
        await waitFor(() => expect(confirm).toHaveBeenCalled());
        expect(screen.getByText(/^form/)).toBeInTheDocument();
        confirm.mockClear();
        await userEvent.click(screen.getByText("save"));
        await waitFor(() => expect(screen.queryByText(/^form/)).toBeNull());
        expect(confirm).not.toHaveBeenCalled();
        expect(screen.getByTestId("where")).toHaveTextContent("/licenses");
        confirm.mockRestore();
    });
});
