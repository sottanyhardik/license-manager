import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthContext } from "../../context/AuthContext";

// Minimal metadata shape the list view expects from the API.
const META = {
  results: [],
  list_display: ["name"],
  form_fields: [],
  search_fields: ["name"],
  filter_fields: [],
  filter_config: {},
  ordering_fields: [],
  nested_field_defs: {},
  nested_list_display: {},
  field_meta: {},
  default_filters: {},
  inline_editable: [],
  current_page: 1,
  total_pages: 1,
  page_size: 25,
  has_next: false,
  has_previous: false,
};

// Mock the shared axios instance: every GET resolves the empty-but-valid metadata.
vi.mock("../../api/axios", () => ({
  default: {
    get: vi.fn(() => Promise.resolve({ data: META })),
    post: vi.fn(() => Promise.resolve({ data: {} })),
    patch: vi.fn(() => Promise.resolve({ data: {} })),
    put: vi.fn(() => Promise.resolve({ data: {} })),
    delete: vi.fn(() => Promise.resolve({ data: {} })),
  },
}));

// Mock the dedicated API services (only boeApi is used, for bill-of-entries).
vi.mock("../../services/api", () => ({
  boeApi: { fetchBOEList: vi.fn(() => Promise.resolve(META)) },
  masterApi: {},
  licenseApi: {},
  allotmentApi: {},
}));

import MasterWorkspace from "./MasterWorkspace";

const authValue = {
  user: { id: 1, username: "t", is_superuser: true, roles: [] },
  loading: false,
  loginSuccess: vi.fn(),
  logout: vi.fn(),
  hasRole: () => true,
  hasAnyRole: () => true,
  isSuperAdmin: () => true,
  canManageUsers: () => true,
};


function renderAt(path: string, auth: object = authValue) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <AuthContext.Provider value={auth as never}>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route path="/masters/:entity/*" element={<MasterWorkspace />} />
            <Route path="/403" element={<div>forbidden</div>} />
          </Routes>
        </MemoryRouter>
      </AuthContext.Provider>
    </QueryClientProvider>,
  );
}

describe("MasterWorkspace", () => {
  beforeEach(() => vi.clearAllMocks());

  it("opens the create drawer from /masters/:entity/create over the list", async () => {
    renderAt("/masters/companies/create");
    expect(await screen.findByText("New Company")).toBeInTheDocument();
  });

  it("sends non-admins away from create/edit", async () => {
    renderAt("/masters/companies/5/edit", { ...authValue, hasAnyRole: () => false });
    expect(await screen.findByText("forbidden")).toBeInTheDocument();
  });

  it("hides the Companies tab from a role the API would 403 on companies (e.g. LEDGER_MANAGER)", async () => {
    const roles = ["LEDGER_MANAGER"];
    const has = (rs: string[]) => rs.some((r) => roles.includes(r));
    renderAt("/masters/ports", { ...authValue, user: { id: 2, roles }, hasAnyRole: has, hasRole: (r: string) => roles.includes(r), isSuperAdmin: () => false });
    expect(await screen.findByRole("link", { name: "Ports" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Companies" })).not.toBeInTheDocument();
  });

  it("shows the Companies tab to a company reader", async () => {
    const roles = ["LICENSE_VIEWER"];
    const has = (rs: string[]) => rs.some((r) => roles.includes(r));
    renderAt("/masters/ports", { ...authValue, user: { id: 3, roles }, hasAnyRole: has, hasRole: (r: string) => roles.includes(r), isSuperAdmin: () => false });
    expect(await screen.findByRole("link", { name: "Companies" })).toBeInTheDocument();
  });

  it("opens the read-only details drawer at /masters/:entity/:id instead of redirecting", async () => {
    renderAt("/masters/companies/5");
    expect(await screen.findByText(/company details/i)).toBeInTheDocument();
  });
});
