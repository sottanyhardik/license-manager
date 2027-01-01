import { renderHook } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { usePageTitle } from "./usePageTitle";

const titleAt = (path: string) => {
    renderHook(() => usePageTitle(), { wrapper: ({ children }) => <MemoryRouter initialEntries={[path]}>{children}</MemoryRouter> });
    return document.title;
};

describe("usePageTitle", () => {
    it.each([
        ["/licenses/12/overview", "License Overview"],
        ["/planning", "Auto Plan"],
        ["/reconciliation", "Reconciliation"],
        ["/reconciliation-issues", "Reconciliation Issues"],
        ["/reports", "Reports"],
        ["/reports/license-purchase-profit", "Purchase & Profit Report"],
        ["/admin/users", "Users & Roles"],
        ["/admin/users/create", "Create User"],
        ["/admin/users/5/edit", "Users & Roles"],
        ["/admin/activity-log", "Activity Log"],
    ])("%s has a specific title", (path, title) => {
        expect(titleAt(path)).toBe(`${title} | License Manager`);
    });
});
