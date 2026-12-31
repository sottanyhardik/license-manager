import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import * as apiModule from "@/services/api/pivotRuleApi";
import PivotRulesPage from "./PivotRulesPage";

vi.mock("sonner", () => ({ toast: { error: vi.fn(), success: vi.fn() } }));
vi.mock("@/services/api/pivotRuleApi");
const api = vi.mocked(apiModule);

const rule = (over: Partial<apiModule.PivotRule>): apiModule.PivotRule => ({
    id: 1, norm_scope: "", stage: 0, priority: 10, category: "PKO", outcome: "CONFIRMED", resolution: "FIRST",
    condition: { operator: "AND", conditions: [{ op: "hsn_prefix", value: ["1513"] }] },
    key: "E5.PKO", reason: "", multi_signals: [], sort_order: 99, is_active: true, ...over,
});
const RULES = [
    rule({}),
    rule({ id: 2, norm_scope: "A3627", category: "RUTILE", key: "A3627.R", condition: { op: "text_any", value: ["rutile"] } as any }),
    rule({ id: 3, norm_scope: "A3627", category: "", outcome: "AMBIGUOUS", priority: 20, key: "A3627.AMB" }),
];
const META: apiModule.PivotRuleMeta = {
    condition_ops: [{ op: "hsn_prefix", label: "HSN starts with", hint: "" }, { op: "text_any", label: "Description contains (any)", hint: "" }, { op: "always", label: "Always", hint: "" }],
    outcomes: [{ value: "CONFIRMED", label: "Classify" }, { value: "AMBIGUOUS", label: "Ambiguous" }],
    resolutions: [{ value: "FIRST", label: "First match wins" }],
    norm_scopes: ["", "A3627"], fingerprint: "x",
};

const renderPage = () => render(<MemoryRouter><PivotRulesPage /></MemoryRouter>);

beforeEach(() => {
    vi.clearAllMocks();
    api.listPivotRules.mockResolvedValue(RULES);
    api.getPivotRuleMeta.mockResolvedValue(META);
    api.updatePivotRule.mockResolvedValue(RULES[0]);
});

describe("PivotRulesPage", () => {
    it("lists the generic rules in plain English and switches norm", async () => {
        renderPage();
        expect(await screen.findByText("PKO")).toBeInTheDocument();
        expect(screen.getByText(/hsn starts with “1513”/)).toBeInTheDocument();
        expect(screen.queryByText("RUTILE")).not.toBeInTheDocument();
        fireEvent.click(screen.getByRole("tab", { name: "A3627" }));
        expect(await screen.findByText("RUTILE")).toBeInTheDocument();
        expect(screen.getByText("Needs review")).toBeInTheDocument();
    });

    it("saves an edited rule through the API", async () => {
        renderPage();
        fireEvent.click(await screen.findByRole("button", { name: "Edit PKO" }));
        const dialog = await screen.findByRole("dialog");
        fireEvent.change(within(dialog).getByLabelText("Pivot column"), { target: { value: "COCONUT" } });
        fireEvent.change(within(dialog).getByLabelText("Condition values"), { target: { value: "1513\n1514\n " } });
        fireEvent.click(within(dialog).getByRole("button", { name: /save rule/i }));
        await waitFor(() => expect(api.updatePivotRule).toHaveBeenCalledTimes(1));
        const [id, payload] = api.updatePivotRule.mock.calls[0];
        expect(id).toBe(1);
        expect(payload).toMatchObject({ category: "COCONUT", condition: { operator: "AND", conditions: [{ op: "hsn_prefix", value: ["1513", "1514"] }] } });
    });

    it("shows the server's validation message and keeps the sheet open", async () => {
        api.updatePivotRule.mockRejectedValue({ response: { data: { condition: ["Unknown condition 'x'."] } } });
        renderPage();
        fireEvent.click(await screen.findByRole("button", { name: "Edit PKO" }));
        const dialog = await screen.findByRole("dialog");
        fireEvent.click(within(dialog).getByRole("button", { name: /save rule/i }));
        expect(await within(dialog).findByRole("alert")).toHaveTextContent("Unknown condition 'x'.");
    });

    it("creates a rule for the selected norm", async () => {
        api.createPivotRule.mockResolvedValue(RULES[0]);
        renderPage();
        await screen.findByText("PKO");
        fireEvent.click(screen.getByRole("button", { name: /new rule/i }));
        const dialog = await screen.findByRole("dialog");
        fireEvent.change(within(dialog).getByLabelText("Pivot column"), { target: { value: "SALT" } });
        fireEvent.click(within(dialog).getByRole("button", { name: /save rule/i }));
        await waitFor(() => expect(api.createPivotRule).toHaveBeenCalledWith(expect.objectContaining({ category: "SALT", norm_scope: "", priority: 20 })));
    });

    it("tests a line against the saved rules", async () => {
        api.testPivotRule.mockResolvedValue({ category: "PKO", scope: "", rule_key: "E5.PKO", status: "CONFIRMED", reason: "", multi_product: false });
        renderPage();
        await screen.findByText("PKO");
        fireEvent.change(screen.getByLabelText("Test HSN"), { target: { value: "15131100" } });
        fireEvent.click(screen.getByRole("button", { name: "Test" }));
        expect(await screen.findByRole("status")).toHaveTextContent("Goes to PKO");
        expect(api.testPivotRule).toHaveBeenCalledWith({ hs_code: "15131100", description: "", norm: "" });
    });

    it("turns a rule off from the list", async () => {
        renderPage();
        fireEvent.click(await screen.findByRole("switch", { name: "PKO active" }));
        await waitFor(() => expect(api.updatePivotRule).toHaveBeenCalledWith(1, { is_active: false }));
    });

    describe("drag to reorder", () => {
        const four = [
            rule({ id: 10, category: "ALPHA", priority: 10, key: "T.A" }),
            rule({ id: 11, category: "BETA", priority: 20, key: "T.B" }),
            rule({ id: 12, category: "GAMMA", priority: 30, key: "T.C" }),
            rule({ id: 13, category: "DELTA", stage: 1, priority: 10, key: "T.D" }),
        ];
        const names = () => screen.getAllByRole("row").slice(1).map((r) => r.textContent?.match(/ALPHA|BETA|GAMMA|DELTA/)?.[0]);
        const row = (name: string) => screen.getByText(name).closest("tr") as HTMLElement;
        const dataTransfer = { setData: vi.fn(), effectAllowed: "" };

        beforeEach(() => {
            api.listPivotRules.mockResolvedValue(four);
            api.reorderPivotRules.mockResolvedValue([
                { ...four[1], priority: 10 }, { ...four[2], priority: 20 }, { ...four[0], priority: 30 },
            ]);
        });

        it("drops a rule onto another, shows the new order and saves the whole stage", async () => {
            renderPage();
            await screen.findByText("ALPHA");
            fireEvent.dragStart(row("ALPHA"), { dataTransfer });
            fireEvent.dragOver(row("GAMMA"), { dataTransfer });
            fireEvent.drop(row("GAMMA"), { dataTransfer });
            await waitFor(() => expect(api.reorderPivotRules).toHaveBeenCalledWith({ norm_scope: "", stage: 0, ids: [11, 12, 10] }));
            expect(names()).toEqual(["BETA", "GAMMA", "ALPHA", "DELTA"]);
        });

        it("moves a rule with the arrow keys on its grip", async () => {
            renderPage();
            await screen.findByText("BETA");
            fireEvent.keyDown(screen.getByRole("button", { name: /Reorder BETA/ }), { key: "ArrowUp" });
            await waitFor(() => expect(api.reorderPivotRules).toHaveBeenCalledWith({ norm_scope: "", stage: 0, ids: [11, 10, 12] }));
        });

        it("ignores a drop into a different stage and moves nothing past the ends", async () => {
            renderPage();
            await screen.findByText("ALPHA");
            fireEvent.dragStart(row("ALPHA"), { dataTransfer });
            fireEvent.drop(row("DELTA"), { dataTransfer });
            fireEvent.keyDown(screen.getByRole("button", { name: /Reorder ALPHA/ }), { key: "ArrowUp" });
            expect(api.reorderPivotRules).not.toHaveBeenCalled();
        });

        it("reloads the rules when the server says the list changed", async () => {
            api.reorderPivotRules.mockRejectedValue({ response: { status: 409 } });
            renderPage();
            await screen.findByText("ALPHA");
            fireEvent.keyDown(screen.getByRole("button", { name: /Reorder ALPHA/ }), { key: "ArrowDown" });
            await waitFor(() => expect(api.listPivotRules).toHaveBeenCalledTimes(2));
        });
    });
});
