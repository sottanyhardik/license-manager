import { describe, expect, it, vi } from "vitest";

const { client, originalGet } = vi.hoisted(() => {
    const originalGet = vi.fn(); // axios.js wraps client.get on import; keep the unwrapped mock here
    return {
        originalGet,
        client: Object.assign(vi.fn(), {
            interceptors: { request: { use: vi.fn() }, response: { use: vi.fn() } },
            get: originalGet,
        }),
    };
});

vi.mock("axios", () => ({ default: { create: vi.fn(() => client), post: vi.fn() } }));
vi.mock("sonner", () => ({ toast: { error: vi.fn() } }));

import api, { stableStringify } from "./axios";

describe("GET in-flight dedupe key", () => {
    it("keeps nested params apart", async () => {
        originalGet.mockImplementation(() => new Promise((r) => setTimeout(() => r({ data: 1 }), 0)));
        await Promise.all([
            api.get("x/", { params: { filters: { status: "a" } } }),
            api.get("x/", { params: { filters: { status: "b" } } }),
        ]);
        expect(originalGet).toHaveBeenCalledTimes(2);
    });

    it("still collapses identical requests regardless of key order", async () => {
        originalGet.mockReset();
        originalGet.mockImplementation(() => new Promise((r) => setTimeout(() => r({ data: 1 }), 0)));
        await Promise.all([
            api.get("y/", { params: { a: 1, f: { p: 1, q: 2 } } }),
            api.get("y/", { params: { f: { q: 2, p: 1 }, a: 1 } }),
        ]);
        expect(originalGet).toHaveBeenCalledTimes(1);
    });

    it("does not share a blob request with a json one", async () => {
        originalGet.mockReset();
        originalGet.mockImplementation(() => new Promise((r) => setTimeout(() => r({ data: 1 }), 0)));
        await Promise.all([api.get("z/"), api.get("z/", { responseType: "blob" })]);
        expect(originalGet).toHaveBeenCalledTimes(2);
    });


    it("stableStringify sorts nested keys and keeps arrays of objects intact", () => {
        expect(stableStringify({ b: 1, a: { d: 1, c: 2 }, l: [{ y: 1, x: 2 }] })).toBe('{"a":{"c":2,"d":1},"b":1,"l":[{"x":2,"y":1}]}');
    });
});
