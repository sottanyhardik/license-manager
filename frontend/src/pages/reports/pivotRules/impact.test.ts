import { describe, expect, it } from "vitest";
import { apiErrorText, columnLabel, describeImpact } from "./impact";

const impact = (over = {}) => ({ scanned_lines: 4027, scanned_licences: 287, moved_lines: 0, moved_licences: 0, truncated: false, moves: [], ...over });

describe("impact helpers", () => {
    it("says when nothing moves", () => expect(describeImpact(impact())).toBe("No DFIA would move (checked 287 DFIAs)."));
    it("counts moved lines and DFIAs with singular and plural forms", () => {
        expect(describeImpact(impact({ moved_lines: 131, moved_licences: 102 }))).toBe("131 lines in 102 DFIAs would change pivot column.");
        expect(describeImpact(impact({ moved_lines: 1, moved_licences: 1 }))).toBe("1 line in 1 DFIA would change pivot column.");
    });
    it("names the unclassified column", () => { expect(columnLabel(null)).toBe("Unclassified"); expect(columnLabel("PKO")).toBe("PKO"); });
    it("flattens server validation errors", () => {
        expect(apiErrorText({ response: { data: { condition: ["Bad.", "Worse."], id: "Rule not found." } } }, "x")).toBe("condition: Bad. Worse. · id: Rule not found.");
        expect(apiErrorText({}, "fallback")).toBe("fallback");
    });
});
