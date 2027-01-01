import { describe, expect, it } from "vitest";
import { selectAriaLabel } from "./selectA11y";

describe("selectAriaLabel", () => {
    it("prefers an explicit label", () => expect(selectAriaLabel("Exporter", "Select...")).toBe("Exporter"));
    it("falls back to a string placeholder", () => expect(selectAriaLabel(undefined, "Select company")).toBe("Select company"));
    it("ignores blank labels", () => expect(selectAriaLabel("  ", "Search items")).toBe("Search items"));
    it("returns undefined when nothing usable is given", () => {
        expect(selectAriaLabel(undefined, undefined)).toBeUndefined();
        expect(selectAriaLabel(undefined, "   ")).toBeUndefined();
        expect(selectAriaLabel(undefined, { not: "a string" })).toBeUndefined();
    });
});
