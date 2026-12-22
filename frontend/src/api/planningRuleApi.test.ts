import { beforeEach, describe, expect, it, vi } from "vitest";
import api from "@/api/axios";
import { autoPlanLicense, fetchRuleAllocationStrategy, fetchSionPlanningRules, fetchGlobalPlanStatus, previewSavedSionRules, startGlobalPlan, updateRuleAllocationStrategy } from "./planningRuleApi";

vi.mock("@/api/axios", () => ({ default: { get: vi.fn(), patch: vi.fn(), post: vi.fn() } }));

describe("SION planning request payloads", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        vi.mocked(api.post).mockResolvedValue({ data: {} });
    });

    it("omits license_ids for the SION preview", async () => {
        await previewSavedSionRules(1);

        expect(api.post).toHaveBeenCalledWith("sion-planning-rules/preview-sion/", { sion_id: 1, mode: "NEW" });
    });

    it("includes an explicit non-empty license restriction in a preview", async () => {
        await previewSavedSionRules(1, "ALL", [10, 20]);

        expect(api.post).toHaveBeenCalledWith("sion-planning-rules/preview-sion/", { sion_id: 1, mode: "ALL", license_ids: [10, 20] });
    });

    it("starts the two global operations on their own endpoints with no scope", async () => {
        vi.mocked(api.post).mockResolvedValue({ data: { job_id: 5 } });
        await startGlobalPlan("PLAN_ALL");
        await startGlobalPlan("PLAN_ACTIVE");

        expect(api.post).toHaveBeenNthCalledWith(1, "sion-planning-rules/plan-all/", {});
        expect(api.post).toHaveBeenNthCalledWith(2, "sion-planning-rules/plan-active/", {});

        await startGlobalPlan("PLAN_ACTIVE", 7);
        expect(api.post).toHaveBeenNthCalledWith(3, "sion-planning-rules/plan-active/", { sion_id: 7 });
    });

    it("reads global job status, optionally for one job", async () => {
        vi.mocked(api.get).mockResolvedValue({ data: { job: { job_id: 5 } } });
        expect(await fetchGlobalPlanStatus()).toEqual({ job_id: 5 });
        await fetchGlobalPlanStatus(5);

        expect(api.get).toHaveBeenLastCalledWith("sion-planning-rules/global-plan-status/", { params: { job_id: 5 } });
    });

    it("executes a forced synchronous Auto Plan request", async () => {
        await autoPlanLicense(430);

        expect(api.post).toHaveBeenCalledWith("licenses/430/auto-plan/", { force: true });
    });

    it("normalizes missing and historical leaf expressions for safe rendering", async () => {
        vi.mocked(api.get).mockResolvedValue({ data: [
            { id: 1, expression: undefined },
            { id: 2, expression: { field: "HSN", comparator: "CONTAINS", value: "1701" } },
        ] });

        const rules = await fetchSionPlanningRules(7);

        expect(rules[0].expression).toEqual({ operator: "AND", conditions: [] });
        expect(rules[1].expression).toEqual({ operator: "AND", conditions: [{ field: "HSN", comparator: "CONTAINS", value: "1701" }] });
    });

    it("reads and writes allocation strategy through the canonical action endpoint", async () => {
        const strategy = { strategy: "SPLIT_BY_UNIT_VALUE" as const, config: {
            algorithm: "SPLIT_BY_UNIT_VALUE" as const, basis: "BALANCE_CIF_PER_QUANTITY" as const,
            buckets: [
                { code: "SWP", min_price: "0.00", max_price: "1.50", reference_price: "1.50" },
                { code: "DWP", min_price: "1.50", max_price: "6.50", reference_price: "6.50" },
            ],
        } };
        vi.mocked(api.get).mockResolvedValue({ data: strategy });
        vi.mocked(api.patch).mockResolvedValue({ data: strategy });

        expect(await fetchRuleAllocationStrategy(9)).toEqual(strategy);
        await updateRuleAllocationStrategy(9, strategy);

        expect(api.get).toHaveBeenCalledWith("sion-planning-rules/9/allocation-strategy/");
        expect(api.patch).toHaveBeenCalledWith("sion-planning-rules/9/allocation-strategy/", strategy);
    });
});
