import { describe, expect, it } from "vitest";
import { skin } from "./reactSelectSkin";

describe("react-select skin", () => {
    const portal = (s: any) => s.menuPortal({}, {});
    it("lets the body-portaled menu receive clicks inside a modal drawer (body is pointer-events:none)", () => {
        expect(portal(skin())).toMatchObject({ pointerEvents: "auto", zIndex: 1070 });
    });
    it("keeps pointer events when an instance overrides the portal style", () => {
        const s = skin({ menuPortal: (b: any) => ({ ...b, zIndex: 9999 }) });
        expect(portal(s)).toMatchObject({ pointerEvents: "auto", zIndex: 9999 });
    });
});
