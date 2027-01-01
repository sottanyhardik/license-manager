import { describe, expect, it } from "vitest";
import { activeNavPath, visibleNavSections } from "./navConfig";

const as = (roles: string[], admin = false) => visibleNavSections((r) => r.some((x) => roles.includes(x)), admin);
const labels = (roles: string[], admin = false) => as(roles, admin).map((s) => s.label);

describe("navConfig", () => {
    it("shows only sections the roles can enter; Exports/DGFT never appear", () => {
        expect(labels(["LICENSE_VIEWER"])).toEqual(["Licenses", "Masters", "Settings"]);
        expect(labels(["LICENSE_MANAGER", "BOE_MANAGER", "REPORT_VIEWER"])).not.toContain("Exports");
    });
    it("gives a trade viewer one Reconciliation entry that opens the read-only tab", () => {
        const items = as(["TRADE_VIEWER"]).find((s) => s.id === "reconciliation")!.items.map((i) => i.label);
        expect(items).toEqual(["Reconciliation"]);
        expect(as(["TRADE_VIEWER"]).find((x) => x.id === "reconciliation")!.items[0].href).toBe("/reconciliation-issues");
        expect(as(["BOE_MANAGER"]).find((x) => x.id === "reconciliation")!.items[0].href).toBe("/reconciliation");
    });
    it("highlights the one Reconciliation entry on either URL", () => {
        const s = as(["BOE_MANAGER"]);
        expect(activeNavPath("/reconciliation-issues", s)).toBe("/reconciliation");
        expect(activeNavPath("/reconciliation", s)).toBe("/reconciliation");
    });
    it("gates user admin pages on adminOnly", () => {
        const settings = (admin: boolean) => as([], admin).find((s) => s.id === "settings")!.items.map((i) => i.label);
        expect(settings(false)).toEqual(["Profile"]);
        expect(settings(true)).toEqual(["Users & Roles", "Activity Log", "Profile"]);
    });
    it("highlights only the longest matching entry", () => {
        const s = as(["LICENSE_MANAGER", "REPORT_VIEWER"]);
        expect(activeNavPath("/license-ledger/download-requests/5", s)).toBe("/license-ledger/download-requests");
        expect(activeNavPath("/license-ledger/12", s)).toBe("/license-ledger");
        expect(activeNavPath("/nowhere", s)).toBeUndefined();
    });
});
