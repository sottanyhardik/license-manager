import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";

import LinkTabs from "./LinkTabs";

const tabs = [{ path: "/masters/ports", label: "Ports" }, { path: "/masters/groups", label: "Groups" }];

describe("LinkTabs", () => {
    it("marks the tab whose path matches, including nested create/edit URLs", () => {
        render(<MemoryRouter initialEntries={["/masters/ports/5/edit"]}><LinkTabs label="Master data" tabs={tabs} /></MemoryRouter>);
        expect(screen.getByRole("link", { name: "Ports" })).toHaveAttribute("aria-current", "page");
        expect(screen.getByRole("link", { name: "Groups" })).not.toHaveAttribute("aria-current");
    });
    it("does not treat a path prefix of another segment as active", () => {
        render(<MemoryRouter initialEntries={["/masters/ports-extra"]}><LinkTabs label="Master data" tabs={tabs} /></MemoryRouter>);
        expect(screen.getByRole("link", { name: "Ports" })).not.toHaveAttribute("aria-current");
    });
});
