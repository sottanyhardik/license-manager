import { useEffect, useMemo, useRef, useState } from "react";
import { fetchAllPages } from "@/hooks/fetchAllPages";
import { useDebouncedFilters } from "@/hooks/useDebounce";
import { usePurchaseStatusOptions, useSionNormOptions } from "@/hooks/useMasterOptions";
import { normalizeReportNumber, type ReportFilterValues } from "./reportQueryString";

export type SelectOption = { value: string; label: string };

/** Order-independent: is `selected` exactly the full active-options set? */
function isDefaultSelection(selected: string[], options: SelectOption[]): boolean {
    if (selected.length !== options.length) return false;
    const optionValues = new Set(options.map((o) => o.value));
    return selected.every((value) => optionValues.has(value));
}

/**
 * Encapsulates every filter used by the Item Report and Planned Report
 * pages: state, change handlers, "clear filters", and the shared
 * debounce wiring that drives when the report actually reloads.
 *
 * Both reports use the exact same filter set (item names, companies,
 * balance thresholds, license status, purchase status, norms,
 * notifications, product description / HSN search, expiry range).
 */
/** Item Report Planning Status filter (server-side `planning_status`). */
export type PlanningStatus = "all" | "planned" | "unplanned";

export function useItemReportFilters(delay = 500, initial?: URLSearchParams) {
    const values = (name: string) => initial?.get(name)?.split(",").filter(Boolean) ?? [];
    const [selectedItemNames, setSelectedItemNames] = useState<unknown[]>(() => values("item_names"));
    const [minBalance, setMinBalance] = useState(() => normalizeReportNumber(initial?.get("min_balance"), 200));
    const [minAvailQty, setMinAvailQty] = useState(() => normalizeReportNumber(initial?.get("min_avail_qty")));
    const [licenseStatus, setLicenseStatus] = useState(() => initial?.get("license_status") || "active");
    const [selectedCompanies, setSelectedCompanies] = useState<unknown[]>(() => values("company_ids"));
    const [excludeCompanies, setExcludeCompanies] = useState<unknown[]>(() => values("exclude_company_ids"));
    const [isRestricted, setIsRestricted] = useState(() => initial?.get("is_restricted") || "all"); // 'all', 'true', 'false'
    // Purchase Status options + default selection both come from the
    // Purchase Status master (never hardcoded) — see useMasterOptions.ts.
    // Default = every status the master currently marks active, applied
    // once as soon as the master data loads (see effect below).
    const { options: purchaseStatusOptions, loading: purchaseStatusLoading } = usePurchaseStatusOptions({ includeUnassigned: true });
    const { options: normOptions } = useSionNormOptions();
    const [purchaseStatus, setPurchaseStatus] = useState(() => values("purchase_status"));
    const purchaseStatusDefaultApplied = useRef(initial?.has("purchase_status") ?? false);
    useEffect(() => {
        if (!purchaseStatusDefaultApplied.current && purchaseStatusOptions.length > 0) {
            purchaseStatusDefaultApplied.current = true;
            setPurchaseStatus(purchaseStatusOptions.map((o) => o.value));
        }
    }, [purchaseStatusOptions]);
    const [productDescSearch, setProductDescSearch] = useState("");
    const [hsnCodeSearch, setHsnCodeSearch] = useState('');
    const [selectedNorms, setSelectedNorms] = useState(() => values("norms"));
    const [selectedNotifications, setSelectedNotifications] = useState(() => values("notification_numbers"));
    const [notificationOptions, setNotificationOptions] = useState<SelectOption[]>([]);
    const [expiryDateFrom, setExpiryDateFrom] = useState(() => initial?.get("expiry_date_from") ?? "");
    const [expiryDateTo, setExpiryDateTo] = useState(() => initial?.get("expiry_date_to") ?? "");
    const [planningStatus, setPlanningStatus] = useState<PlanningStatus>(() => {
        const status = initial?.get("planning_status");
        return status === "all" || status === "unplanned" ? status : "planned";
    });
    const [licenseNumbers, setLicenseNumbers] = useState(() => initial?.get("license_numbers") ?? "");
    const [unmappedItems] = useState(() => initial?.get("unmapped_items") === "1");

    useEffect(() => {
        let isMounted = true;

        const fetchNotificationOptions = async () => {
            try {
                const results = await fetchAllPages<{ code: string; label?: string }>(
                    'masters/notification-numbers/', { ordering: 'code' },
                );
                if (isMounted) {
                    setNotificationOptions(
                        results.map(({code, label}: {code: string; label?: string}) => ({
                            value: code,
                            label: label ? `${code} — ${label}` : code,
                        }))
                    );
                }
            } catch {
                if (isMounted) {
                    setNotificationOptions([]);
                }
            }
        };

        fetchNotificationOptions();

        return () => {
            isMounted = false;
        };
    }, []);

    // Coalesce changes to the standard controls.
    const filters: ReportFilterValues = useMemo(() => ({
        selectedItemNames,
        minBalance,
        minAvailQty,
        licenseStatus,
        selectedCompanies,
        excludeCompanies,
        isRestricted,
        purchaseStatus,
        productDescSearch,
        hsnCodeSearch,
        selectedNorms,
        selectedNotifications,
        expiryDateFrom,
        expiryDateTo,
        planningStatus,
        licenseNumbers,
        unmappedItems: unmappedItems ? "1" : "",
    }), [selectedItemNames, minBalance, minAvailQty, licenseStatus, selectedCompanies, excludeCompanies, isRestricted, purchaseStatus, productDescSearch, hsnCodeSearch, selectedNorms, selectedNotifications, expiryDateFrom, expiryDateTo, planningStatus, licenseNumbers, unmappedItems]);

    const { debouncedFilters, isPending } = useDebouncedFilters(filters, delay);

    const handleItemNameChange = (values: unknown[] | null) => {
        setSelectedItemNames(values || []);
    };

    const handleCompanyChange = (values: unknown[] | null) => {
        setSelectedCompanies(values || []);
    };

    const handleExcludeCompanyChange = (values: unknown[] | null) => {
        setExcludeCompanies(values || []);
    };

    const handlePurchaseStatusChange = (values: string[] | null) => {
        setPurchaseStatus(values || []);
    };

    const handleNormsChange = (values: string[] | null) => {
        setSelectedNorms(values || []);
    };

    const handleNotificationsChange = (values: string[] | null) => {
        setSelectedNotifications(values || []);
    };

    const handleClearFilters = () => {
        setSelectedItemNames([]);
        setMinBalance(200);
        setMinAvailQty(0);
        setLicenseStatus('active');
        setSelectedCompanies([]);
        setExcludeCompanies([]);
        setIsRestricted('all');
        // Back to the master's active-status default, not a hardcoded list.
        setPurchaseStatus(purchaseStatusOptions.map((o) => o.value));
        setProductDescSearch('');
        setHsnCodeSearch('');
        setSelectedNorms([]);
        setSelectedNotifications([]);
        setExpiryDateFrom('');
        setExpiryDateTo('');
        setPlanningStatus('planned');
        setLicenseNumbers('');
    };

    const hasActiveFilters = selectedItemNames.length > 0 || minBalance !== 200 || minAvailQty !== 0 || licenseStatus !== 'active' || selectedCompanies.length > 0 || excludeCompanies.length > 0 || isRestricted !== 'all' || !isDefaultSelection(purchaseStatus, purchaseStatusOptions) || productDescSearch !== '' || hsnCodeSearch !== '' || selectedNorms.length > 0 || selectedNotifications.length > 0 || expiryDateFrom !== '' || expiryDateTo !== '' || planningStatus !== 'planned' || licenseNumbers.trim() !== '' || unmappedItems;

    // Whether there's enough of a query to actually load/show a report —
    // matches the "select filters to view report" gating used by both pages.
    const hasQuery = selectedItemNames.length > 0 || Boolean(productDescSearch) || Boolean(hsnCodeSearch);

    return {
        // Values
        selectedItemNames,
        minBalance,
        minAvailQty,
        licenseStatus,
        selectedCompanies,
        excludeCompanies,
        isRestricted,
        purchaseStatus,
        productDescSearch,
        hsnCodeSearch,
        selectedNorms,
        selectedNotifications,
        notificationOptions,
        purchaseStatusOptions,
        purchaseStatusLoading,
        normOptions,
        expiryDateFrom,
        expiryDateTo,
        planningStatus,
        licenseNumbers,

        // Setters (for plain-value controls)
        setSelectedItemNames,
        setMinBalance,
        setMinAvailQty,
        setLicenseStatus,
        setIsRestricted,
        setProductDescSearch,
        setHsnCodeSearch,
        setExpiryDateFrom,
        setExpiryDateTo,
        setPlanningStatus,
        setLicenseNumbers,

        // Change handlers (for react-select / AsyncSelectField controls)
        handleItemNameChange,
        handleCompanyChange,
        handleExcludeCompanyChange,
        handlePurchaseStatusChange,
        handleNormsChange,
        handleNotificationsChange,
        handleClearFilters,

        // Derived
        hasActiveFilters,
        hasQuery,

        // Raw (non-debounced) filters — used for Excel export and the
        // Item Name inline-edit refetch, which both act on the filters as
        // currently displayed rather than the debounced snapshot.
        filters,

        // Debounced filters — drive the actual report GET request.
        debouncedFilters,
        isPending,
    };
}
