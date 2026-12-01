import { useId, type ReactNode } from "react";
import Select from "react-select";
import HybridSelect from "../components/HybridSelect";
import DateRangeFilter from "../components/DateRangeFilter";
import { FilterGrid } from "../components/filters/FilterPanel";

interface AllotmentFiltersProps {
    filters: Record<string, string | null>;
    setFilters: (f: any) => void;
    availableItemNames: { value: any; label: string }[];
    notificationOptions: { value: string; display_name: string }[];
    purchaseStatusOptions: { value: string; label: string }[];
    routePlanningTarget?: { id: number; name: string; sion?: string | null } | null;
}

const controlClass = "flex h-8 w-full rounded-md border border-input bg-card px-2 py-1 text-sm outline-none transition-[color,box-shadow] placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/25";

function FilterGroup({ title, children }: { title: string; children: ReactNode }) {
    return (
        <fieldset className="min-w-0 border-t border-border/60 pt-1.5 [&>div]:gap-2">
            <legend className="pr-2 text-xs font-semibold text-muted-foreground">{title}</legend>
            <FilterGrid>{children}</FilterGrid>
        </fieldset>
    );
}

export default function AllotmentFilters({ filters, setFilters, availableItemNames, notificationOptions, purchaseStatusOptions, routePlanningTarget }: AllotmentFiltersProps) {
    const id = useId();
    const isPlanMode = filters.debit_based_on === "PLAN";
    const itemLabel = isPlanMode ? "Filter By Planning Target Item" : "Filter By Actual Item Name";

    return (
        <div className="space-y-2 rounded-lg border border-border/70 px-3 py-2 [&_.form-label]:mb-1 [&_.form-label]:text-xs">
            <FilterGroup title="Licence identification">
                <div><label className="form-label text-xs">License Number</label><input aria-label="License Number" className={controlClass} placeholder="Search licence…" value={filters.license_number || ""} onChange={(e) => setFilters({ ...filters, license_number: e.target.value })} /></div>
                <div><label className="form-label text-xs">{itemLabel}</label><Select aria-label={itemLabel} value={filters.item_id ? availableItemNames.find(i => String(i.value) === String(filters.item_id)) || { value: filters.item_id, label: filters.item_id } : null} onChange={(selected) => setFilters({ ...filters, item_id: selected ? String(selected.value) : "" })} options={availableItemNames} placeholder={isPlanMode ? "Planning item" : "Actual item"} className="basic-multi-select text-sm" classNamePrefix="select" isDisabled={isPlanMode && Boolean(routePlanningTarget)} /></div>
                <div><label className="form-label text-xs">Norm Class</label><HybridSelect fieldMeta={{ endpoint: "masters/sion-classes/?is_active=true", label_field: "norm_class" }} value={filters.norm_class} onChange={(value) => setFilters({ ...filters, norm_class: value as string })} placeholder="All" isClearable /></div>
                <div><label className="form-label">Item Description</label><input aria-label="Item Description" className={controlClass} value={filters.description || ""} onChange={(e) => setFilters({ ...filters, description: e.target.value })} /></div>
            </FilterGroup>
            <FilterGroup title="Exporter">
                <div><label className="form-label text-xs">Exporter</label><HybridSelect fieldMeta={{ endpoint: "masters/companies/", label_field: "name" }} value={filters.exporter} onChange={(value) => setFilters({ ...filters, exporter: value as string })} placeholder="All" isClearable /></div>
                <div><label className="form-label">Exclude Exporter</label><HybridSelect fieldMeta={{ endpoint: "masters/companies/", label_field: "name" }} value={filters.exclude_exporter} onChange={(value) => setFilters({ ...filters, exclude_exporter: value as string })} placeholder="None" isClearable /></div>
            </FilterGroup>
            <FilterGroup title="Availability">
                <div><label className="form-label text-xs">Min Available Qty</label><input aria-label="Min Available Qty" type="number" className={controlClass} value={filters.available_quantity_gte || ""} onChange={(e) => setFilters({ ...filters, available_quantity_gte: e.target.value })} /></div>
                <div><label className="form-label">Max Available Qty</label><input aria-label="Max Available Qty" type="number" className={controlClass} value={filters.available_quantity_lte || ""} onChange={(e) => setFilters({ ...filters, available_quantity_lte: e.target.value })} /></div>
                <div><label className="form-label text-xs">Min Available Value</label><input aria-label="Min Available Value" type="number" className={controlClass} value={filters.available_value_gte || ""} onChange={(e) => setFilters({ ...filters, available_value_gte: e.target.value })} /></div>
                <div><label className="form-label">Max Available Value</label><input aria-label="Max Available Value" type="number" className={controlClass} value={filters.available_value_lte || ""} onChange={(e) => setFilters({ ...filters, available_value_lte: e.target.value })} /></div>
            </FilterGroup>
            <FilterGroup title="Licence details">
                <div><label className="form-label text-xs">Licence Status</label><select aria-label="Licence Status" className={controlClass} value={filters.license_status || "active"} onChange={(e) => setFilters({ ...filters, license_status: e.target.value })}><option value="all">All</option><option value="active">Active</option><option value="expired">Expired</option><option value="expiring_soon">Expiring Soon</option></select></div>
                <div><label className="form-label">Notification Number</label><select aria-label="Notification Number" className={controlClass} value={filters.notification_number || ""} onChange={(e) => setFilters({ ...filters, notification_number: e.target.value })}><option value="">All</option>{notificationOptions.map(option => <option key={option.value} value={option.value}>{option.display_name}</option>)}</select></div>
                <div><label className="form-label">HS Code</label><input aria-label="HS Code" className={controlClass} value={filters.hs_code || ""} onChange={(e) => setFilters({ ...filters, hs_code: e.target.value })} /></div>
                <div><label className="form-label">Is Restricted</label><select aria-label="Is Restricted" className={controlClass} value={filters.is_restricted || "all"} onChange={(e) => setFilters({ ...filters, is_restricted: e.target.value })}><option value="all">All</option><option value="true">Restricted</option><option value="false">Not Restricted</option></select></div>
            </FilterGroup>
            <FilterGroup title="Purchase and debit">
                <div><label className="form-label text-xs">Debit Based On</label><select aria-label="Debit Based On" className={controlClass} value={filters.debit_based_on || "PLAN"} onChange={(e) => setFilters({ ...filters, debit_based_on: e.target.value, item_id: "" })}><option value="PLAN">Plan</option><option value="ACTUAL">Actual</option></select></div>
                <div><label className="form-label">Purchase Status</label><Select aria-label="Purchase Status" isMulti isClearable value={filters.purchase_status ? filters.purchase_status.split(',').map(s => purchaseStatusOptions.find(o => o.value === s) || { value: s, label: s }) : []} onChange={(selected) => setFilters({ ...filters, purchase_status: selected ? selected.map(s => s.value).join(',') : "" })} options={purchaseStatusOptions} placeholder="All" className="basic-multi-select" classNamePrefix="select" /></div>
            </FilterGroup>
            <FilterGroup title="Expiry">
                <div className="sm:col-span-2"><DateRangeFilter label="Expiry Date" fromId={`${id}-expiry-from`} toId={`${id}-expiry-to`} className="space-y-1 [&_input]:h-8" fromValue={filters.expiry_date_from || ""} toValue={filters.expiry_date_to || ""} onFromChange={(v) => setFilters({ ...filters, expiry_date_from: v })} onToChange={(v) => setFilters({ ...filters, expiry_date_to: v })} onClear={() => setFilters({ ...filters, expiry_date_from: "", expiry_date_to: "" })} /></div>
            </FilterGroup>
        </div>
    );
}
