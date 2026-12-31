import { describe, expect, it } from "vitest";

import { LICENSE_OVERVIEW_ROLES, REPORT_ROLES } from "./authorizationRoles";

describe("REPORT_ROLES", () => {
    it("matches the backend ReportPermission read policy", () => {
        expect(REPORT_ROLES).toEqual([
            "REPORT_VIEWER",
            "LICENSE_MANAGER",
            "TRADE_MANAGER",
            "ALLOTMENT_MANAGER",
            "BOE_MANAGER",
            "INCENTIVE_LICENSE_MANAGER",
        ]);
    });
});

describe("LICENSE_OVERVIEW_ROLES", () => {
    it("matches the licence API read policy and excludes BOE roles (DEF-010)", () => {
        expect(LICENSE_OVERVIEW_ROLES).toEqual(["LICENSE_MANAGER", "LICENSE_VIEWER", "TRADE_MANAGER", "TRADE_VIEWER"]);
        expect(LICENSE_OVERVIEW_ROLES).not.toContain("BOE_MANAGER");
        expect(LICENSE_OVERVIEW_ROLES).not.toContain("BOE_VIEWER");
    });
});
