import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { AuthContext } from "../../context/AuthContext";
import IncentiveWorkspace from "./IncentiveWorkspace";

vi.mock("../masters/MasterList", () => ({ default: ({ workspace }: { workspace: { mode: string; recordId?: string } }) => <p>incentive list {workspace.mode} {workspace.recordId ?? ""}</p> }));
vi.mock("../masters/MasterForm", () => ({ default: ({ recordId, onDirtyChange, onSuccess, onClose }: { recordId?: string; onDirtyChange?: (d: boolean) => void; onSuccess?: (id: number) => void; onClose?: () => void }) => <div><p>form {recordId ?? "new"}</p><button onClick={() => onDirtyChange?.(true)}>make dirty</button><button onClick={() => { onSuccess?.(1); onClose?.(); }}>save</button></div> }));
vi.mock("@/components/workspace", async (orig) => ({ ...(await orig<object>()), useWorkspaceMutation: () => ({ invalidate: vi.fn() }) }));

const keys: string[] = [];
const Track = () => { keys.push(useLocation().key); return null; };

function renderAt(path: string, roles: string[]) {
    const auth = { hasAnyRole: (rs: string[]) => rs.some((r) => roles.includes(r)) };
    return render(
        <AuthContext.Provider value={auth as never}>
            <MemoryRouter initialEntries={[path]}>
                <Track />
                <Routes>
                    <Route path="/incentive-licenses/*" element={<IncentiveWorkspace />} />
                    <Route path="/403" element={<p>forbidden</p>} />
                </Routes>
            </MemoryRouter>
        </AuthContext.Provider>,
    );
}

describe("IncentiveWorkspace", () => {
    it("saving closes the drawer with a single navigation (onSuccess then onClose)", async () => {
        renderAt("/incentive-licenses/create?page=2", ["INCENTIVE_LICENSE_MANAGER"]);
        await userEvent.click(await screen.findByText("make dirty"));
        const before = new Set(keys).size;
        await userEvent.click(screen.getByText("save"));
        await waitFor(() => expect(screen.queryByText(/^form/)).toBeNull());
        expect(new Set(keys).size - before).toBe(1);
    });
    it("shows the list to a viewer without a drawer", () => {
        renderAt("/incentive-licenses", ["INCENTIVE_LICENSE_VIEWER"]);
        expect(screen.getByText(/incentive list list/)).toBeInTheDocument();
        expect(screen.queryByText(/^form/)).toBeNull();
    });

    it.each(["/incentive-licenses/create", "/incentive-licenses/5/edit"])("bounces a viewer from %s", (p) => {
        renderAt(p, ["INCENTIVE_LICENSE_VIEWER"]);
        expect(screen.getByText("forbidden")).toBeInTheDocument();
    });

    it("opens the edit form in a drawer for a manager", () => {
        renderAt("/incentive-licenses/5/edit", ["INCENTIVE_LICENSE_MANAGER"]);
        expect(screen.getByText(/incentive list edit 5/)).toBeInTheDocument();
        expect(screen.getByText("form 5")).toBeInTheDocument();
    });

    it("/:id is the details view: list gets mode=view and no form opens", () => {
        renderAt("/incentive-licenses/5", ["INCENTIVE_LICENSE_VIEWER"]);
        expect(screen.getByText(/incentive list view 5/)).toBeInTheDocument();
        expect(screen.queryByText(/^form/)).toBeNull();
    });

    it("a dirty drawer asks before closing", async () => {
        const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
        renderAt("/incentive-licenses/create", ["INCENTIVE_LICENSE_MANAGER"]);
        await userEvent.click(screen.getByText("make dirty"));
        await userEvent.keyboard("{Escape}");
        await waitFor(() => expect(confirm).toHaveBeenCalled());
        expect(screen.getByText("form new")).toBeInTheDocument();
        confirm.mockRestore();
    });
});
