import { describe, expect, it } from "vitest";

import { divRound, mulRound, parseDecimal, roundTo, sumRound } from "./money";

describe("money (exact decimal, backend rounding modes)", () => {
    it("parses plain, signed, exponent and rejects junk", () => {
        expect(parseDecimal("12.50")).toEqual({ n: 1250n, s: 2 });
        expect(parseDecimal(-0.5)).toEqual({ n: -5n, s: 1 });
        expect(parseDecimal("1e-7")).toEqual({ n: 1n, s: 7 });
        for (const bad of ["", " ", "abc", "1.2.3", null, undefined, NaN, Infinity, "-", "."]) expect(parseDecimal(bad)).toBeNull();
    });

    it("HALF_UP matches the backend where float toFixed/Math.round do not", () => {
        expect(roundTo("1.005", 2)).toBe("1.01");            // Number(1.005).toFixed(2) === "1.00"
        expect(roundTo("0.125", 2)).toBe("0.13");
        expect(roundTo("-1.005", 2)).toBe("-1.01");          // away from zero, like ROUND_HALF_UP
        expect(roundTo("2.5", 0)).toBe("3");
    });

    it("UP rounds any remainder away from zero (backend unit price / allocation CIF)", () => {
        expect(roundTo("1.0001", 2, "UP")).toBe("1.01");
        expect(roundTo("1.00", 2, "UP")).toBe("1.00");
        expect(roundTo("-1.0001", 2, "UP")).toBe("-1.01");
        expect(roundTo("1.9999", 2, "DOWN")).toBe("1.99");
    });

    it("mulRound / divRound reproduce the allotment model golden values", () => {
        expect(divRound("2066.75", "234", 3, "UP")).toBe("8.833");           // unit price = cif / qty, ROUND_UP 3dp
        expect(mulRound("8.821", "234", 2, "UP")).toBe("2064.12");           // pair rule: 234 x 8.821 = 2064.114 -> UP
        expect(mulRound("0.335", "3", 2, "UP")).toBe("1.01");                // float gave 1.00
        expect(mulRound("0.335", "3", 2, "HALF_UP")).toBe("1.01");           // 1.005 -> 1.01
        expect(mulRound("10.05", "10", 2, "HALF_UP")).toBe("100.50");
        expect(divRound("1000000", "83.5", 2)).toBe("11976.05");
    });

    it("divRound rejects a zero divisor and bad inputs", () => {
        expect(divRound("1", "0", 2)).toBeNull();
        expect(divRound("x", "2", 2)).toBeNull();
        expect(mulRound("", "2", 2)).toBeNull();
    });

    it("sumRound is exact where float sums drift", () => {
        expect(sumRound(["0.1", "0.2"], 2)).toBe("0.30");
        expect(sumRound([0.1, 0.2, 0.3], 2)).toBe("0.60");
        expect(sumRound(["10.005", "", null, "abc", "1"], 2)).toBe("11.01");  // blanks count as 0
        expect(sumRound([], 2)).toBe("0.00");
        expect(sumRound(["-5", "2.50"], 2)).toBe("-2.50");
    });
});
