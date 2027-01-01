import { describe, expect, it } from "vitest";
import { apiErrorText, columnLabel, describeImpact, describeLayout } from "./impact";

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

    describe("describeLayout", () => {
        const layout = (over = {}) => ({ changed: true, moved_columns: 0, scanned_licences: 287, norms: [], norm_order_before: ["A", "B"], norm_order_after: ["A", "B"], ...over });
        it("says when no column changes position", () => expect(describeLayout(layout({ changed: false }))).toBe("No pivot column would change position (checked 287 DFIAs)."));
        it("counts moved columns and reordered blocks", () => {
            expect(describeLayout(layout({ moved_columns: 3, norms: [{ norm: "E126", before: [], after: [], moved: [] }] }))).toBe("3 columns in 1 norm would change position.");
            expect(describeLayout(layout({ norm_order_after: ["B", "A"] }))).toBe("The norm blocks would be reordered.");
            expect(describeLayout(layout({ moved_columns: 2, norms: [{ norm: "X", before: [], after: [], moved: [] }, { norm: "Y", before: [], after: [], moved: [] }], norm_order_after: ["B", "A"] })))
                .toBe("2 columns in 2 norms would change position and the norm blocks would be reordered.");
        });
    });
});
