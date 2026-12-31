import { describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthContext } from "../../context/AuthContext";
import BoeWorkspace from "./BoeWorkspace";

vi.mock("../masters/MasterList", () => ({ default: ({ workspace }: { workspace: { mode: string; recordId?: string; createHref: string } }) => <span>boe list {workspace.mode} {workspace.recordId ?? ""} {workspace.createHref}</span> }));
vi.mock("../masters/MasterForm", () => ({
    default: ({ recordId, entityName, onDirtyChange, onSuccess, onClose }: { recordId?: string; entityName: string; onDirtyChange?: (d: boolean) => void; onSuccess?: (id: number) => void; onClose?: () => void }) => (
        <div>form {entityName} {recordId ?? "new"}<button onClick={() => onDirtyChange?.(true)}>make dirty</button><button onClick={() => { onSuccess?.(1); onClose?.(); }}>save</button></div>
    ),
}));

const keys: string[] = [];
const Track = () => { const l = useLocation(); keys.push(l.key); return null; };
const Where = () => <div data-testid="where">{useLocation().pathname}</div>;
const at = (path: string, roles: string[] = ["BOE_MANAGER"]) =>
    render(
        <QueryClientProvider client={new QueryClient()}>
            <AuthContext.Provider value={{ hasAnyRole: (r: string[]) => r.some((x) => roles.includes(x)) } as never}>
                <MemoryRouter initialEntries={[path]}>
                    <Track />
                    <Routes><Route path="/bill-of-entries/*" element={<BoeWorkspace />} /><Route path="*" element={<Where />} /></Routes>
                </MemoryRouter>
            </AuthContext.Provider>
        </QueryClientProvider>
    );

describe("BoeWorkspace", () => {
    it("list: no drawer", () => {
        at("/bill-of-entries?page=2");
        expect(screen.getByText("boe list list /bill-of-entries/create?page=2")).toBeInTheDocument();
        expect(screen.queryByText(/^form/)).toBeNull();
    });

    it("/:id is the details view (list told mode=view), not an edit form", () => {
        at("/bill-of-entries/5?page=2");
        expect(screen.getByText(/boe list view 5/)).toBeInTheDocument();
        expect(screen.queryByText(/^form/)).toBeNull();
    });

    it("a dirty create drawer asks before closing", async () => {
        const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
        at("/bill-of-entries/create");
        await userEvent.click(await screen.findByText("make dirty"));
        await userEvent.keyboard("{Escape}");
        await waitFor(() => expect(confirm).toHaveBeenCalled());
        expect(screen.getByText(/^form/)).toBeInTheDocument();
        confirm.mockRestore();
    });
    it("saving closes the drawer with a single navigation (onSuccess then onClose)", async () => {
        at("/bill-of-entries/create?page=2");
        await userEvent.click(await screen.findByText("make dirty"));
        const before = new Set(keys).size;
        await userEvent.click(screen.getByText("save"));
        await waitFor(() => expect(screen.queryByText(/^form/)).toBeNull());
        expect(new Set(keys).size - before).toBe(1);
    });
    it("create and edit open the form in a drawer over the list", async () => {
        at("/bill-of-entries/create");
        expect(await screen.findByText("form bill-of-entries new")).toBeInTheDocument();
        expect(screen.getByText(/boe list/)).toBeInTheDocument();
    });
    it("edit passes the record id", async () => {
        at("/bill-of-entries/12/edit");
        expect(await screen.findByText("form bill-of-entries 12")).toBeInTheDocument();
    });
    it("viewer is bounced from create/edit", () => {
        at("/bill-of-entries/12/edit", ["BOE_VIEWER"]);
        expect(screen.getByTestId("where")).toHaveTextContent("/403");
    });
});
