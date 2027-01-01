import { describe, it, expect, vi } from "vitest";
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
import api from "../../api/axios";

function renderAt(path: string, roles: string[], recordId = "999") {
  const has = (r: string) => roles.includes(r);
  const auth = { user: { id: 1, roles }, loading: false, hasRole: has, hasAnyRole: (rs: string[]) => rs.some(has), isSuperAdmin: () => false, canManageUsers: () => false };
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <AuthContext.Provider value={auth as never}>
        <MemoryRouter initialEntries={[path]}>
          <Routes><Route path="/bill-of-entries/*" element={<MasterList workspace={{ createHref: "/bill-of-entries/create", openEdit: vi.fn(), openView: vi.fn(), onOpenRecord: vi.fn(), mode: "view", recordId }} />} /></Routes>
        </MemoryRouter>
      </AuthContext.Provider>
    </QueryClientProvider>,
  );
}

describe("details drawer deep link", () => {
  it("fetches a record that is not on the loaded page", async () => {
    (api.get as ReturnType<typeof vi.fn>).mockImplementation((url: string) =>
      Promise.resolve({ data: url === "bill-of-entries/999/" ? { id: 999, bill_of_entry_number: "DEEP-999" } : META }));
    renderAt("/bill-of-entries/999", ["BOE_VIEWER"]);
    expect(await screen.findByText("DEEP-999")).toBeInTheDocument();
    expect(screen.queryByText(/not on the current page/i)).not.toBeInTheDocument();
  });

  it("does not fetch by id when the record is already on the loaded page", async () => {
    (api.get as ReturnType<typeof vi.fn>).mockReset().mockImplementation(() => Promise.resolve({ data: META }));
    renderAt("/bill-of-entries/5", ["BOE_VIEWER"], "5");
    expect((await screen.findAllByText("BOE-5")).length).toBeGreaterThan(0);
    expect((api.get as ReturnType<typeof vi.fn>).mock.calls.some(([u]) => u === "bill-of-entries/5/")).toBe(false);
  });

  it("says the record is not found or not accessible when the fetch fails (404/403)", async () => {
    (api.get as ReturnType<typeof vi.fn>).mockReset().mockImplementation((url: string) =>
      url === "bill-of-entries/999/" ? Promise.reject({ response: { status: 404 } }) : Promise.resolve({ data: META }));
    renderAt("/bill-of-entries/999", ["BOE_VIEWER"]);
    expect(await screen.findByText(/not found or not accessible/i)).toBeInTheDocument();
    expect(screen.queryByText(/not on the current page/i)).not.toBeInTheDocument();
  });
});

describe("details drawer fields", () => {
  it("never shows the internal id row, even when list_display includes it", async () => {
    (api.get as ReturnType<typeof vi.fn>).mockImplementation((url: string) =>
      Promise.resolve({ data: url === "bill-of-entries/999/" ? { id: 999, bill_of_entry_number: "DEEP-999" } : { ...META, list_display: ["id", "bill_of_entry_number"] } }));
    renderAt("/bill-of-entries/999", ["BOE_VIEWER"]);
    await screen.findByText("DEEP-999");
    expect(screen.queryByText("Id")).not.toBeInTheDocument();
  });
});
