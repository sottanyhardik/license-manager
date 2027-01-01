import { useId } from "react";
import { nativeSelectClass } from "@/components/ui/select";
import { selectTheme, skin } from "@/components/reactSelectSkin";
import Select from "react-select";
import AsyncSelectField from "@/components/AsyncSelectField";
import DateRangeFilter from "@/components/DateRangeFilter";
import { Button } from "@/components/ui/button";
import {
    Bell, Building2, CalendarCheck, CalendarRange, DollarSign, FileText, Filter,
    MinusCircle, Package, ScanBarcode, ShieldCheck, ShoppingCart, SlidersHorizontal,
    Tag, Tags, XCircle,
} from "lucide-react";
import { normalizeReportNumber } from "./reportQueryString";
import type { SelectOption } from "./useItemReportFilters";

export interface ItemReportFiltersProps {
    isPending: boolean;
    hasActiveFilters: boolean;
    onClearFilters: () => void;

    minBalance: number;
    onMinBalanceChange: (value: number) => void;
    minAvailQty: number;
    onMinAvailQtyChange: (value: number) => void;
    licenseStatus: string;
    onLicenseStatusChange: (value: string) => void;
    recentlyExpiredDays: string;
    onRecentlyExpiredDaysChange: (value: string) => void;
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

    productDescSearch: string;
    onProductDescSearchChange: (value: string) => void;
    hsnCodeSearch: string;
    onHsnCodeSearchChange: (value: string) => void;

    itemNameOptions: SelectOption[];
    selectedItemNames: unknown[];
    onItemNameChange: (values: unknown[] | null) => void;
}

/** Item Report / Planned Report shared filter panel — presentational, no internal state. */
export default function ItemReportFilters({
    isPending, hasActiveFilters, onClearFilters,
    minBalance, onMinBalanceChange, minAvailQty, onMinAvailQtyChange,
    licenseStatus, onLicenseStatusChange,
    recentlyExpiredDays, onRecentlyExpiredDaysChange,
    expiryDateFrom, onExpiryDateFromChange, expiryDateTo, onExpiryDateToChange,
    selectedCompanies, onCompanyChange, excludeCompanies, onExcludeCompanyChange,
    isRestricted, onIsRestrictedChange,
    purchaseStatusOptions, purchaseStatus, onPurchaseStatusChange,
    normOptions, selectedNorms, onNormsChange,
    notificationOptions, selectedNotifications, onNotificationsChange,
    productDescSearch, onProductDescSearchChange, hsnCodeSearch, onHsnCodeSearchChange,
    itemNameOptions, selectedItemNames, onItemNameChange,
}: ItemReportFiltersProps) {
    const minBalanceId = useId();
    const minAvailQtyId = useId();
    const licenseStatusId = useId();
    const recentlyExpiredId = useId();
    const expiryDateFromId = useId();
    const expiryDateToId = useId();
    const purchaseStatusId = useId();
    const normsId = useId();
    const notificationId = useId();
    const restrictedId = useId();
    const productDescriptionId = useId();
    const hsnCodeId = useId();
    const itemNameFilterId = useId();

    return (
        <div className="row mb-3">
            <div className="col-span-full">
                <div className="surface-card">
                    <div className="flex items-center justify-between border-b border-border px-4 py-2.5">
                        <h2 className="mb-0 flex items-center gap-1.5 text-sm font-semibold">
                            <SlidersHorizontal className="size-4" aria-hidden="true" />
                            Filters
                            {isPending && (
                                <span className="ml-2 flex items-center gap-1 text-xs text-muted-foreground">
                                    <span className="inline-block size-3 animate-spin rounded-full border-2 border-current border-t-transparent" aria-hidden="true" />
                                    Updating...
                                </span>
                            )}
                        </h2>
                        {hasActiveFilters && (
                            <Button variant="outline" size="sm" onClick={onClearFilters} className="h-8 px-3 text-xs">
                                <XCircle className="size-4" />
                                Clear
                            </Button>
                        )}
                    </div>
                    <div style={{ padding: '12px 14px' }}>
                        <div className="grid grid-cols-1 items-end gap-2 sm:grid-cols-2 lg:grid-cols-4 2xl:grid-cols-5">
                            <div>
                                <label className="form-label text-xs font-semibold mb-1 flex items-center gap-1" htmlFor={minBalanceId}>
                                    <DollarSign className="size-3.5" aria-hidden="true" />
                                    Min Balance
                                </label>
                                <select
                                    id={minBalanceId}
                                    className={nativeSelectClass}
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
                            </div>

                            <div>
                                <label className="form-label text-xs font-semibold mb-1 flex items-center gap-1" htmlFor={minAvailQtyId}>
                                    <Package className="size-3.5" aria-hidden="true" />
                                    Min Qty
                                </label>
                                <select
                                    id={minAvailQtyId}
                                    className={nativeSelectClass}
                                    value={minAvailQty}
                                    onChange={(e) => onMinAvailQtyChange(normalizeReportNumber(e.target.value, minAvailQty))}
                                >
                                    <option value="0">0</option>
                                    <option value="100">100</option>
                                    <option value="500">500</option>
                                    <option value="1000">1,000</option>
                                    <option value="5000">5,000</option>
                                    <option value="10000">10,000</option>
                                </select>
                            </div>

                            <div>
                                <label className="form-label text-xs font-semibold mb-1 flex items-center gap-1" htmlFor={licenseStatusId}>
                                    <CalendarCheck className="size-3.5" aria-hidden="true" />
                                    Status
                                </label>
                                <select
                                    id={licenseStatusId}
                                    className={nativeSelectClass}
                                    value={licenseStatus}
                                    onChange={(e) => onLicenseStatusChange(e.target.value)}
                                >
                                    <option value="active">Active</option>
                                    <option value="expiring_soon">Expiring Soon</option>
                                    <option value="expired">Expired</option>
                                    <option value="all">All</option>
                                </select>
                            </div>

                            {licenseStatus === 'active' && (
                                <div>
                                    <label className="form-label text-xs font-semibold mb-1 flex items-center gap-1" htmlFor={recentlyExpiredId}>
                                        <CalendarCheck className="size-3.5" aria-hidden="true" />
                                        Include recently expired (days)
                                    </label>
                                    <input
                                        id={recentlyExpiredId}
                                        type="number"
                                        min="0"
                                        max="365"
                                        step="1"
                                        inputMode="numeric"
                                        placeholder="0 = strict (not expired)"
                                        className={nativeSelectClass}
                                        value={recentlyExpiredDays}
                                        onChange={(e) => onRecentlyExpiredDaysChange(e.target.value)}
                                    />
                                </div>
                            )}

                            <div className="sm:col-span-2 lg:col-span-2">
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

                            <div>
                                <label className="form-label text-xs font-semibold mb-1 flex items-center gap-1">
                                    <Building2 className="size-3.5" aria-hidden="true" />
                                    Include
                                </label>
                                <div style={{minHeight: '32px'}}>
                                    <AsyncSelectField
                                        endpoint="masters/companies/"
                                        labelField="name"
                                        valueField="id"
                                        value={selectedCompanies}
                                        ariaLabel="Include companies"
                                        onChange={onCompanyChange}
                                        isMulti={true}
                                        placeholder="All..."
                                        loadOnMount={false}
                                    />
                                </div>
                            </div>

                            <div>
                                <label className="form-label text-xs font-semibold mb-1 flex items-center gap-1">
                                    <MinusCircle className="size-3.5" aria-hidden="true" />
                                    Exclude
                                </label>
                                <div style={{minHeight: '32px'}}>
                                    <AsyncSelectField
                                        endpoint="masters/companies/"
                                        labelField="name"
                                        valueField="id"
                                        value={excludeCompanies}
                                        ariaLabel="Exclude companies"
                                        onChange={onExcludeCompanyChange}
                                        isMulti={true}
                                        placeholder="None..."
                                        loadOnMount={false}
                                    />
                                </div>
                            </div>
                        </div>

                        <div className="mt-2 grid grid-cols-1 items-start gap-2 sm:grid-cols-2 lg:grid-cols-4 2xl:grid-cols-5">
                            <div>
                                <label className="form-label text-xs font-semibold mb-1 flex items-center gap-1" htmlFor={restrictedId}>
                                    <ShieldCheck className="size-3.5" aria-hidden="true" />
                                    Restricted
                                </label>
                                <select
                                    id={restrictedId}
                                    className={nativeSelectClass}
                                    value={isRestricted}
                                    onChange={(e) => onIsRestrictedChange(e.target.value)}
                                >
                                    <option value="all">All</option>
                                    <option value="true">Restricted</option>
                                    <option value="false">Not Restricted</option>
                                </select>
                            </div>

                            <div className="sm:col-span-2 lg:col-span-2">
                                <label className="form-label text-xs font-semibold mb-1 flex items-center gap-1" htmlFor={purchaseStatusId}>
                                    <ShoppingCart className="size-3.5" aria-hidden="true" />
                                    Purchase Status
                                </label>
                                <Select theme={selectTheme} styles={skin()}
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

                            <div>
                                <label className="form-label text-xs font-semibold mb-1 flex items-center gap-1" htmlFor={normsId}>
                                    <Tags className="size-3.5" aria-hidden="true" />
                                    Norms
                                </label>
                                <Select theme={selectTheme} styles={skin()}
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

                            <div>
                                <label className="form-label text-xs font-semibold mb-1 flex items-center gap-1" htmlFor={notificationId}>
                                    <Bell className="size-3.5" aria-hidden="true" />
                                    Notification
                                </label>
                                <Select theme={selectTheme} styles={skin()}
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
                        </div>

                        <div className="mt-2 grid grid-cols-1 items-start gap-2 sm:grid-cols-2 lg:grid-cols-4 2xl:grid-cols-5">
                            <div className="sm:col-span-1 lg:col-span-2">
                                <label className="form-label text-xs font-semibold mb-1 flex items-center gap-1" htmlFor={productDescriptionId}>
                                    <FileText className="size-3.5" aria-hidden="true" />
                                    Product Desc
                                </label>
                                <input
                                    id={productDescriptionId}
                                    type="text"
                                    className={nativeSelectClass}
                                    placeholder="Search..."
                                    value={productDescSearch}
                                    onChange={(e) => onProductDescSearchChange(e.target.value)}
                                />
                            </div>
                            <div className="sm:col-span-1 lg:col-span-2">
                                <label className="form-label text-xs font-semibold mb-1 flex items-center gap-1" htmlFor={hsnCodeId}>
                                    <ScanBarcode className="size-3.5" aria-hidden="true" />
                                    HSN Code
                                </label>
                                <input
                                    id={hsnCodeId}
                                    type="text"
                                    className={nativeSelectClass}
                                    placeholder="Search..."
                                    value={hsnCodeSearch}
                                    onChange={(e) => onHsnCodeSearchChange(e.target.value)}
                                />
                            </div>
                        </div>

                        <div className="mt-2 grid grid-cols-1 gap-2">
                            <div>
                                <label className="form-label text-xs font-semibold mb-1 flex items-center gap-1" htmlFor={itemNameFilterId}>
                                    <Tag className="size-3.5" aria-hidden="true" />
                                    Item Names
                                </label>
                                <Select theme={selectTheme}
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
                                    styles={skin({ menuPortal: (base) => ({ ...base, zIndex: 9999 }) })}
                                />
                            </div>
                        </div>

                        {hasActiveFilters && (
                            <div className="mt-2.5">
                                <div
                                    className="alert alert-info flex justify-between items-center py-1.5 px-3 mb-0 text-xs">
                                    <div>
                                        <Filter className="size-4" aria-hidden="true" />
                                        <strong>Active Filters:</strong>
                                        {minBalance !== 200 && <span className="chip chip-primary ml-2">Min Balance: ₹{minBalance}</span>}
                                        {minAvailQty !== 0 && <span className="chip chip-primary ml-2">Min Qty: {minAvailQty}</span>}
                                        {licenseStatus !== 'active' && <span className="badge bg-primary ml-2">Status: {licenseStatus.replace(/_/g, ' ')}</span>}
                                        {selectedCompanies.length > 0 && <span className="chip chip-primary ml-2">Incl. Companies: {selectedCompanies.length}</span>}
                                        {excludeCompanies.length > 0 && <span className="chip chip-primary ml-2">Excl. Companies: {excludeCompanies.length}</span>}
                                        {isRestricted !== 'all' && <span className="chip chip-primary ml-2">Is Restricted: {isRestricted === 'true' ? 'Yes' : 'No'}</span>}
                                        {purchaseStatus.length > 0 && purchaseStatus.length < purchaseStatusOptions.length && <span className="chip chip-primary ml-2">Purchase Status: {purchaseStatus.length}</span>}
                                        {selectedItemNames.length > 0 && <span className="chip chip-primary ml-2">Item Names: {selectedItemNames.length}</span>}
                                        {productDescSearch !== '' && <span className="chip chip-primary ml-2">Product Desc: "{productDescSearch}"</span>}
                                        {hsnCodeSearch !== '' && <span className="chip chip-primary ml-2">HSN Code: "{hsnCodeSearch}"</span>}
                                        {selectedNorms.length > 0 && <span className="chip chip-primary ml-2">Norms: {selectedNorms.length}</span>}
                                    </div>
                                </div>
                            </div>
                        )}
                    </div>
                </div>
            </div>
        </div>
    );
}
