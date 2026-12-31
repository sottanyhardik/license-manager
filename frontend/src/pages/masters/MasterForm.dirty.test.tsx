import { describe, it, expect, vi, beforeAll, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { MemoryRouter } from "react-router-dom";

import MasterForm from "./MasterForm";
import api from "../../api/axios";

const META = {
  form_fields: ["name", "email"],
  fields: ["name", "email"],
  nested_field_defs: {},
  field_meta: { name: { label: "Name", required: true }, email: { label: "Email", type: "email" } },
};

vi.mock("../../api/axios", () => ({ default: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), put: vi.fn(), delete: vi.fn() } }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() } }));
vi.mock("./LicenseParsePanel", () => ({ default: () => null }));
vi.mock("./BoeParsePanel", () => ({ default: () => null }));
vi.mock("./NestedFieldArray", () => ({ default: () => null }));
vi.mock("../../utils/documentDownload", () => ({ openDocument: vi.fn(), toProtectedMediaPath: (p: string) => p }));

// Mirrors MasterList: the parent stores the dirty flag in state, so the first report re-renders it.
function Parent({ onDirty }: { onDirty: (d: boolean) => void }) {
  const [dirty, setDirty] = useState(false);
  return (
    <>
      <span data-testid="dirty">{String(dirty)}</span>
      <MasterForm isModal entityName="companies" recordId={undefined} onDirtyChange={(d: boolean) => { onDirty(d); setDirty(d); }} />
    </>
  );
}

describe("MasterForm dirty signal", () => {
  beforeAll(() => {
    globalThis.ResizeObserver = globalThis.ResizeObserver ?? class { observe() {} unobserve() {} disconnect() {} };
  });
  beforeEach(() => {
    vi.clearAllMocks();
    (api.get as ReturnType<typeof vi.fn>).mockResolvedValue({ data: META });
  });

  it("keeps the first typed character and reports dirty once", async () => {
    const onDirty = vi.fn();
    const user = userEvent.setup();
    render(<MemoryRouter><Parent onDirty={onDirty} /></MemoryRouter>);

    const email = (await screen.findByText("Email")).closest("div")!.querySelector("input") as HTMLInputElement;
    await user.type(email, "ab@c.test");

    expect(email).toHaveValue("ab@c.test"); // the first keystroke used to be reverted by the parent re-render
    await waitFor(() => expect(screen.getByTestId("dirty")).toHaveTextContent("true"));
    expect(onDirty.mock.calls.filter(([d]) => d === true)).toHaveLength(1);
  });
});
