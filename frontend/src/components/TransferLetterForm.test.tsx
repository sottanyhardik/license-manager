import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import api from "../api/axios";
import TransferLetterForm from "./TransferLetterForm";

vi.mock("../api/axios", () => ({ default: { get: vi.fn(), post: vi.fn() } }));

const items = [
    { id: 1, license_number: "0310001111", cif_fc: "40.00", purchase_status: "GE" },
    { id: 2, license_number: "0310001111", cif_fc: "60.00", purchase_status: "GE" },
    { id: 3, license_number: "0310002222", cif_fc: "25.00", purchase_status: "MI" },
];
const templates = { results: [{ id: 8, name: "GE" }, { id: 9, name: "Other" }] };

describe("transfer letter form", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        vi.mocked(api.get).mockImplementation(async (url) => {
            if (url === "masters/companies/") return { data: { results: [{ id: 4, name: "Saved Recipient" }] } };
            if (url === "masters/companies/4/") return { data: { address_line_1: "Port Road", address_line_2: "Mumbai" } };
            return { data: templates };
        });
    });

    afterEach(() => vi.restoreAllMocks());

    it("autofills recipients and generates a PDF using the selected licence and letter-only CIF", async () => {
        const user = userEvent.setup();
        const onSuccess = vi.fn();
        const onSelectionCountChange = vi.fn();
        vi.mocked(api.post).mockResolvedValue({ data: new Blob() });
        URL.createObjectURL = vi.fn(() => "blob:transfer-letter");
        URL.revokeObjectURL = vi.fn();
        vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
        const { rerender } = render(<TransferLetterForm instanceId={42} instanceType="allotment" items={items}
            onSuccess={onSuccess} onSelectionCountChange={onSelectionCountChange} />);

        const generate = screen.getByRole("button", { name: "Generate Transfer Letter PDF" });
        expect(generate).toBeDisabled();
        await user.type(screen.getByLabelText("Company Name"), "Saved");
        await user.click(await screen.findByRole("option", { name: "Saved Recipient" }));
        expect(await screen.findByDisplayValue("Port Road")).toBeInTheDocument();
        expect(screen.getByLabelText("Address Line 2")).toHaveValue("Mumbai");
        await user.click(screen.getByLabelText("Select 0310002222"));
        rerender(<TransferLetterForm instanceId={42} instanceType="allotment" items={[...items, { id: 4, license_number: "0310002222", cif_fc: "15.00", purchase_status: "MI" }]}
            onSuccess={onSuccess} onSelectionCountChange={onSelectionCountChange} />);
        expect(screen.getByText("1 of 2 selected")).toBeInTheDocument();
        expect(onSelectionCountChange).toHaveBeenLastCalledWith(1);
        const cif = screen.getByLabelText("Letter CIF for 0310001111");
        fireEvent.change(cif, { target: { value: "-1" } });
        expect(generate).toBeDisabled();
        expect(cif).toHaveAttribute("aria-invalid", "true");
        fireEvent.change(cif, { target: { value: "112.50" } });
        expect(within(screen.getByRole("region", { name: "Items for Transfer Letter" })).getByText("$112.50")).toBeInTheDocument();
        await user.click(generate);
        await waitFor(() => expect(onSuccess).toHaveBeenCalledWith("Transfer letter PDF generated"));
        expect(api.post).toHaveBeenCalledWith("/allotment-actions/42/generate-transfer-letter/", {
            parties: [{ company_name: "Saved Recipient", address_line1: "Port Road", address_line2: "Mumbai", template_id: 8 }],
            cif_edits: { 1: "112.50", 2: "0" },
            selected_items: [1, 2],
            include_license_copy: true,
            include_todays_date: true,
            format: "pdf",
        }, { responseType: "blob" });
    });

    it("supports custom parties, template changes, and duplicate detection", async () => {
        const user = userEvent.setup();
        render(<TransferLetterForm items={items} />);
        for (let index = 0; index < 2; index++) {
            if (index) await user.click(screen.getByRole("button", { name: "Add Party" }));
            await user.type(screen.getAllByLabelText("Company Name")[index], "Custom Recipient");
            await user.click(await screen.findByRole("option", { name: 'Use custom company "Custom Recipient"' }));
        }
        const generate = screen.getByRole("button", { name: "Generate Transfer Letter PDF" });
        expect(screen.getByText("This recipient and template are already listed.")).toBeInTheDocument();
        expect(generate).toBeDisabled();
        await user.click(screen.getAllByLabelText("Template")[1]);
        await user.click(await screen.findByRole("option", { name: "Other" }));
        expect(generate).toBeEnabled();
        await user.click(screen.getByRole("button", { name: "Remove recipient 2" }));
        expect(screen.getAllByLabelText("Company Name")).toHaveLength(1);
        expect(screen.getByText("Custom company")).toBeInTheDocument();
    });
});
