import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router-dom";
import { describe, expect, it } from "vitest";

import FilterTabs from "./FilterTabs";

const Where = () => <output data-testid="q">{useLocation().search}</output>;
const tabs = [{ value: "", label: "All" }, { value: "PURCHASE", label: "Purchase" }, { value: "SALE", label: "Sale" }];
const setup = (url: string) => render(
    <MemoryRouter initialEntries={[url]}><FilterTabs label="Direction" param="direction" tabs={tabs} defaultValue="" /><Where /></MemoryRouter>,
);

describe("FilterTabs", () => {
    it("selects the tab for the URL value, or the default when the param is absent", () => {
        setup("/t?direction=SALE");
        expect(screen.getByRole("tab", { name: "Sale" })).toHaveAttribute("aria-selected", "true");
    });
    it("writes the value, keeps other params, drops page, and removes the param for an empty value", async () => {
        const user = userEvent.setup();
        setup("/t?ordering=-d&page=3");
        expect(screen.getByRole("tab", { name: "All" })).toHaveAttribute("aria-selected", "true");
        await user.click(screen.getByRole("tab", { name: "Purchase" }));
        expect(screen.getByTestId("q")).toHaveTextContent("?ordering=-d&direction=PURCHASE");
        await user.click(screen.getByRole("tab", { name: "All" }));
        expect(screen.getByTestId("q")).toHaveTextContent("?ordering=-d");
    });
});
