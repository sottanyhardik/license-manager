import { describe, expect, it } from "vitest";
import { MASTER_READ_ROLES } from "./masterRoles";

describe("MASTER_READ_ROLES", () => {
  it("covers every module viewer/manager role, so no module user is locked out of the lookups", () => {
    for (const role of ["LICENSE_VIEWER", "TRADE_VIEWER", "BOE_VIEWER", "ALLOTMENT_VIEWER", "INCENTIVE_LICENSE_VIEWER", "REPORT_VIEWER", "LEDGER_MANAGER", "ACCOUNT_ACCESS", "TL_GENERATE", "USER_MANAGER"]) {
      expect(MASTER_READ_ROLES).toContain(role);
    }
  });
  it("has no duplicates and no empty entries", () => {
    expect(new Set(MASTER_READ_ROLES).size).toBe(MASTER_READ_ROLES.length);
    expect(MASTER_READ_ROLES.every(Boolean)).toBe(true);
  });
});
