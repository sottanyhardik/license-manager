import { expect, it, vi } from "vitest";
import { createItemNameUpdates } from "./itemNameUpdates";

it("updates only confirmed IDs and ignores out-of-order confirmations for the same row", () => {
    const updates = createItemNameUpdates();
    const affected = vi.fn();
    const unrelated = vi.fn();
    updates.subscribe(1, affected);
    updates.subscribe(8, unrelated);

    const before = performance.now();
    updates.apply([1, 2], [{ id: 5, name: "PKO" }], 20);
    updates.apply([1], [], 19);

    expect(updates.get(1, before)).toEqual([{ id: 5, name: "PKO" }]);
    expect(updates.get(2, before)).toEqual(updates.get(1, before));
    expect(updates.get(8, before)).toBeUndefined();
    expect(updates.get(1, performance.now() + 1)).toBeUndefined();
    expect(affected).toHaveBeenCalledTimes(1);
    expect(unrelated).not.toHaveBeenCalled();
});
