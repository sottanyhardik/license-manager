import { describe, expect, it } from "vitest";
import { computeIncentiveAmount, computeLineAmount } from "./tradeFormHelpers";

// Expected values match backend LicenseTradeLine/IncentiveTradeLine.compute_amount (ROUND_HALF_UP).
describe("trade line amount preview (decimal math, mirrors server)", () => {
    it("QTY bills all 3 rate decimals", () => {
        expect(computeLineAmount({ mode: "QTY", qty_kg: 1000, rate_inr_per_kg: 10.555 })).toBe("10555.00");
    });
    it("QTY has no float drift", () => {
        expect(computeLineAmount({ mode: "QTY", qty_kg: 0.1, rate_inr_per_kg: 0.003 })).toBe("0.00");
        expect(computeLineAmount({ mode: "QTY", qty_kg: 1.005, rate_inr_per_kg: 1 })).toBe("1.01");
    });
    it("CIF/FOB % use exact decimals and round half up", () => {
        expect(computeLineAmount({ mode: "CIF_INR", cif_inr: 1.15, pct: 10 })).toBe("0.12");
        expect(computeLineAmount({ mode: "FOB_INR", fob_inr: 100000, pct: 2.5 })).toBe("2500.00");
    });
    it("incentive amount and empty input", () => {
        expect(computeIncentiveAmount(1234567.89, 0.675)).toBe("8333.33");
        expect(computeIncentiveAmount("", undefined)).toBe("0.00");
    });
});

describe("NestedFieldArray amount parity (audit 3.1)", () => {
    it("uses the same half-up result as the backend for 10.05 x 10%", () => {
        expect(computeLineAmount({ mode: "CIF_INR", cif_inr: 10.05, pct: 10 })).toBe("1.01");
    });
});
