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

const NO_MOVE: apiModule.PivotImpact = { scanned_lines: 10, scanned_licences: 5, moved_lines: 0, moved_licences: 0, truncated: false, moves: [] };
const MOVES: apiModule.PivotImpact = {
    scanned_lines: 4027, scanned_licences: 287, moved_lines: 131, moved_licences: 102, truncated: false,
    moves: [{
        from: "PKO", to: null, lines: 131, licences: 102, licence_numbers: ["0311050782", "0311050983"],
        examples: [{ hsn: "15131100", description: "Vegetable Shortening", norm: "E5", lines: 4, licence_numbers: ["0311050782"] }],
    }],
};

beforeEach(() => {
    vi.clearAllMocks();
    api.previewPivotChange.mockResolvedValue(NO_MOVE); // by default a change moves no DFIA, so it applies at once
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

    describe("impact preview", () => {
        const IMPACT: apiModule.PivotImpact = {
            scanned_lines: 4027, scanned_licences: 287, moved_lines: 131, moved_licences: 102, truncated: false,
            moves: [{
                from: "PKO", to: null, lines: 131, licences: 102, licence_numbers: ["0311050782", "0311050983"],
                examples: [{ hsn: "15131100", description: "Vegetable Shortening", norm: "E5", lines: 4, licence_numbers: ["0311050782"] }],
            }],
        };

        it("previews the rule exactly as it is being edited, then hides the result once it is edited again", async () => {
            api.previewPivotChange.mockResolvedValue(IMPACT);
            renderPage();
            fireEvent.click(await screen.findByRole("button", { name: "Edit PKO" }));
            const dialog = await screen.findByRole("dialog");
            fireEvent.change(within(dialog).getByLabelText("Pivot column"), { target: { value: "COCONUT" } });
            fireEvent.click(within(dialog).getByRole("button", { name: /preview impact/i }));

            const status = await within(dialog).findByRole("status");
            expect(status).toHaveTextContent("131 lines in 102 DFIAs would change pivot column.");
            expect(status).toHaveTextContent("PKO → Unclassified");
            expect(status).toHaveTextContent("0311050782, 0311050983");
            expect(status).toHaveTextContent("e.g. 15131100 · Vegetable Shortening");
            expect(api.previewPivotChange).toHaveBeenCalledWith({ id: 1, rule: expect.objectContaining({ category: "COCONUT" }) });
            expect(api.updatePivotRule).not.toHaveBeenCalled(); // a preview never saves

            fireEvent.change(within(dialog).getByLabelText("Pivot column"), { target: { value: "COCONUT OIL" } });
            await waitFor(() => expect(within(dialog).queryByRole("status")).not.toBeInTheDocument());
        });

        it("previews a new rule without an id, and shows the server's message when it is invalid", async () => {
            api.previewPivotChange.mockRejectedValue({ response: { data: { condition: ["Unknown condition 'x'."] } } });
            renderPage();
            await screen.findByText("PKO");
            fireEvent.click(screen.getByRole("button", { name: /new rule/i }));
            const dialog = await screen.findByRole("dialog");
            fireEvent.click(within(dialog).getByRole("button", { name: /preview impact/i }));
            expect(await within(dialog).findByText(/Unknown condition 'x'/)).toBeInTheDocument();
            expect(api.previewPivotChange.mock.calls[0][0]).not.toHaveProperty("id");
        });

        it("tells you what a delete would move before you confirm it", async () => {
            api.previewPivotChange.mockResolvedValue(IMPACT);
            renderPage();
            fireEvent.click(await screen.findByRole("button", { name: "Delete PKO" }));
            expect(await screen.findByText(/131 lines in 102 DFIAs would change pivot column/)).toBeInTheDocument();
            expect(api.previewPivotChange).toHaveBeenCalledWith({ delete_id: 1 });
            expect(api.deletePivotRule).not.toHaveBeenCalled();
        });
    });

    describe("preview step for the switch and reorder", () => {
        const four = [
            rule({ id: 10, category: "ALPHA", priority: 10, key: "T.A" }),
            rule({ id: 11, category: "BETA", priority: 20, key: "T.B" }),
        ];
        const dataTransfer = { setData: vi.fn(), effectAllowed: "" };
        const row = (name: string) => screen.getByText(name).closest("tr") as HTMLElement;

        beforeEach(() => {
            api.listPivotRules.mockResolvedValue(four);
            api.reorderPivotRules.mockResolvedValue([{ ...four[1], priority: 10 }, { ...four[0], priority: 20 }]);
            api.updatePivotRule.mockResolvedValue(four[0]);
        });

        it("asks before switching a rule off when DFIAs would move, and changes nothing until confirmed", async () => {
            api.previewPivotChange.mockResolvedValue(MOVES);
            renderPage();
            fireEvent.click(await screen.findByRole("switch", { name: "ALPHA active" }));

            const dialog = await screen.findByRole("dialog");
            expect(api.previewPivotChange).toHaveBeenCalledWith({ id: 10, rule: { is_active: false } });
            expect(within(dialog).getByText("Turn off “ALPHA”")).toBeInTheDocument();
            expect(dialog).toHaveTextContent("131 lines in 102 DFIAs would change pivot column.");
            expect(api.updatePivotRule).not.toHaveBeenCalled();
            expect(screen.getByRole("switch", { name: "ALPHA active", hidden: true })).toBeChecked(); // dialog hides the page behind it

            fireEvent.click(within(dialog).getByRole("button", { name: /apply change/i }));
            await waitFor(() => expect(api.updatePivotRule).toHaveBeenCalledWith(10, { is_active: false }));
            await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
        });

        it("leaves the rule alone when the user cancels", async () => {
            api.previewPivotChange.mockResolvedValue(MOVES);
            renderPage();
            fireEvent.click(await screen.findByRole("switch", { name: "ALPHA active" }));
            fireEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Cancel" }));
            await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
            expect(api.updatePivotRule).not.toHaveBeenCalled();
        });

        it("applies a switch straight away, without a dialog, when no DFIA would move", async () => {
            renderPage();
            fireEvent.click(await screen.findByRole("switch", { name: "ALPHA active" }));
            await waitFor(() => expect(api.updatePivotRule).toHaveBeenCalledWith(10, { is_active: false }));
            expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
        });

        it("previews a drag with the proposed order and only saves it once confirmed", async () => {
            api.previewPivotChange.mockResolvedValue(MOVES);
            renderPage();
            await screen.findByText("ALPHA");
            fireEvent.dragStart(row("ALPHA"), { dataTransfer });
            fireEvent.drop(row("BETA"), { dataTransfer });

            const dialog = await screen.findByRole("dialog");
            expect(api.previewPivotChange).toHaveBeenCalledWith({ reorder: { norm_scope: "", stage: 0, ids: [11, 10] } });
            expect(within(dialog).getByText(/Move “ALPHA” in the rule order/)).toBeInTheDocument();
            expect(api.reorderPivotRules).not.toHaveBeenCalled();
            // the list still shows the old order behind the dialog
            expect(screen.getAllByRole("row", { hidden: true }).slice(1).map((r) => r.textContent?.match(/ALPHA|BETA/)?.[0])).toEqual(["ALPHA", "BETA"]);

            fireEvent.click(within(dialog).getByRole("button", { name: /apply change/i }));
            await waitFor(() => expect(api.reorderPivotRules).toHaveBeenCalledWith({ norm_scope: "", stage: 0, ids: [11, 10] }));
        });

        it("drops a cancelled drag without saving anything", async () => {
            api.previewPivotChange.mockResolvedValue(MOVES);
            renderPage();
            await screen.findByText("ALPHA");
            fireEvent.dragStart(row("ALPHA"), { dataTransfer });
            fireEvent.drop(row("BETA"), { dataTransfer });
            fireEvent.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Cancel" }));
            await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
            expect(api.reorderPivotRules).not.toHaveBeenCalled();
        });

        it("offers to apply anyway when the impact cannot be checked", async () => {
            api.previewPivotChange.mockRejectedValue({ response: { status: 500 } });
            renderPage();
            fireEvent.click(await screen.findByRole("switch", { name: "ALPHA active" }));
            const dialog = await screen.findByRole("dialog");
            expect(dialog).toHaveTextContent("The impact could not be checked. Apply anyway?");
            fireEvent.click(within(dialog).getByRole("button", { name: /apply change/i }));
            await waitFor(() => expect(api.updatePivotRule).toHaveBeenCalledWith(10, { is_active: false }));
        });
    });
});
