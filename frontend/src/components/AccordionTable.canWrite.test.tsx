import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import AccordionTable from "./AccordionTable";

const props = { data: [{ id: 1, name: "Acme" }], columns: ["name"], loading: false, onDelete: vi.fn(), basePath: "/masters/ports", onToggleBoolean: vi.fn(), onInlineUpdate: vi.fn() };
const renderTable = (extra = {}) => render(<MemoryRouter><AccordionTable {...props} {...extra} /></MemoryRouter>);

describe("AccordionTable write actions", () => {
  it("hides Edit and Delete when canWrite is false", () => {
    renderTable({ canWrite: false });
    expect(screen.getByText("Acme")).toBeInTheDocument();
    expect(screen.queryByTitle("Edit")).not.toBeInTheDocument();
    expect(screen.queryByTitle("Delete")).not.toBeInTheDocument();
  });
  it("shows them by default", () => {
    renderTable();
    expect(screen.getByTitle("Edit")).toBeInTheDocument();
    expect(screen.getByTitle("Delete")).toBeInTheDocument();
  });
});
