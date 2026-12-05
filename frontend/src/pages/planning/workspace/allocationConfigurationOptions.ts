import type { AllocationImportGroup } from "@/api/allocationConfigurationApi";

export const inputClass = "mt-1 h-9 w-full rounded-md border border-input bg-background px-2 text-sm";
export const labelClass = "text-xs font-medium text-muted-foreground";

export type AllocationOption = { value: number; label: string };

export type ImportLine = {
    id: number;
    description: string;
    serial_number: number;
    hs_code_label?: string;
    quantity: string;
    available_quantity?: number;
    available_quantity_canonical?: string;
    cif_fc: string;
    available_value?: number;
    unit: string;
    items_detail?: { id: number; name: string; is_active: boolean }[];
};

export type ExportLine = {
    id: number;
    description: string;
    norm_class: number;
    item: number | null;
    item_label?: string;
};

const importLineLabel = (item: ImportLine) => [
    `Sr. ${item.serial_number}`, item.description, item.hs_code_label, `${item.quantity} ${item.unit}`,
].filter(Boolean).join(" · ");

export const importLineOptions = (items: ImportLine[]) => items.map((item) => ({ value: item.id, label: importLineLabel(item) }));

export const groupOptions = (groups: AllocationImportGroup[]) => groups.flatMap((group) => group.id == null ? [] : [{
    value: group.id,
    label: `${group.name} · ${group.members.filter((member) => member.is_active).length} items`,
}]);

