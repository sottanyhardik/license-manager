import { useId } from "react";
import Select from "react-select";
import AsyncSelectField from "@/components/AsyncSelectField";
import DateRangeFilter from "@/components/DateRangeFilter";
import { CalendarRange } from "lucide-react";
import { Button } from "@/components/ui/button";
import { normalizeReportNumber } from "./reportQueryString";
import type { SelectOption } from "./useItemReportFilters";

export interface ItemReportFiltersProps {
    isPending?: boolean;
    hasActiveFilters?: boolean;
    onClearFilters?: () => void;
    productDescSearch?: string;
    onProductDescSearchChange?: (value: string) => void;

    minBalance: number;
    onMinBalanceChange: (value: number) => void;
    minAvailQty: number;
    itemReport?: boolean;
    productView?: boolean;
    onMinAvailQtyChange: (value: number) => void;
    licenseStatus: string;
    onLicenseStatusChange: (value: string) => void;
    expiryDateFrom: string;
    onExpiryDateFromChange: (value: string) => void;
    expiryDateTo: string;
    onExpiryDateToChange: (value: string) => void;

    selectedCompanies: unknown[];
    onCompanyChange: (values: unknown[] | null) => void;
    excludeCompanies: unknown[];
    onExcludeCompanyChange: (values: unknown[] | null) => void;

    isRestricted: string;
    onIsRestrictedChange: (value: string) => void;

    purchaseStatusOptions: SelectOption[];
    purchaseStatus: string[];
    onPurchaseStatusChange: (values: string[] | null) => void;

    normOptions: SelectOption[];
    selectedNorms: string[];
    onNormsChange: (values: string[] | null) => void;

    notificationOptions: SelectOption[];
    selectedNotifications: string[];
    onNotificationsChange: (values: string[] | null) => void;

    hsnCodeSearch?: string;
    onHsnCodeSearchChange?: (value: string) => void;

    itemNameOptions: SelectOption[];
    selectedItemNames: unknown[];
    onItemNameChange: (values: unknown[] | null) => void;

    /** Item Report only — when `onLicenseNumbersChange` is omitted the input is not rendered. */
    licenseNumbers?: string;
    onLicenseNumbersChange?: (value: string) => void;
}

/** Item Report / Planned Report shared filter panel — presentational, no internal state. */
export default function ItemReportFilters({
    isPending, hasActiveFilters, onClearFilters,
    productDescSearch, onProductDescSearchChange,
    minBalance, onMinBalanceChange, minAvailQty, onMinAvailQtyChange, itemReport, productView,
    licenseStatus, onLicenseStatusChange,
    expiryDateFrom, onExpiryDateFromChange, expiryDateTo, onExpiryDateToChange,
    selectedCompanies, onCompanyChange, excludeCompanies, onExcludeCompanyChange,
    isRestricted, onIsRestrictedChange,
    purchaseStatusOptions, purchaseStatus, onPurchaseStatusChange,
    normOptions, selectedNorms, onNormsChange,
    notificationOptions, selectedNotifications, onNotificationsChange,
    hsnCodeSearch, onHsnCodeSearchChange,
    itemNameOptions, selectedItemNames, onItemNameChange,
    licenseNumbers = '', onLicenseNumbersChange,
}: ItemReportFiltersProps) {
    const minBalanceId = useId();
    const minAvailQtyId = useId();
    const licenseStatusId = useId();
    const expiryDateFromId = useId();
    const expiryDateToId = useId();
    const purchaseStatusId = useId();
    const normsId = useId();
    const notificationId = useId();
    const restrictedId = useId();
    const productDescriptionId = useId();
    const hsnCodeId = useId();
    const licenseNumbersId = useId();
    const itemNameFilterId = useId();

    const fields = (
        <>
            <div className="min-w-0">
                <label className="mb-2 block text-sm font-medium" htmlFor={minBalanceId}>
                    Min Balance
                </label>
                <select
                    id={minBalanceId}
                    className="flex h-10 w-full rounded-lg border border-input bg-card px-3 py-2 text-sm shadow-sm outline-none focus-visible:border-ring"
                    value={minBalance}
                    onChange={(e) => onMinBalanceChange(normalizeReportNumber(e.target.value, minBalance))}
                >
                    <option value="100">₹ 100</option>
                    <option value="200">₹ 200</option>
                    <option value="500">₹ 500</option>
                    <option value="1000">₹ 1,000</option>
                    <option value="5000">₹ 5,000</option>
                    <option value="10000">₹ 10,000</option>
                </select>
                <p className="mt-0.5 text-[10px] text-muted-foreground">Filters on {productView ? "live licence balance" : "live item available value"}.</p>
            </div>

            <div className="min-w-0">
                <label className="mb-2 block text-sm font-medium" htmlFor={minAvailQtyId}>
                    Min Qty
                </label>
                <select
                    id={minAvailQtyId}
                    className="flex h-10 w-full rounded-lg border border-input bg-card px-3 py-2 text-sm shadow-sm outline-none focus-visible:border-ring"
                    value={minAvailQty}
                    onChange={(e) => onMinAvailQtyChange(normalizeReportNumber(e.target.value, minAvailQty))}
                >
                    <option value="0">0</option>
                    {itemReport && <option value="10">10</option>}
                    {itemReport && <option value="50">50</option>}
                    <option value="100">100</option>
                    <option value="500">500</option>
                    <option value="1000">1,000</option>
                    <option value="5000">5,000</option>
                    <option value="10000">10,000</option>
                </select>
            </div>

            <div className="min-w-0">
                <label className="mb-2 block text-sm font-medium" htmlFor={licenseStatusId}>
                    Status
                </label>
                <select
                    id={licenseStatusId}
                    className="flex h-10 w-full rounded-lg border border-input bg-card px-3 py-2 text-sm shadow-sm outline-none focus-visible:border-ring"
                    value={licenseStatus}
                    onChange={(e) => onLicenseStatusChange(e.target.value)}
                >
                    <option value="active">Active</option>
                    <option value="expiring_soon">Expiring Soon</option>
                    <option value="expired">Expired</option>
                    <option value="all">All</option>
                </select>
            </div>

            <div className="md:col-span-2">
                <DateRangeFilter
                    label="Expiry"
                    icon={CalendarRange}
                    fromId={expiryDateFromId}
                    toId={expiryDateToId}
                    fromValue={expiryDateFrom}
                    toValue={expiryDateTo}
                    onFromChange={onExpiryDateFromChange}
                    onToChange={onExpiryDateToChange}
                    onClear={() => { onExpiryDateFromChange(""); onExpiryDateToChange(""); }}
                />
            </div>

            <div className="min-w-0">
                <label className="mb-2 block text-sm font-medium">
                    Include
                </label>
                <div style={{minHeight: '32px'}}>
                    <AsyncSelectField
                        endpoint="masters/companies/"
                        labelField="name"
                        valueField="id"
                        value={selectedCompanies}
                        onChange={onCompanyChange}
                        isMulti={true}
                        placeholder="All..."
                        loadOnMount={false}
                    />
                </div>
            </div>

            <div className="min-w-0">
                <label className="mb-2 block text-sm font-medium">
                    Exclude
                </label>
                <div style={{minHeight: '32px'}}>
                    <AsyncSelectField
                        endpoint="masters/companies/"
                        labelField="name"
                        valueField="id"
                        value={excludeCompanies}
                        onChange={onExcludeCompanyChange}
                        isMulti={true}
                        placeholder="None..."
                        loadOnMount={false}
                    />
                </div>
            </div>
            <div className="min-w-0">
                <label className="mb-2 block text-sm font-medium" htmlFor={restrictedId}>
                    Restricted
                </label>
                <select
                    id={restrictedId}
                    className="flex h-10 w-full rounded-lg border border-input bg-card px-3 py-2 text-sm shadow-sm outline-none focus-visible:border-ring"
                    value={isRestricted}
                    onChange={(e) => onIsRestrictedChange(e.target.value)}
                >
                    <option value="all">All</option>
                    <option value="true">Restricted</option>
                    <option value="false">Not Restricted</option>
                </select>
            </div>

            <div className="md:col-span-2">
                <label className="mb-2 block text-sm font-medium" htmlFor={purchaseStatusId}>
                    Purchase Status
                </label>
                <Select
                    inputId={purchaseStatusId}
                    isMulti
                    isClearable
                    value={purchaseStatusOptions.filter(opt => purchaseStatus.includes(opt.value))}
                    onChange={(selected) => onPurchaseStatusChange(selected ? selected.map(s => s.value) : [])}
                    options={purchaseStatusOptions}
                    placeholder="All statuses"
                    className="basic-multi-select"
                    classNamePrefix="select"
                />
            </div>

            <div className="min-w-0">
                <label className="mb-2 block text-sm font-medium" htmlFor={normsId}>
                    Norms
                </label>
                <Select
                    inputId={normsId}
                    isMulti
                    isClearable
                    value={normOptions.filter(opt => selectedNorms.includes(opt.value))}
                    onChange={(selected) => onNormsChange(selected ? selected.map(s => s.value) : [])}
                    options={normOptions}
                    placeholder="Select..."
                    className="basic-multi-select"
                    classNamePrefix="select"
                />
            </div>

            <div className="min-w-0">
                <label className="mb-2 block text-sm font-medium" htmlFor={notificationId}>
                    Notification
                </label>
                <Select
                    inputId={notificationId}
                    isMulti
                    isClearable
                    value={notificationOptions.filter(opt => selectedNotifications.includes(opt.value))}
                    onChange={(selected) => onNotificationsChange(selected ? selected.map(s => s.value) : [])}
                    options={notificationOptions}
                    placeholder="Select..."
                    className="basic-multi-select"
                    classNamePrefix="select"
                />
            </div>
            {onProductDescSearchChange && (
                <div className="min-w-0">
                    <label className="mb-2 block text-sm font-medium" htmlFor={productDescriptionId}>Product description</label>
                    <input id={productDescriptionId} type="text"
                           className="flex h-10 w-full rounded-lg border border-input bg-card px-3 py-2 text-sm shadow-sm outline-none focus-visible:border-ring"
                           value={productDescSearch ?? ""} onChange={(event) => onProductDescSearchChange(event.target.value)} />
                </div>
            )}
            {onHsnCodeSearchChange && <div className="min-w-0">
                <label className="mb-2 block text-sm font-medium" htmlFor={hsnCodeId}>
                    HSN Code
                </label>
                <input
                    id={hsnCodeId}
                    type="text"
                    className="flex h-10 w-full rounded-lg border border-input bg-card px-3 py-2 text-sm shadow-sm outline-none focus-visible:border-ring"
                    placeholder="Search..."
                    value={hsnCodeSearch ?? ""}
                    onChange={(e) => onHsnCodeSearchChange(e.target.value)}
                />
            </div>}
            {onLicenseNumbersChange && (
                <div className="min-w-0">
                    <label className="mb-2 block text-sm font-medium" htmlFor={licenseNumbersId}>
                        Licence numbers
                    </label>
                    <input
                        id={licenseNumbersId}
                        type="text"
                        className="flex h-10 w-full rounded-lg border border-input bg-card px-3 py-2 text-sm shadow-sm outline-none focus-visible:border-ring"
                        placeholder="Comma or space separated…"
                        value={licenseNumbers}
                        onChange={(e) => onLicenseNumbersChange(e.target.value)}
                    />
                </div>
            )}
            <div className="min-w-0">
                <label className="mb-2 block text-sm font-medium" htmlFor={itemNameFilterId}>
                    Item Names
                </label>
                <Select
                    inputId={itemNameFilterId}
                    isMulti
                    isClearable
                    value={itemNameOptions.filter(opt => selectedItemNames.includes(opt.value))}
                    onChange={(selected) => onItemNameChange(selected ? selected.map(s => s.value) : [])}
                    options={itemNameOptions}
                    placeholder="Select item names..."
                    className="basic-multi-select"
                    classNamePrefix="select"
                    // Portal the menu to <body> so it isn't clipped/hidden behind the
                    // report card below the filter panel.
                    menuPortalTarget={typeof document !== 'undefined' ? document.body : undefined}
                    menuPosition="fixed"
                    styles={{ menuPortal: (base) => ({ ...base, zIndex: 9999 }) }}
                />
            </div>
        </>
    );
    if (!onClearFilters) return fields;
    return (
        <section className="surface-card mb-3">
            <div className="flex items-center justify-between border-b border-border px-4 py-2.5">
                <h5 className="mb-0 text-sm font-semibold">
                    Filters {isPending && <span role="status" className="text-xs text-muted-foreground">Updating…</span>}
                </h5>
                {hasActiveFilters && <Button variant="outline" size="sm" onClick={onClearFilters}>Clear</Button>}
            </div>
            <div className="grid grid-cols-1 gap-2 p-4 sm:grid-cols-2 lg:grid-cols-4 2xl:grid-cols-5">{fields}</div>
        </section>
    );
}
