import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import WorkspaceShell from "./WorkspaceShell";

const TABS = [{ id: "queues", label: "Work queues" }, { id: "issues", label: "Issues" }, { id: "hidden", label: "Hidden", visible: false }];

const renderShell = (props: Partial<React.ComponentProps<typeof WorkspaceShell>> = {}) =>
    render(<MemoryRouter><WorkspaceShell title="Reconciliation" tabs={TABS} activeTab="queues" {...props}><p>page content</p></WorkspaceShell></MemoryRouter>);

describe("WorkspaceShell tabs (axe aria-valid-attr-value / WCAG 4.1.2)", () => {
    it("exposes the page content as the active tab's panel, so aria-controls resolves", () => {
        renderShell();
        const active = screen.getByRole("tab", { name: "Work queues" });
        const controls = active.getAttribute("aria-controls");
        expect(controls).toBeTruthy();
        const panel = document.getElementById(controls!);
        expect(panel, "active tab must point at an element that exists").not.toBeNull();
        expect(panel).toHaveAttribute("role", "tabpanel");
        expect(panel).toContainElement(screen.getByText("page content"));
        expect(panel).toHaveAttribute("aria-labelledby", active.id);
    });

    it("drops hidden tabs and marks only the active one selected", () => {
        renderShell();
        expect(screen.queryByRole("tab", { name: "Hidden" })).toBeNull();
        expect(screen.getByRole("tab", { name: "Work queues" })).toHaveAttribute("aria-selected", "true");
        expect(screen.getByRole("tab", { name: "Issues" })).toHaveAttribute("aria-selected", "false");
    });

    it("still reports tab changes", async () => {
        const onTabChange = vi.fn();
        renderShell({ onTabChange });
        await userEvent.click(screen.getByRole("tab", { name: "Issues" }));
        expect(onTabChange).toHaveBeenCalledWith("issues");
    });

    it("renders only the content, with no tab strip, when fewer than two tabs are visible", () => {
        renderShell({ tabs: [{ id: "only", label: "Only" }], activeTab: "only" });
        expect(screen.queryByRole("tablist")).toBeNull();
        expect(screen.getByText("page content")).toBeInTheDocument();
    });

    it("renders the content even when no active tab is given", () => {
        renderShell({ activeTab: undefined });
        expect(screen.getByText("page content")).toBeInTheDocument();
    });
});
