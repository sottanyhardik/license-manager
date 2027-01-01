import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import GenericMasterCards from "./GenericMasterCards";

const props = { loading: false, data: [{ id: 1, name: "Acme" }], metadata: { list_display: ["name"] }, entityName: "companies", filterParams: {}, currentPage: 1, pageSize: 25, navigate: vi.fn(), onDelete: vi.fn() };

describe("GenericMasterCards write actions", () => {
  it("hides Edit and Delete when canWrite is false", () => {
    render(<GenericMasterCards {...props} canWrite={false} />);
    expect(screen.queryByTitle("Edit")).not.toBeInTheDocument();
    expect(screen.queryByTitle("Delete")).not.toBeInTheDocument();
  });
  it("shows them by default", () => {
    render(<GenericMasterCards {...props} />);
    expect(screen.getByTitle("Edit")).toBeInTheDocument();
    expect(screen.getByTitle("Delete")).toBeInTheDocument();
  });
});
