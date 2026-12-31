import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

import PageHeader from "./PageHeader";

const renderHeader = (ui: React.ReactElement) => render(<MemoryRouter>{ui}</MemoryRouter>);

describe("PageHeader breadcrumbs", () => {
    it("renders a labelled trail: parents link, the last item is the current page", () => {
        renderHeader(
            <PageHeader title="Edit user access" breadcrumbs={[{ label: "Admin" }, { label: "Users", to: "/admin/users" }, { label: "Edit user" }]} />
        );
        const nav = screen.getByRole("navigation", { name: "Breadcrumb" });
        expect(screen.getByRole("link", { name: "Users" })).toHaveAttribute("href", "/admin/users");
        expect(screen.queryByRole("link", { name: "Admin" })).not.toBeInTheDocument(); // no route: plain text
        expect(nav.querySelector("[aria-current='page']")).toHaveTextContent("Edit user");
        expect(screen.getByRole("heading", { level: 1, name: "Edit user access" })).toBeInTheDocument();
    });

    it("never links the last item, even when it has a path", () => {
        renderHeader(<PageHeader breadcrumbs={[{ label: "Home", to: "/" }, { label: "Trades", to: "/trades" }]} title="Trades" />);
        expect(screen.getByRole("link", { name: "Home" })).toBeInTheDocument();
        expect(screen.queryByRole("link", { name: "Trades" })).not.toBeInTheDocument();
    });

    it("keeps pretitle working for pages not yet migrated", () => {
        renderHeader(<PageHeader pretitle="Reports" title="Item Report" />);
        expect(screen.getByText("Reports")).toBeInTheDocument();
        expect(screen.queryByRole("navigation", { name: "Breadcrumb" })).not.toBeInTheDocument();
    });
});
