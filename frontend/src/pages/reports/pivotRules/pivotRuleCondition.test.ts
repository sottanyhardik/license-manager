import { describe, expect, it } from "vitest";
import { asGroup, cleanCondition, describeCondition } from "./pivotRuleCondition";

const labels = { hsn_prefix: "HSN starts with", text_any: "Description contains (any)" };

describe("pivot rule condition helpers", () => {
    it("reads a tree in plain English", () => {
        const tree = {
            operator: "AND" as const,
            conditions: [
                { operator: "OR" as const, conditions: [{ op: "hsn_prefix", value: ["1513"] }, { op: "text_any", value: ["1513", "PKO"] }] },
                { operator: "NOT" as const, conditions: [{ op: "text_any", value: ["1509"] }] },
            ],
        };
        expect(describeCondition(tree, labels)).toBe(
            "((hsn starts with “1513” or description contains (any) “1513” or “PKO”) and not (description contains (any) “1509”))",
        );
    });

    it("says an empty group matches nothing and keeps an always leaf", () => {
        expect(describeCondition({ operator: "AND", conditions: [] }, labels)).toBe("never");
        expect(describeCondition({ op: "always" }, labels)).toBe("always");
    });

    it("wraps a lone leaf and trims blank values before saving", () => {
        expect(asGroup({ op: "hsn_prefix", value: ["1"] })).toEqual({ operator: "AND", conditions: [{ op: "hsn_prefix", value: ["1"] }] });
        expect(cleanCondition({ op: "text_any", value: [" a ", "", "  "] })).toEqual({ op: "text_any", value: ["a"] });
    });
});
