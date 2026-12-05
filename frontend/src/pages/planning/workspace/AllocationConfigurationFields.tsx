import Select from "react-select";
import type { MultiValue } from "react-select";

import type { AllocationImportGroup, AllocationPriceBandPayload, AllocationTargetPayload } from "@/api/allocationConfigurationApi";
import { Button } from "@/components/ui/button";
import { SionImportItemAsyncSelect } from "../SionAsyncItemSelect";

import {
    groupOptions, importLineOptions, inputClass, labelClass,
    type AllocationOption, type ExportLine, type ImportLine,
} from "./allocationConfigurationOptions";

const selectStyles = {
    menuPortal: (base: object) => ({ ...base, zIndex: 60 }),
};

export function ItemSelector({ label, id, options, disabled, onChange }: {
    label: string;
    id?: number | null;
    options: AllocationOption[];
    disabled: boolean;
    onChange: (id: number | null) => void;
}) {
    return <div className="min-w-0">
        <span className={labelClass}>{label}</span>
        <Select<AllocationOption>
            aria-label={label}
            value={options.find((option) => option.value === id) ?? null}
            options={options}
            isClearable
            isDisabled={disabled}
            onChange={(option) => onChange(option?.value ?? null)}
            menuPortalTarget={document.body}
            styles={selectStyles}
        />
    </div>;
}

export function SourceSelector({ label, ids, options, disabled, onChange }: {
    label: string;
    ids: number[];
    options: AllocationOption[];
    disabled: boolean;
    onChange: (ids: number[]) => void;
}) {
    const change = (selected: MultiValue<AllocationOption>) => onChange(selected.map((option) => option.value));
    return <div className="min-w-0">
        <span className={labelClass}>{label}</span>
        <Select<AllocationOption, true>
            aria-label={label}
            value={options.filter((option) => ids.includes(option.value))}
            options={options}
            isMulti
            isDisabled={disabled}
            onChange={change}
            menuPortalTarget={document.body}
            styles={selectStyles}
        />
    </div>;
}

function FormTextField({ label, value, disabled, onChange, decimal }: {
    label: string;
    value?: string | number | null;
    disabled: boolean;
    onChange: (value: string) => void;
    decimal?: boolean;
}) {
    return <label className={labelClass}>{label}<input className={inputClass} inputMode={decimal ? "decimal" : undefined}
        value={value ?? ""} disabled={disabled} onChange={(event) => onChange(event.target.value)} /></label>;
}

export function AllocationTargetFields({ index, target, sion, imports, exports, groups, disabled, onChange, onRemove }: {
    index: number;
    target: AllocationTargetPayload;
    sion: number;
    imports: ImportLine[];
    exports: ExportLine[];
    groups: AllocationImportGroup[];
    disabled: boolean;
    onChange: (patch: Partial<AllocationTargetPayload>) => void;
    onRemove: () => void;
}) {
    const title = `Target ${index + 1}`;
    const importId = Number(target.config?.target_import_item_id) || null;
    const exportId = Number(target.config?.target_export_item_id) || null;
    const importLine = imports.find((item) => item.id === importId);
    const exportLine = exports.find((item) => item.id === exportId);
    const linkedTarget = (itemId: number | null) =>
        ({ target_item: itemId, target_group: null, target_item_name: null, target_group_name: null });
    const chooseImport = (id: number | null) => {
        const mappings = imports.find((item) => item.id === id)?.items_detail?.filter((item) => item.is_active) ?? [];
        onChange({ ...linkedTarget(mappings.length === 1 ? mappings[0].id : null),
            config: { ...target.config, target_import_item_id: id, target_export_item_id: null } });
    };
    const chooseExport = (id: number | null) => {
        onChange({ ...linkedTarget(exports.find((item) => item.id === id)?.item ?? null),
            config: { ...target.config, target_import_item_id: null, target_export_item_id: id } });
    };
    const mappedItems = importLine?.items_detail?.filter((item) => item.is_active)
        .map((item) => ({ value: item.id, label: item.name })) ?? [];

    return <fieldset className="rounded-md border p-3">
        <legend className="px-1 font-medium">{title}</legend>
        <div className="grid gap-3 md:grid-cols-2">
            <ItemSelector label={`${title} import line`} id={importId} options={importLineOptions(imports)} disabled={disabled} onChange={chooseImport} />
            <ItemSelector label={`${title} export line`} id={exportId} options={exports.filter((item) => item.norm_class === sion).map((item) => (
                { value: item.id, label: [item.description, item.item_label].filter(Boolean).join(" · ") || "Unnamed export line" }
            ))} disabled={disabled} onChange={chooseExport} />
            {importId ? <ItemSelector label={`${title} reporting item`} id={target.target_item} options={mappedItems} disabled={disabled}
                onChange={(id) => onChange({ target_item: id })} />
                : exportId ? <div><span className={labelClass}>{title} reporting item</span>
                    <p className="mt-1 text-sm">{exportLine?.item_label ?? "This export line requires an Item Name mapping."}</p></div>
                    : <div><span className={labelClass}>{title} reporting item</span>
                        <SionImportItemAsyncSelect ariaLabel={`${title} reporting item`} placeholder="Search reporting Item Names…" sionId={sion} value={target.target_item ?? null} disabled={disabled}
                            onChange={(id) => onChange({ target_item: id })} /></div>}
            <ItemSelector label={`${title} logical group`} id={target.target_group} options={groupOptions(groups)}
                disabled={disabled || Boolean(importId || exportId)}
                onChange={(id) => onChange({ target_group: id })} />
        </div>
        <div className="mt-3 grid gap-3 md:grid-cols-4">
            <FormTextField label="Name" value={target.name} disabled={disabled} onChange={(name) => onChange({ name })} />
            <FormTextField label="Priority" value={target.priority} disabled={disabled} decimal onChange={(value) => onChange({ priority: Number(value) })} />
            <FormTextField label="Percentage" value={target.percentage} disabled={disabled} decimal onChange={(percentage) => onChange({ percentage })} />
            <FormTextField label="Rate" value={target.unit_price} disabled={disabled} decimal onChange={(value) => onChange({ unit_price: value || null })} />
            <FormTextField label="Minimum rate" value={target.min_rate} disabled={disabled} decimal onChange={(value) => onChange({ min_rate: value || null })} />
            <FormTextField label="Maximum rate" value={target.max_rate} disabled={disabled} decimal onChange={(value) => onChange({ max_rate: value || null })} />
            <FormTextField label="Quantity capacity" value={target.quantity_capacity} disabled={disabled} decimal onChange={(value) => onChange({ quantity_capacity: value || null })} />
            <FormTextField label="CIF capacity" value={target.cif_capacity} disabled={disabled} decimal onChange={(value) => onChange({ cif_capacity: value || null })} />
        </div>
        <div className="mt-2 flex items-center justify-between gap-2">
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={target.is_active} disabled={disabled}
                onChange={(event) => onChange({ is_active: event.target.checked })} />Enabled</label>
            {!disabled && <Button size="sm" type="button" variant="ghost" onClick={onRemove}>Remove {title.toLowerCase()}</Button>}
        </div>
    </fieldset>;
}

export function PriceBandFields({ index, band, disabled, onChange, onRemove }: {
    index: number;
    band: AllocationPriceBandPayload;
    disabled: boolean;
    onChange: (patch: Partial<AllocationPriceBandPayload>) => void;
    onRemove: () => void;
}) {
    return <fieldset className="rounded-md border p-3">
        <legend className="px-1 font-medium">Price band {index + 1}</legend>
        <div className="grid gap-3 md:grid-cols-3">
            <FormTextField label="Name" value={band.name} disabled={disabled} onChange={(name) => onChange({ name })} />
            <FormTextField label="Priority" value={band.priority} disabled={disabled} decimal onChange={(value) => onChange({ priority: Number(value) })} />
            <FormTextField label="Minimum price" value={band.minimum} disabled={disabled} decimal onChange={(value) => onChange({ minimum: value || null })} />
            <FormTextField label="Maximum price" value={band.maximum} disabled={disabled} decimal onChange={(value) => onChange({ maximum: value || null })} />
            <FormTextField label="Target rate" value={band.target_rate} disabled={disabled} decimal onChange={(value) => onChange({ target_rate: value || null })} />
            <FormTextField label="Maximum rate" value={band.max_rate} disabled={disabled} decimal onChange={(value) => onChange({ max_rate: value || null })} />
        </div>
        <div className="mt-2 flex flex-wrap gap-3 text-sm">
            <label className="flex items-center gap-2"><input type="checkbox" checked={band.include_minimum} disabled={disabled}
                onChange={(event) => onChange({ include_minimum: event.target.checked })} />Include minimum</label>
            <label className="flex items-center gap-2"><input type="checkbox" checked={band.include_maximum} disabled={disabled}
                onChange={(event) => onChange({ include_maximum: event.target.checked })} />Include maximum</label>
            {!disabled && <Button size="sm" type="button" variant="ghost" onClick={onRemove}>Remove band {index + 1}</Button>}
        </div>
    </fieldset>;
}
