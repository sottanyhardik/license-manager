import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import DateRangeFilter from "./DateRangeFilter";

const base = { label: "Expiry Date Range", fromValue: "", toValue: "", onFromChange: vi.fn(), onToChange: vi.fn() };

describe("DateRangeFilter accessible names (axe label / WCAG 1.3.1, 4.1.2)", () => {
    it("names both date inputs after the filter, so several date filters on one page stay distinguishable", () => {
        render(<><DateRangeFilter {...base} /><DateRangeFilter {...base} label="Invoice Date Range" /></>);
        expect(screen.getByLabelText("Expiry Date Range from")).toHaveAttribute("type", "date");
        expect(screen.getByLabelText("Expiry Date Range to")).toHaveAttribute("type", "date");
        expect(screen.getByLabelText("Invoice Date Range from")).toBeInTheDocument();
    });

    it("links the visible From/To labels to their inputs even when no ids are passed", async () => {
        render(<DateRangeFilter {...base} />);
        const from = screen.getByLabelText("Expiry Date Range from");
        await userEvent.click(screen.getByText("From"));
        expect(from).toHaveFocus();
        expect(from.id).toBeTruthy();
        expect(screen.getByLabelText("Expiry Date Range to").id).not.toBe(from.id);
    });

    it("keeps caller-supplied ids", () => {
        render(<DateRangeFilter {...base} fromId="my-from" toId="my-to" />);
        expect(screen.getByLabelText("Expiry Date Range from")).toHaveAttribute("id", "my-from");
        expect(screen.getByLabelText("Expiry Date Range to")).toHaveAttribute("id", "my-to");
    });

    it("still reports changes", async () => {
        const onFromChange = vi.fn();
        render(<DateRangeFilter {...base} onFromChange={onFromChange} />);
        await userEvent.type(screen.getByLabelText("Expiry Date Range from"), "2026-12-31");
        expect(onFromChange).toHaveBeenCalled();
    });
});
