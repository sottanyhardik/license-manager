import {fireEvent, render, screen, within} from "@testing-library/react";
import {expect, it} from "vitest";

import ItemPivotGroups from "./ItemPivotGroups";

it("shows grouped entitlement, unplanned debits and the original BOE description", () => {
    render(<ItemPivotGroups licences={[{
        license_id: 1,
        license_number: "LIC-001",
        item_name_groups: [{
            import_item_id: 1,
            serial_number: 2,
            parent_name: "Oil",
            unit: "kg",
            entitlement_qty: "100",
            entitlement_cif: "200",
            child_planned_qty: "30",
            legacy_planned_qty: "0",
            boe_qty: "10",
            boe_cif: "20",
            allotted_qty: "5",
            allotted_cif: "10",
            remaining_qty: "85",
            available_item_cif: "170",
            unallocated_qty: "70",
            children: [{
                item_name_id: 3,
                name: "Product A",
                is_active: true,
                planned_qty: "0",
                allotted_qty: "0",
                boe_qty: "10",
                boe_cif: "20",
                remaining_planned_qty: "-10",
                unplanned_debit: true,
                transactions: [{
                    kind: "BOE",
                    row_id: 4,
                    reference: "BOE-001",
                    transaction_description: "Original product wording",
                    qty: "10",
                    cif: "20",
                }],
            }],
            unattributed_transactions: [],
        }],
    }]} />);

    fireEvent.click(screen.getByText(/Oil · LIC-001 · Import item 2/));
    expect(screen.getByText("Unallocated entitlement")).toBeVisible();
    const child = screen.getByRole("rowheader", {name: /Product A.*Unplanned debit/}).closest("tr");
    expect(child).not.toBeNull();
    fireEvent.click(within(child!).getByText("1 transaction"));
    expect(within(child!).getByText(/BOE-001.*Original product wording/)).toBeVisible();
});
