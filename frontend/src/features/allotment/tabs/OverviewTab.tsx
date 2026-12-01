import { Button } from "@/components/ui/button";
import { BoeTab } from "./BoeTab";
import { ModuleAccordion } from "@/components/workspace";
import { DetailQueryBoundary } from "../DetailQueryBoundary";
import { FieldGrid, type FieldSpec } from "@/components/shared/FieldGrid";

const SECTIONS: { id: string; title: string; defaultOpen?: boolean; fields: FieldSpec[] }[] = [
    { id: "details", title: "Allotment", defaultOpen: true, fields: [
        { key: "invoice", label: "Invoice" },
        { key: "type", label: "Type" },
        { key: "item_name", label: "Item" },
        { key: "company_name", label: "Company" },
        { key: "related_company_name", label: "Related Company" },
        { key: "port_name", label: "Port" },
        { key: "is_boe", label: "BOE" },
        { key: "is_approved", label: "Approved" },
    ] },
    { id: "shipment", title: "Shipment & contact", fields: [
        { key: "estimated_arrival_date", label: "Estimated Arrival" },
        { key: "bl_detail", label: "BL Detail" },
        { key: "contact_person", label: "Contact Person" },
        { key: "contact_number", label: "Contact Number" },
    ] },
    { id: "value", title: "Quantities & value", defaultOpen: true, fields: [
        { key: "required_quantity", label: "Required Qty" },
        { key: "alloted_quantity", label: "Allotted Qty" },
        { key: "balanced_quantity", label: "Balanced Qty" },
        { key: "allotted_value", label: "Allotted Value" },
        { key: "balanced_value", label: "Remaining Value" },
        { key: "allocation_completion", label: "Allocation Completion" },
        { key: "unit_value_per_unit", label: "Unit Value" },
        { key: "cif_fc", label: "CIF (FC)" },
        { key: "exchange_rate", label: "Exchange Rate" },
        { key: "cif_inr", label: "CIF (INR)" },
        { key: "required_value", label: "Required Value" },
    ] },
    { id: "planning", title: "Planning target", fields: [
        { key: "planning_target_item_name", label: "Target Item" },
        { key: "planning_target_sion", label: "Target SION" },
        { key: "planning_mapping_status", label: "Mapping Status" },
        { key: "planning_mapping_source", label: "Mapping Source" },
    ] },
    { id: "record", title: "Record", fields: [
        { key: "created_on", label: "Created On" },
        { key: "created_by", label: "Created By" },
        { key: "modified_on", label: "Modified On" },
        { key: "modified_by", label: "Modified By" },
    ] },
];

/** Overview: `allotments/:id/` header fields, as received. */
export function OverviewTab({ id, canViewBoes, boesOpen, onToggleBoes }: {
    id: number;
    canViewBoes: boolean;
    boesOpen: boolean;
    onToggleBoes: () => void;
}) {
    return (
        <DetailQueryBoundary id={id}>
            {(record) => {
                const requiredQty = Number(record.required_quantity);
                const allottedQty = Number(record.alloted_quantity ?? 0);
                const allocationCompletion = requiredQty > 0 && Number.isFinite(allottedQty)
                    ? `${Math.min(100, Math.round(allottedQty / requiredQty * 100))}%`
                    : "—";
                return (
                    <div className="space-y-3">
                        <ModuleAccordion
                            persistKey={`allotment:${id}:overview`}
                            sections={SECTIONS.map((section) => ({
                                id: section.id, title: section.title, defaultOpen: section.defaultOpen,
                                render: () => <FieldGrid record={{ ...record, allocation_completion: allocationCompletion }} fields={section.fields} />,
                            }))}
                        />
                        {canViewBoes && (
                            <section aria-label="Linked bills of entry" className="space-y-2">
                                <Button variant="outline" size="sm" aria-expanded={boesOpen} onClick={onToggleBoes}>
                                    View linked BOEs
                                </Button>
                                {boesOpen && <BoeTab id={id} />}
                            </section>
                        )}
                    </div>
                );
            }}
        </DetailQueryBoundary>
    );
}
