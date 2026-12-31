import { describe, it, expect, vi, beforeEach } from "vitest";
import userEvent from "@testing-library/user-event";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthContext } from "../../context/AuthContext";

const META = {
  results: [{ id: 7, license_number: "INC-7", port_name: "Nhava Sheva", is_active: true }],
  list_display: [], form_fields: [], search_fields: [], filter_fields: [], filter_config: {}, ordering_fields: [],
  nested_field_defs: {}, nested_list_display: {}, field_meta: {}, default_filters: {}, inline_editable: [],
  current_page: 1, total_pages: 1, page_size: 25, has_next: false, has_previous: false, count: 1,
};
vi.mock("../../api/axios", () => ({
  default: { get: vi.fn(() => Promise.resolve({ data: META })), post: vi.fn(), patch: vi.fn(), put: vi.fn(), delete: vi.fn() },
}));
vi.mock("../../services/api", () => ({ boeApi: { fetchBOEList: vi.fn(() => Promise.resolve(META)) }, masterApi: {}, licenseApi: {}, allotmentApi: {} }));
// The drawer form only needs to report dirty; the real form is covered by MasterForm tests.
vi.mock("./MasterForm", () => ({
  default: ({ onDirtyChange }: { onDirtyChange?: (d: boolean) => void }) => <button onClick={() => onDirtyChange?.(true)}>edit field</button>,
}));

import MasterList, { type MasterListWorkspace } from "./MasterList";

const auth = { user: { id: 1, roles: [] }, loading: false, hasRole: () => true, hasAnyRole: () => true, isSuperAdmin: () => true, canManageUsers: () => true };

function renderList(path: string, workspace: MasterListWorkspace, base = "/incentive-licenses") {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <AuthContext.Provider value={auth as never}>
        <MemoryRouter initialEntries={[path]}>
          <Routes><Route path={`${base}/*`} element={<MasterList workspace={workspace} />} /></Routes>
        </MemoryRouter>
      </AuthContext.Provider>
    </QueryClientProvider>,
  );
}

const ws = (over: Partial<MasterListWorkspace> = {}): MasterListWorkspace => ({
  createHref: "/incentive-licenses/create?page=2", openEdit: vi.fn(), openView: vi.fn(), ...over,
});

describe("MasterList workspace hooks", () => {
  beforeEach(() => vi.clearAllMocks());

  it("Add New goes to the workspace create URL with the current query", async () => {
    renderList("/incentive-licenses?page=2", ws());
    await screen.findByText("INC-7");
    expect(screen.getByRole("link", { name: /add new/i })).toHaveAttribute("href", "/incentive-licenses/create?page=2");
  });

  it("row Details calls onOpenRecord", async () => {
    const onOpenRecord = vi.fn();
    renderList("/incentive-licenses", ws({ onOpenRecord }));
    await userEvent.click(await screen.findByRole("button", { name: /details/i }));
    expect(onOpenRecord).toHaveBeenCalledWith(7);
  });

  it("view mode shows a read-only details drawer built from the loaded row", async () => {
    const close = vi.fn();
    renderList("/incentive-licenses/7", ws({ onOpenRecord: vi.fn(), mode: "view", recordId: "7", close }));
    const dialog = await screen.findByRole("dialog", { name: /details/i });
    await waitFor(() => expect(dialog).toHaveTextContent("Nhava Sheva"));
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(close).toHaveBeenCalled());
  });

  it("a dirty create/edit drawer asks before closing", async () => {
    const close = vi.fn();
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    renderList("/allotments/create", ws({ createHref: "/allotments/create", mode: "create", close }), "/allotments");
    await userEvent.click(await screen.findByRole("button", { name: "edit field" }));
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(confirm).toHaveBeenCalled());
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    confirm.mockRestore();
  });
});
