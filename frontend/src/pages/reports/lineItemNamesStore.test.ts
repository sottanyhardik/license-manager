import { describe, expect, it, vi } from "vitest";

import { applySaved, clearSavedLineItems, savedLineItems, subscribeSavedLineItems } from "./lineItemNamesStore";

describe("lineItemNamesStore", () => {
    it("a save updates every affected line at once, so their next save expects the saved names", () => {
        const listener = vi.fn();
        const stop = subscribeSavedLineItems(listener);
        applySaved([1, 2, 3], [{ id: 9, name: "DWP" }]);
        expect([1, 2, 3].map((id) => savedLineItems.get(id)?.[0]?.name)).toEqual(["DWP", "DWP", "DWP"]);
        expect(listener).toHaveBeenCalledTimes(1);
        clearSavedLineItems();
        expect(savedLineItems.size).toBe(0);
        stop();
    });
});
