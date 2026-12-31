import { describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import DataTable from "./DataTable";

const rows = [
    { id: 1, name: "Alpha", total_amount: 1250, is_active: true, created_at: "2025-03-04" },
    { id: 2, name: "Beta", total_amount: 99, is_active: false, created_at: null },
];
const columns = ["name", "total_amount", "is_active"];

describe("DataTable", () => {
    it("renders column-scoped headers, a numeric column aligned right, and an Actions column", () => {
        render(<DataTable data={rows} columns={columns} />);
        expect(screen.getByRole("region", { name: "Data table" })).toHaveAttribute("tabindex", "0");
        expect(screen.getByRole("columnheader", { name: "Name" })).toHaveAttribute("scope", "col");
        expect(screen.getByRole("columnheader", { name: "Total Amount" })).toHaveClass("text-right");
        expect(screen.getByRole("columnheader", { name: "Name" })).not.toHaveClass("text-right");
        expect(screen.getByRole("columnheader", { name: "Actions" })).toBeInTheDocument();
        const cell = screen.getByRole("cell", { name: "1250" });
        expect(cell).toHaveClass("text-right", "tabular-nums");
        expect(cell).toHaveAttribute("data-label", "Total Amount"); // used by the mobile card layout
    });

    it("keeps the mobile card-layout hook on the scroll container", () => {
        render(<DataTable data={rows} columns={columns} />);
        expect(screen.getByRole("region", { name: "Data table" })).toHaveClass("table-responsive-mobile");
    });

    it("shows booleans as Yes/No and null as a dash", () => {
        render(<DataTable data={rows} columns={["is_active", "created_at"]} />);
        expect(screen.getByText("Yes")).toBeInTheDocument();
        expect(screen.getByText("No")).toBeInTheDocument();
        expect(screen.getByText("—")).toBeInTheDocument();
    });

    it("renders the empty state when there is no data", () => {
        render(<DataTable data={[]} columns={columns} />);
        expect(screen.getByText("No records found")).toBeInTheDocument();
        expect(screen.queryByRole("table")).not.toBeInTheDocument();
    });

    it("renders a busy skeleton while loading", () => {
        render(<DataTable data={rows} columns={columns} loading />);
        expect(document.querySelector("table[aria-busy='true']")).toBeInTheDocument();
        expect(screen.queryByText("Alpha")).not.toBeInTheDocument();
    });

    it("calls edit, delete and custom actions with the row, honouring showIf", async () => {
        const user = userEvent.setup();
        const onEdit = vi.fn();
        const onDelete = vi.fn();
        const view = vi.fn();
        render(
            <DataTable
                data={rows}
                columns={columns}
                onEdit={onEdit}
                onDelete={onDelete}
                customActions={[{ label: "View", onClick: view, showIf: (r) => r.id === 2 }]}
            />
        );
        await user.click(screen.getByRole("button", { name: "Edit 1" }));
        await user.click(screen.getByRole("button", { name: "Delete 2" }));
        expect(onEdit).toHaveBeenCalledWith(rows[0]);
        expect(onDelete).toHaveBeenCalledWith(rows[1]);
        expect(screen.getAllByRole("button", { name: "View" })).toHaveLength(1);
        await user.click(screen.getByRole("button", { name: "View" }));
        expect(view).toHaveBeenCalledWith(rows[1]);
    });

    it("applies getRowStyle and customCellRender", () => {
        render(
            <DataTable
                data={rows}
                columns={columns}
                getRowStyle={(r) => (r.id === 2 ? { backgroundColor: "rgb(255, 0, 0)" } : {})}
                customCellRender={{ name: (item, v) => <b>{`#${item.id} ${v}`}</b> }}
            />
        );
        expect(screen.getByText("#1 Alpha")).toBeInTheDocument();
        expect(screen.getByText("#2 Beta").closest("tr")).toHaveStyle({ backgroundColor: "rgb(255, 0, 0)" });
    });

    it("edits a cell inline: Enter saves via onInlineUpdate, Escape cancels", async () => {
        const user = userEvent.setup();
        const onInlineUpdate = vi.fn().mockResolvedValue(undefined);
        render(<DataTable data={rows} columns={columns} inlineEditable={["name"]} onInlineUpdate={onInlineUpdate} />);

        await user.click(screen.getByText("Alpha"));
        const input = screen.getByRole("textbox");
        await user.clear(input);
        await user.type(input, "Gamma{Enter}");
        await waitFor(() => expect(onInlineUpdate).toHaveBeenCalledWith(1, "name", "Gamma"));
        await waitFor(() => expect(screen.queryByRole("textbox")).not.toBeInTheDocument());

        await user.click(screen.getByText("Beta"));
        await user.keyboard("{Escape}");
        expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
        expect(onInlineUpdate).toHaveBeenCalledTimes(1);
    });

    it("toggles an editable boolean cell through onInlineUpdate", async () => {
        const user = userEvent.setup();
        const onInlineUpdate = vi.fn().mockResolvedValue(undefined);
        render(<DataTable data={rows} columns={["is_active"]} inlineEditable={["is_active"]} onInlineUpdate={onInlineUpdate} />);
        const firstRow = screen.getAllByRole("row")[1];
        await user.click(within(firstRow).getAllByRole("cell")[0]);
        expect(onInlineUpdate).toHaveBeenCalledWith(1, "is_active", false);
    });
});
