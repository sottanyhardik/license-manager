import { describe, it, expect, vi, beforeAll, beforeEach } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";

import MasterForm from "./MasterForm";
import api from "../../api/axios";

const COMPANY_META = {
  form_fields: ["name", "email", "is_active"],
  fields: ["name", "email", "is_active"],
  nested_field_defs: {},
  field_meta: {
    name: { label: "Name", required: true, default: "Default Company" },
    email: { label: "Email", type: "email" },
    is_active: { label: "Active", type: "boolean", default: true },
  },
};

vi.mock("../../api/axios", () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
    patch: vi.fn(),
    put: vi.fn(),
    delete: vi.fn(),
  },
}));

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
    info: vi.fn(),
  },
}));

vi.mock("./LicenseParsePanel", () => ({
  default: () => null,
}));

vi.mock("./BoeParsePanel", () => ({
  default: () => null,
}));

vi.mock("./NestedFieldArray", () => ({
  default: () => null,
}));

vi.mock("../../utils/documentDownload", () => ({
  openDocument: vi.fn(),
  toProtectedMediaPath: (path: string) => path,
}));

function renderAt(path: string) {
  const masterForm = (
    <MasterForm
      entityName={undefined}
      recordId={undefined}
      onClose={undefined}
      onSuccess={undefined}
    />
  );

  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/masters/:entity/create" element={masterForm} />
        <Route path="/masters/:entity/:id/edit" element={masterForm} />
        <Route path="/masters/:entity" element={<div>Companies list</div>} />
      </Routes>
    </MemoryRouter>,
  );
}

function fieldControl(label: string) {
  const labelNode = screen.getByText(label);
  const wrapper = labelNode.closest("div");
  const control = wrapper?.querySelector("input, textarea");

  if (!control) {
    throw new Error(`No form control found for ${label}`);
  }

  return control as HTMLInputElement | HTMLTextAreaElement;
}

describe("MasterForm smoke", () => {
  beforeAll(() => {
    globalThis.ResizeObserver =
      globalThis.ResizeObserver ??
      class ResizeObserver {
        observe() {}
        unobserve() {}
        disconnect() {}
      };
  });

  beforeEach(() => {
    vi.clearAllMocks();
    sessionStorage.clear();
    (api.get as ReturnType<typeof vi.fn>).mockResolvedValue({ data: COMPANY_META });
    (api.post as ReturnType<typeof vi.fn>).mockResolvedValue({ data: { id: 12 } });
    (api.patch as ReturnType<typeof vi.fn>).mockResolvedValue({ data: { id: 12 } });
  });

  it("creates a generic master record from metadata defaults", async () => {
    const user = userEvent.setup();

    renderAt("/masters/companies/create");

    expect(await screen.findByText(/New\s+Companies/)).toBeInTheDocument();
    expect(screen.getByText("Create a new record")).toBeInTheDocument();
    expect(fieldControl("Name")).toHaveValue("Default Company");
    expect(screen.getByText("Yes")).toBeInTheDocument();

    await user.clear(fieldControl("Name"));
    await user.type(fieldControl("Name"), "Acme Exports");
    await user.type(fieldControl("Email"), "ops@acme.test");
    await user.click(screen.getByRole("button", { name: /create/i }));

    await waitFor(() => {
      expect(api.post).toHaveBeenCalledWith("masters/companies/", {
        name: "Acme Exports",
        email: "ops@acme.test",
        is_active: true,
      });
    });

    expect(await screen.findByText("Companies list")).toBeInTheDocument();
  });

  it("keeps the manual BOE form available when metadata has no form fields", async () => {
    (api.get as ReturnType<typeof vi.fn>).mockResolvedValueOnce({ data: {} });
    renderAt("/masters/bill-of-entries/create");

    expect(await screen.findByText(/New\s+Bill Of Entries/)).toBeInTheDocument();
    expect(screen.getByLabelText(/bill of entry number/i)).toBeInTheDocument();
    expect(screen.getByText(/^company$/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/invoice no/i)).toBeInTheDocument();
  });

  it("loads and updates an existing generic master record", async () => {
    const user = userEvent.setup();
    (api.get as ReturnType<typeof vi.fn>)
      .mockResolvedValueOnce({ data: COMPANY_META })
      .mockResolvedValueOnce({
        data: {
          id: 12,
          name: "Existing Company",
          email: "old@example.test",
          is_active: false,
          created_on: "2026-01-01T00:00:00Z",
          modified_on: "2026-01-02T00:00:00Z",
        },
      });

    renderAt("/masters/companies/12/edit");

    expect(await screen.findByText(/Edit\s+Companies/)).toBeInTheDocument();
    expect(screen.getByText("Update existing record")).toBeInTheDocument();

    await waitFor(() => expect(fieldControl("Name")).toHaveValue("Existing Company"));
    expect(screen.getByText("No")).toBeInTheDocument();

    await user.clear(fieldControl("Email"));
    await user.type(fieldControl("Email"), "new@example.test");
    await user.click(screen.getByRole("button", { name: /update/i }));

    await waitFor(() => {
      expect(api.patch).toHaveBeenCalledWith("masters/companies/12/", {
        id: 12,
        name: "Existing Company",
        email: "new@example.test",
        is_active: false,
      });
    });

    const list = await screen.findByText("Companies list");
    expect(within(list.parentElement as HTMLElement).getByText("Companies list")).toBeInTheDocument();
  });

  it("renders the licence nested sections as a real ARIA tablist wired to a tabpanel (axe aria-required-parent / list)", async () => {
    const user = userEvent.setup();
    (api.get as ReturnType<typeof vi.fn>).mockResolvedValue({
      data: {
        form_fields: ["license_number"],
        fields: ["license_number"],
        nested_field_defs: { export_license: [{ name: "description" }], import_license: [{ name: "description" }] },
        field_meta: { license_number: { label: "Licence number" } },
      },
    });

    renderAt("/masters/licenses/create");

    const tablist = await screen.findByRole("tablist");
    expect(tablist.tagName).not.toBe("UL");
    const tabs = within(tablist).getAllByRole("tab");
    expect(tabs.map((t) => t.textContent?.replace(/\d+$/, "").trim())).toEqual(["Export Items", "Import Items"]);
    expect(tabs[0]).toHaveAttribute("aria-selected", "true");
    expect(tabs[0]).toHaveAttribute("tabindex", "0");
    expect(tabs[1]).toHaveAttribute("tabindex", "-1");

    const panel = document.getElementById(tabs[0].getAttribute("aria-controls") as string);
    expect(panel, "aria-controls must resolve to an element").not.toBeNull();
    expect(panel).toHaveAttribute("role", "tabpanel");
    expect(panel).toHaveAttribute("aria-labelledby", tabs[0].id);
    expect(tablist.querySelector("li")).toBeNull();

    tabs[0].focus();
    await user.keyboard("{ArrowRight}");
    expect(tabs[1]).toHaveAttribute("aria-selected", "true");
    expect(tabs[1]).toHaveFocus();
    await user.keyboard("{Home}");
    expect(tabs[0]).toHaveAttribute("aria-selected", "true");
    await user.keyboard("{End}");
    expect(tabs[1]).toHaveAttribute("aria-selected", "true");
  });
});
