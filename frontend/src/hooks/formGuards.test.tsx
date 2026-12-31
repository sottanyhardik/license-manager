import { describe, expect, it, vi } from "vitest";
import { act, renderHook } from "@testing-library/react";

import { useSubmitLock } from "./useSubmitLock";
import { useUnsavedChanges } from "./useUnsavedChanges";

describe("useSubmitLock", () => {
    it("runs the handler once for a same-tick double submit and unlocks afterwards", async () => {
        const { result } = renderHook(() => useSubmitLock());
        let release!: () => void;
        const fn = vi.fn(() => new Promise<string>((r) => { release = () => r("ok"); }));

        let first!: Promise<string | undefined>;
        let second!: Promise<string | undefined>;
        act(() => { first = result.current.run(fn); second = result.current.run(fn); });
        expect(fn).toHaveBeenCalledTimes(1);
        expect(result.current.submitting).toBe(true);

        await act(async () => { release(); await first; });
        expect(await second).toBeUndefined();
        expect(result.current.submitting).toBe(false);

        await act(async () => { await result.current.run(async () => "again"); });
        expect(result.current.submitting).toBe(false);
    });

    it("unlocks and rethrows when the handler fails", async () => {
        const { result } = renderHook(() => useSubmitLock());
        await act(async () => {
            await expect(result.current.run(async () => { throw new Error("boom"); })).rejects.toThrow("boom");
        });
        expect(result.current.submitting).toBe(false);
        const ok = vi.fn(async () => 1);
        await act(async () => { await result.current.run(ok); });
        expect(ok).toHaveBeenCalledTimes(1);
    });
});

describe("useUnsavedChanges", () => {
    const fire = () => {
        const e = new Event("beforeunload", { cancelable: true });
        window.dispatchEvent(e);
        return e.defaultPrevented;
    };

    it("prompts on tab close only while dirty", () => {
        const { rerender, unmount } = renderHook(({ dirty }) => useUnsavedChanges(dirty), { initialProps: { dirty: false } });
        expect(fire()).toBe(false);
        rerender({ dirty: true });
        expect(fire()).toBe(true);
        rerender({ dirty: false });
        expect(fire()).toBe(false);
        rerender({ dirty: true });
        unmount();
        expect(fire()).toBe(false);
    });

    it("closes straight away when clean, and asks first when dirty", async () => {
        const close = vi.fn();
        const confirmDiscard = vi.fn().mockResolvedValueOnce(false).mockResolvedValueOnce(true);

        const clean = renderHook(() => useUnsavedChanges(false, confirmDiscard));
        await act(async () => { await clean.result.current(close); });
        expect(close).toHaveBeenCalledTimes(1);
        expect(confirmDiscard).not.toHaveBeenCalled();

        const dirty = renderHook(() => useUnsavedChanges(true, confirmDiscard));
        await act(async () => { await dirty.result.current(close); });
        expect(close).toHaveBeenCalledTimes(1); // kept editing
        await act(async () => { await dirty.result.current(close); });
        expect(close).toHaveBeenCalledTimes(2); // discarded
    });
});
