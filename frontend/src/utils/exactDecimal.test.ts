import { describe, expect, it } from "vitest";
import { divRound, isPositiveDec, mulRound, parseDec } from "./exactDecimal";

describe("exactDecimal", () => {
    it("rounds half up where float arithmetic drifts", () => {
        expect(mulRound("1.005", "1", 2)).toBe("1.01"); // (1.005).toFixed(2) === "1.00"
        expect(mulRound("0.015", "1", 2)).toBe("0.02");
        expect(mulRound("0.1", "3", 2)).toBe("0.30");
        expect(mulRound("-1.005", "1", 2)).toBe("-1.01");
    });

    it("ceil to 3dp is exact (float gives 2.001 for 2 / 1)", () => {
        expect(divRound("2", "1", 3, "ceil")).toBe("2.000");
        expect(divRound("0.3", "0.1", 3, "ceil")).toBe("3.000"); // 0.3/0.1 = 2.9999999999999996 in float
        expect(divRound("10", "3", 3, "ceil")).toBe("3.334");
    });

    it("divides half-up to 2dp", () => {
        expect(divRound("100", "83.5", 2, "half-up")).toBe("1.20");
        expect(divRound("1", "3", 2, "half-up")).toBe("0.33");
    });

    it("rejects bad input and non-positive divisors", () => {
        expect(mulRound("abc", "1", 2)).toBeNull();
        expect(mulRound("1e3", "1", 2)).toBeNull();
        expect(divRound("1", "0", 2, "ceil")).toBeNull();
        expect(divRound("1", "-2", 2, "ceil")).toBeNull();
        expect(parseDec("")).toBeNull();
        expect(isPositiveDec("0.00")).toBe(false);
        expect(isPositiveDec("0.01")).toBe(true);
    });

    it("keeps large values exact", () => {
        expect(mulRound("12345678901.23", "1000", 2)).toBe("12345678901230.00");
    });
});
