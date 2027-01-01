import { useId, useState } from "react";
import { Input } from "@/components/ui/input";
import { nativeSelectClass } from "@/components/ui/select";
import { selectTheme, skin } from "@/components/reactSelectSkin";
import Select from "react-select";
import AsyncSelectField from "../../components/AsyncSelectField";
import DateRangeFilter from "../../components/DateRangeFilter";
import { Building2, CalendarCheck, CalendarRange, DollarSign, Filter, MinusCircle, ShoppingCart, SlidersHorizontal, XCircle } from "lucide-react";
import { normalizeMinBalance } from "./itemPivotFilterHelpers";

type SelectOption = {
    value: string;
    label: string;
};

interface ItemPivotFiltersProps {
    minBalance: number;
    setMinBalance: (v: number) => void;
    licenseStatus: string;
    setLicenseStatus: (v: string) => void;
    recentlyExpiredDays: string;
    setRecentlyExpiredDays: (v: string) => void;
    purchaseStatus: string[];
    setPurchaseStatus: (v: string[]) => void;
    purchaseStatusOptions: SelectOption[];
    expiryDateFrom: string;
    setExpiryDateFrom: (v: string) => void;
    expiryDateTo: string;
    setExpiryDateTo: (v: string) => void;
    selectedCompanies: unknown[];
    handleCompanyChange: (v: unknown) => void;
    excludeCompanies: unknown[];
    handleExcludeCompanyChange: (v: unknown) => void;
    hasActiveFilters: boolean | string;
    handleClearFilters: () => void;
    isDefaultPurchaseStatus: boolean;
    licenseNumbers?: string;
    setLicenseNumbers?: (v: string) => void;
}

const BALANCE_OPTIONS = [
    { value: -999999, label: "All (Including Negative)" },
    { value: 0, label: "Rs. 0 or Above" },
    { value: 100, label: "Rs. 100" },
    { value: 200, label: "Rs. 200" },
    { value: 500, label: "Rs. 500" },
    { value: 1000, label: "Rs. 1,000" },
    { value: 5000, label: "Rs. 5,000" },
    { value: 10000, label: "Rs. 10,000" },
] as const;

/** Item Pivot report filter card — extracted verbatim from ItemPivotReport. */
export default function ItemPivotFilters({
    minBalance, setMinBalance, licenseStatus, setLicenseStatus, recentlyExpiredDays, setRecentlyExpiredDays,
    purchaseStatus, setPurchaseStatus, purchaseStatusOptions,
    expiryDateFrom, setExpiryDateFrom, expiryDateTo, setExpiryDateTo,
    selectedCompanies, handleCompanyChange, excludeCompanies, handleExcludeCompanyChange,
    hasActiveFilters, handleClearFilters, isDefaultPurchaseStatus,
    licenseNumbers = "", setLicenseNumbers,
}: ItemPivotFiltersProps) {
    const [licDraft, setLicDraft] = useState<string | null>(null); // applied on blur/Enter to avoid a reload per keystroke
    const minBalanceId = useId();
    const licenseStatusId = useId();
    const recentlyExpiredId = useId();
    const purchaseStatusId = useId();
    const expiryDateFromId = useId();
    const expiryDateToId = useId();
    const menuPortalTarget = typeof document !== "undefined" ? document.body : undefined;
    const activeFiltersVisible = Boolean(hasActiveFilters);

    return (
        <div className="mb-4 overflow-hidden rounded-xl border border-border bg-card shadow-sm">
            <div className="flex flex-col items-start justify-between gap-2 border-b border-border px-3 py-3 sm:flex-row sm:items-center sm:gap-0 sm:px-4">
                <h2 className="mb-0 flex items-center gap-2 text-base font-semibold">
                    <SlidersHorizontal className="size-4" aria-hidden="true" />
                    Filters
                </h2>
                {activeFiltersVisible && (
                    <button
                        type="button"
                        className="flex cursor-pointer items-center gap-1.5 rounded-md border border-border bg-card px-2.5 py-1.5 text-xs font-medium text-muted-foreground hover:bg-muted focus-visible:outline-2 focus-visible:outline-ring"
                        onClick={handleClearFilters}
                    >
                        <XCircle className="size-4" aria-hidden="true" />
                        <span className="hidden sm:inline">Clear Filters</span>
                        <span className="sm:hidden">Clear</span>
                    </button>
                )}
            </div>
            <div className="px-3 py-3 sm:px-4 sm:py-4">
                <div className="grid grid-cols-1 items-end gap-2 sm:grid-cols-2 sm:gap-3 lg:grid-cols-4 lg:gap-4">
                    <div>
                        <label className="mb-1.5 flex items-center gap-2 text-xs font-semibold text-muted-foreground" htmlFor={minBalanceId}>
                            <DollarSign className="size-4" aria-hidden="true" />
                            Minimum Balance (CIF)
                        </label>
                        <select
                            id={minBalanceId}
                            className={nativeSelectClass}
                            value={minBalance}
                            onChange={(e) => setMinBalance(normalizeMinBalance(e.target.value, minBalance))}
                        >
                            {BALANCE_OPTIONS.map((option) => (
                                <option key={option.value} value={option.value}>{option.label}</option>
                            ))}
                        </select>
                    </div>

                    <div>
                        <label className="mb-1.5 flex items-center gap-2 text-xs font-semibold text-muted-foreground" htmlFor={licenseStatusId}>
                            <CalendarCheck className="size-4" aria-hidden="true" />
                            License Status
                        </label>
                        <select
                            id={licenseStatusId}
                            className={nativeSelectClass}
                            value={licenseStatus}
                            onChange={(e) => setLicenseStatus(e.target.value)}
                        >
                            <option value="active">Active (not expired)</option>
                            <option value="expiring_soon">Expiring Soon (30 days or less)</option>
                            <option value="expired">Expired</option>
                            <option value="all">All</option>
                        </select>
                    </div>

                    {licenseStatus === "active" && (
                        <div>
                            <label className="mb-1.5 flex items-center gap-2 text-xs font-semibold text-muted-foreground" htmlFor={recentlyExpiredId}>
                                <CalendarCheck className="size-4" aria-hidden="true" />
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
                                onChange={(e) => setRecentlyExpiredDays(e.target.value)}
                            />
                        </div>
                    )}

                    <div className="sm:col-span-2">
                        <label className="mb-1.5 flex items-center gap-2 text-xs font-semibold text-muted-foreground" htmlFor={purchaseStatusId}>
                            <ShoppingCart className="size-4" aria-hidden="true" />
                            Purchase Status
                        </label>
                        <Select theme={selectTheme}
                            inputId={purchaseStatusId}
                            isMulti
                            isClearable
                            options={purchaseStatusOptions}
                            value={purchaseStatusOptions.filter((option) => purchaseStatus.includes(option.value))}
                            onChange={(selected) => setPurchaseStatus(selected ? selected.map((option) => option.value) : [])}
                            placeholder="Select purchase status..."
                            classNamePrefix="select"
                            menuPortalTarget={menuPortalTarget}
                            menuPosition="fixed"
                            closeMenuOnScroll
                            styles={skin({
                                menuPortal: (base) => ({ ...base, zIndex: 9999 }),
                                control: (base) => ({ ...base, minHeight: "38px" }),
                                valueContainer: (base) => ({ ...base, maxHeight: "76px", overflowY: "auto" }),
                            })}
                        />
                    </div>

                    <div className="sm:col-span-2">
                        <DateRangeFilter
                            label="Expiry Date"
                            icon={CalendarRange}
                            fromId={expiryDateFromId}
                            toId={expiryDateToId}
                            fromValue={expiryDateFrom}
                            toValue={expiryDateTo}
                            onFromChange={setExpiryDateFrom}
                            onToChange={setExpiryDateTo}
                            onClear={() => { setExpiryDateFrom(""); setExpiryDateTo(""); }}
                        />
                    </div>

                    <div>
                        <div className="mb-1.5 flex items-center gap-2 text-xs font-semibold text-muted-foreground">
                            <Building2 className="size-4" aria-hidden="true" />
                            Include Companies
                        </div>
                        <div style={{ minHeight: "38px" }}>
                            <AsyncSelectField
                                endpoint="masters/companies/"
                                labelField="name"
                                valueField="id"
                                value={selectedCompanies}
                                ariaLabel="Include companies"
                                onChange={handleCompanyChange}
                                isMulti={true}
                                placeholder="All companies..."
                                loadOnMount={false}
                            />
                        </div>
                    </div>

                    <div>
                        <div className="mb-1.5 flex items-center gap-2 text-xs font-semibold text-muted-foreground">
                            <MinusCircle className="size-4" aria-hidden="true" />
                            Exclude Companies
                        </div>
                        <div style={{ minHeight: "38px" }}>
                            <AsyncSelectField
                                endpoint="masters/companies/"
                                labelField="name"
                                valueField="id"
                                value={excludeCompanies}
                                ariaLabel="Exclude companies"
                                onChange={handleExcludeCompanyChange}
                                isMulti={true}
                                placeholder="None excluded..."
                                loadOnMount={false}
                            />
                        </div>
                    </div>
                </div>

                {setLicenseNumbers && (
                    <div className="mt-2 sm:mt-3">
                        <label className="mb-1.5 block text-xs font-semibold text-muted-foreground" htmlFor="pivot-license-numbers">
                            License numbers (comma separated; ignores all other filters)
                        </label>
                        <Input
                            id="pivot-license-numbers"
                            className="font-mono tabular-nums"
                            placeholder="0311000001, 0311000002"
                            value={licDraft ?? licenseNumbers}
                            onChange={(e) => setLicDraft(e.target.value)}
                            onBlur={() => { if (licDraft !== null) { setLicenseNumbers(licDraft); setLicDraft(null); } }}
                            onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); }}
                        />
                    </div>
                )}

                {activeFiltersVisible && (
                    <div className="mt-2 sm:mt-3">
                        <div role="status" className="alert alert-info mb-0 flex flex-wrap items-center gap-1 py-2 sm:gap-1.5">
                            <div className="flex items-center gap-1">
                                <Filter className="size-3.5 sm:size-4" aria-hidden="true" />
                                <strong className="text-xs sm:text-sm">Active Filters:</strong>
                            </div>
                            <div className="flex flex-wrap gap-1 sm:gap-1.5">
                                {!isDefaultPurchaseStatus && (
                                    <span className="chip chip-primary text-xs">
                                        Purchase: {purchaseStatus.length > 0 ? purchaseStatus.join(", ") : "none"}
                                    </span>
                                )}
                                {licenseNumbers && <span className="chip chip-primary text-xs">Licenses: {licenseNumbers}</span>}
                                {minBalance !== 200 && <span className="chip chip-primary text-xs">Min Balance: Rs.{minBalance}</span>}
                                {licenseStatus !== "active" && (
                                    <span className="chip chip-primary text-xs">Status: {licenseStatus.replace("_", " ")}</span>
                                )}
                                {expiryDateFrom && <span className="chip chip-primary text-xs">Expiry From: {expiryDateFrom}</span>}
                                {expiryDateTo && <span className="chip chip-primary text-xs">Expiry To: {expiryDateTo}</span>}
                                {selectedCompanies.length > 0 && (
                                    <span className="chip chip-primary text-xs">Incl. Companies: {selectedCompanies.length}</span>
                                )}
                                {excludeCompanies.length > 0 && (
                                    <span className="chip chip-primary text-xs">Excl. Companies: {excludeCompanies.length}</span>
                                )}
                            </div>
                        </div>
                    </div>
                )}
            </div>
        </div>
    );
}
