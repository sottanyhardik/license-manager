import { describe, expect, it, vi } from "vitest";

// The module exports a plain handler factory (no React state); alias it so the hooks lint rule does not misread the call.
import { useMasterFormCalculations as makeCalculationHandlers } from "./useMasterFormCalculations";

vi.mock("sonner", () => ({ toast: { error: vi.fn(), success: vi.fn() } }));
vi.mock("../../../api/axios", () => ({ default: { get: vi.fn() } }));

/** Run handleChange for the allotment form and return the resulting form state. */
async function change(formData: Record<string, any>, field: string, value: string) {
    let state = { ...formData };
    const { handleChange } = makeCalculationHandlers({
        entityName: "allotments",
        formData: state,
        setFormData: ((fn: any) => { state = typeof fn === "function" ? fn(state) : fn; }) as any,
        setUpdatedFields: (() => undefined) as any,
        setFetchingAllotment: (() => undefined) as any,
    });
    await handleChange(field, value);
    return state;
}

// Backend authority: apps/allotment/models/core.py save(): cif_fc = unit x qty (HALF_UP 2dp),
// unit = cif_fc / qty (ROUND_UP 3dp), cif_inr = cif_fc x rate (HALF_UP 2dp).
// Each "old float" note below is what the previous toFixed/Math.ceil code produced for the same input.
describe("allotment form maths matches the backend exactly (audit O-12)", () => {
    it("CIF FC = unit x quantity, HALF_UP to 2dp (1.005 x 1 -> 1.01; old float: 1.00)", async () => {
        expect((await change({ required_quantity: "1" }, "unit_value_per_unit", "1.005")).cif_fc).toBe("1.01");
        expect((await change({ required_quantity: "3" }, "unit_value_per_unit", "0.335")).cif_fc).toBe("1.01");
    });

    it("unit price = CIF FC / quantity rounded UP to 3dp, never bumped by binary noise (4.03 / 1 -> 4.030; old float: 4.031)", async () => {
        expect((await change({ required_quantity: "1" }, "cif_fc", "4.03")).unit_value_per_unit).toBe("4.030");
        expect((await change({ required_quantity: "234", cif_fc: "2066.75" }, "cif_fc", "2066.75")).unit_value_per_unit).toBe("8.833");
    });

    it("a real remainder still rounds UP (10 / 3 -> 3.334)", async () => {
        expect((await change({ required_quantity: "3" }, "cif_fc", "10")).unit_value_per_unit).toBe("3.334");
    });

    it("CIF FC from CIF INR / exchange rate, HALF_UP to 2dp (1.005 / 1 -> 1.01; old float: 1.00)", async () => {
        expect((await change({ exchange_rate: "1" }, "cif_inr", "1.005")).cif_fc).toBe("1.01");
        expect((await change({ exchange_rate: "83.5" }, "cif_inr", "1000000")).cif_fc).toBe("11976.05");
    });

    it("CIF INR = CIF FC x exchange rate, HALF_UP to 2dp (10.075 x 1 -> 10.08; old float: 10.07)", async () => {
        expect((await change({ exchange_rate: "1" }, "cif_fc", "10.075")).cif_inr).toBe("10.08");
    });
});
