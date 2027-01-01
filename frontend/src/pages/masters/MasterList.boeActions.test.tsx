import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthContext } from "../../context/AuthContext";

// One BOE with no product name and an item flagged as a dispute, so every gated action would render for a manager.
const META = {
  results: [{ id: 5, bill_of_entry_number: "BOE-5", bill_of_entry_date: "2026-12-01", port_name: "Nhava Sheva", product_name: "", total_inr: "100", total_fc: "1", total_quantity: "1", unit_price: "1", item_details: [{ id: 1, license_number: "L1", is_dispute: true, dispute_reason: "x" }] }],
  list_display: [], form_fields: [], search_fields: [], filter_fields: [], filter_config: {}, ordering_fields: [],
  nested_field_defs: {}, nested_list_display: {}, field_meta: {}, default_filters: {}, inline_editable: [],
  current_page: 1, total_pages: 1, page_size: 25, has_next: false, has_previous: false, count: 1,
};
vi.mock("../../api/axios", () => ({ default: { get: vi.fn(() => Promise.resolve({ data: META })), post: vi.fn(), patch: vi.fn(), put: vi.fn(), delete: vi.fn() } }));
vi.mock("../../services/api", () => ({ boeApi: { fetchBOEList: vi.fn(() => Promise.resolve(META)) }, masterApi: {}, licenseApi: {}, allotmentApi: {} }));

import MasterList from "./MasterList";

function renderBoe(roles: string[]) {
  const has = (r: string) => roles.includes(r);
  const auth = { user: { id: 1, roles }, loading: false, hasRole: has, hasAnyRole: (rs: string[]) => rs.some(has), isSuperAdmin: () => false, canManageUsers: () => false };
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <AuthContext.Provider value={auth as never}>
        <MemoryRouter initialEntries={["/bill-of-entries"]}>
          <Routes><Route path="/bill-of-entries/*" element={<MasterList workspace={{ createHref: "/bill-of-entries/create", openEdit: vi.fn(), openView: vi.fn() }} />} /></Routes>
        </MemoryRouter>
      </AuthContext.Provider>
    </QueryClientProvider>,
  );
}

describe("BOE card write actions follow BOE_MANAGER", () => {
  beforeEach(() => vi.clearAllMocks());

  it("hides Merge BOE, Update Product Name and Resolve Dispute from a BOE viewer", async () => {
    renderBoe(["BOE_VIEWER"]);
    await screen.findByText("BOE-5");
    for (const name of [/merge boe/i, /update product name/i, /resolve dispute/i, /^edit$/i, /^delete$/i, /fetch all/i]) {
      expect(screen.queryByRole("button", { name })).not.toBeInTheDocument();
    }
  });

  it("shows them to a BOE manager", async () => {
    renderBoe(["BOE_MANAGER"]);
    await screen.findByText("BOE-5");
    for (const name of [/merge boe/i, /update product name/i, /resolve dispute/i, /fetch all/i]) {
      expect(await screen.findByRole("button", { name })).toBeInTheDocument();
    }
  });
});
