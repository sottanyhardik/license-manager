import { describe, expect, it } from "vitest";
import { addColumn, blockPositions, moveItem, moveTo } from "./columnOrder";

describe("column order helpers", () => {
    it("moves an item and ignores out-of-range moves", () => {
        expect(moveItem(["a", "b", "c"], 2, -1)).toEqual(["a", "c", "b"]);
        const same = ["a", "b"];
        expect(moveItem(same, 0, -1)).toBe(same);
        expect(moveItem(same, 1, 1)).toBe(same);
    });
    it("moves an item to a dropped position, forwards and backwards", () => {
        expect(moveTo(["a", "b", "c", "d"], 0, 2)).toEqual(["b", "c", "a", "d"]);
        expect(moveTo(["a", "b", "c", "d"], 3, 1)).toEqual(["a", "d", "b", "c"]);
        const same = ["a", "b"];
        expect(moveTo(same, 1, 1)).toBe(same);
        expect(moveTo(same, 0, 5)).toBe(same);
    });
    it("numbers blocks in tens", () => expect(blockPositions(3)).toEqual([10, 20, 30]));
    it("adds a tidied column once", () => {
        expect(addColumn(["PKO"], "  food   flavour ")).toEqual(["PKO", "FOOD FLAVOUR"]);
        expect(addColumn(["PKO"], "pko")).toEqual(["PKO"]);
        expect(addColumn(["PKO"], "  ")).toEqual(["PKO"]);
    });
});
