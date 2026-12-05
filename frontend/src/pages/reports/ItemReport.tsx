import { reportQueryString } from "./itemReport/reportQueryString";
import { useSearchParams } from "react-router-dom";
import { ItemReportRules } from "./itemReport/ItemReportRules";
import { hasIncompleteCondition, readRule } from "./itemReport/ruleState";
import { useDebounce } from "@/hooks/useDebounce";
import type { RuleGroup } from "@/api/planningRuleApi";
import { memo, useCallback, useContext, useEffect, useMemo, useState, useSyncExternalStore } from "react";
import { Card, CardContent } from "@/components/ui/card";
import { AuthContext } from "@/context/AuthContext";
import { ROLES } from "@/routes/authorizationRoles";
import { createItemNameUpdates } from "./itemReport/itemNameUpdates";
import { toast } from "sonner";
import { licenceItemTotals } from "./itemReport/licenceItemTableData";
import { downloadLicenceItems } from "./itemReport/exportLicenceItems";
import { Button } from "@/components/ui/button";
import { FileSpreadsheet, Loader2, Tag, X } from "lucide-react";
import { usePagination } from "@/hooks/usePagination";
import DataPagination from "@/components/DataPagination";
import { WorkspaceTitle, WorkspaceToolbar } from "@/components/workspace/WorkspaceToolbar";
import { EmptyState, SearchInput } from "@/components/shared";
import { TableSkeletonLoader } from "@/components/LoadingFallback";
import ActiveFilters, { type ActiveFilterItem } from "@/components/ActiveFilters";
import { useItemReportFilters } from "./itemReport/useItemReportFilters";
import { useItemReportData } from "./itemReport/useItemReportData";
import ItemReportFilters from "./itemReport/ItemReportFilters";
import LicenceItemList, { type LicenceItemRow, type LicenceSort, type LicenceSortField } from "./itemReport/LicenceItemList";
import type { SelectOption } from "./itemReport/useItemReportFilters";
import ReconciliationBadge from "./itemReport/ReconciliationBadge";
import ProductDrilldown from "./itemReport/ProductDrilldown";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useItemReportProducts } from "./itemReport/useItemReportProducts";
import { buildItemReportPath } from "./reportPaths";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import type { PlanningStatus } from "./itemReport/useItemReportFilters";

const buildImportListPath: typeof buildItemReportPath = (options) => {
    const path = buildItemReportPath(options);
    return options.format === "json" ? `${path}&layout=list` : path;
};

const standardFilterKeys = [
    "item_names", "company_ids", "exclude_company_ids", "min_balance", "min_avail_qty", "license_status",
    "is_restricted", "purchase_status", "norms", "notification_numbers", "expiry_date_from", "expiry_date_to",
    "planning_status", "license_numbers", "unmapped_items",
];

const PLANNING_STATUS_OPTIONS: { value: PlanningStatus; label: string }[] = [
    { value: "planned", label: "Planned only" },
    { value: "all", label: "All licences" },
    { value: "unplanned", label: "Unplanned only" },
];

type ReportView = "product" | "import";

const VIEW_OPTIONS: { value: ReportView; label: string }[] = [
    { value: "product", label: "By product (Item Name × SION)" },
    { value: "import", label: "By import item" },
];

const EMPTY_MESSAGE: Record<PlanningStatus, string> = {
    all: "No items found",
    planned: "No planned items match the current filters",
    unplanned: "No unplanned items match the current filters",
};



export default function ItemReport() {
    const [params, setParams] = useSearchParams();
    const {
        selectedItemNames, minBalance, minAvailQty, licenseStatus, selectedCompanies, excludeCompanies,
        isRestricted, purchaseStatus, selectedNorms, selectedNotifications,
        notificationOptions, purchaseStatusOptions, purchaseStatusLoading, normOptions, expiryDateFrom, expiryDateTo, planningStatus, setPlanningStatus, licenseNumbers, setLicenseNumbers,
        setMinBalance, setMinAvailQty, setLicenseStatus, setIsRestricted,
        setExpiryDateFrom, setExpiryDateTo,
        handleItemNameChange, handleCompanyChange, handleExcludeCompanyChange, handlePurchaseStatusChange,
        handleNormsChange, handleNotificationsChange, handleClearFilters,
        hasActiveFilters, debouncedFilters: standardFilters, isPending,
    } = useItemReportFilters(300, params);
    const appliedRule = params.get("rule") ?? "";
    const [rule, setRule] = useState(() => readRule(appliedRule));
    const search = params.get("search") ?? "";
    const [searchReset, setSearchReset] = useState(0);
    useEffect(() => setRule(readRule(appliedRule)), [appliedRule]);
    const draftRule = rule.conditions.length && !hasIncompleteCondition(rule) ? JSON.stringify(rule) : "";
    const appliedEditorRule = useMemo(() => appliedRule ? JSON.stringify(readRule(appliedRule)) : "", [appliedRule]);
    const previewRule = draftRule === appliedEditorRule ? "" : draftRule;
    const debouncedPreview = useDebounce(previewRule, 300) as string;
    const previewPending = Boolean(previewRule && previewRule !== debouncedPreview);
    const effectiveRule = previewRule && debouncedPreview ? debouncedPreview : appliedRule;
    const debouncedFilters = useMemo(() => ({ ...standardFilters, search, rule: effectiveRule }),
        [standardFilters, search, effectiveRule]);
    const standardQuery = reportQueryString({ ...standardFilters, format: "json" });
    useEffect(() => {
        if (purchaseStatusLoading || isPending) return;
        const selected = new URLSearchParams(standardQuery);
        const next = new URLSearchParams(params);
        for (const key of standardFilterKeys) {
            if (selected.has(key)) next.set(key, selected.get(key)!);
            else next.delete(key);
        }
        if (!selected.has("purchase_status") && purchaseStatusOptions.length > 0) next.set("purchase_status", "");
        if (next.toString() !== params.toString()) setParams(next, { replace: true });
    }, [standardQuery, isPending, params, purchaseStatusLoading, purchaseStatusOptions.length, setParams]);
    const changeSearch = (value: string) => {
        setParams(current => {
            if (value) current.set("search", value);
            else current.delete("search");
            return current;
        }, { replace: true });
    };
    const applyRule = (value: RuleGroup | null) => {
        if (!value) setRule(readRule(""));
        setParams(current => {
            if (value) current.set("rule", JSON.stringify(value));
            else current.delete("rule");
            return current;
        }, { replace: true });
    };
    const reset = () => {
        handleClearFilters();
        setRule(readRule(""));
        setSearchReset(current => current + 1);
        setParams(current => {
            current.delete("search");
            current.delete("rule");
            return current;
        }, { replace: true });
    };

    const [view, setView] = useState<ReportView>("product");
    const [productKey, setProductKey] = useState("");
    const [expandedProduct, setExpandedProduct] = useState<string | null>(null);
    const { hasRole } = useContext(AuthContext);
    const [itemNameUpdates] = useState(createItemNameUpdates);
    const [sort, setSort] = useState<LicenceSort | null>(null);
    const [exporting, setExporting] = useState(false);
    const productView = view === "product";
    const products = useItemReportProducts(debouncedFilters, productView);
    const { reportData, loading, error, ruleError, itemNameOptions, requestedAt } = useItemReportData({
        buildPath: buildImportListPath,
        availableItemsPath: "item-report/available-items/?scope=report",
        debouncedFilters,
        exportFilename: "item_report.xlsx",
        requireQuery: false,
        enabled: !productView,
    });
    const snapshotTime = productView ? products.requestedAt : requestedAt;
    const hasMappingUpdates = useSyncExternalStore(
        itemNameUpdates.subscribeToSnapshot,
        () => itemNameUpdates.hasChangesSince(snapshotTime),
    );
    const planningCounts = (productView ? products.data?.planning_counts : reportData?.planning_counts) as Record<PlanningStatus, number> | undefined;
    const matchingProducts = useMemo(() => new Set(products.data?.items?.flatMap(row => row.product_keys)),
        [products.data?.items]);
    const activeProduct = matchingProducts.has(productKey) ? productKey : "";
    const productRows = products.data?.items;
    const importRows = reportData?.items as LicenceItemRow[] | undefined;
    const visibleProductRows = useMemo(() => productRows?.filter((row) => (
        (!activeProduct || row.product_keys.includes(activeProduct))
    )), [productRows, activeProduct]);
    const productGroups = useMemo(() => groupLicences(visibleProductRows, sort), [visibleProductRows, sort]);
    const importGroups = useMemo(() => groupLicences(importRows, sort), [importRows, sort]);
    const reportReady = productView ? products.data : reportData;
    const productTotals = useMemo(() => licenceItemTotals(productGroups), [productGroups]);
    const importTotals = useMemo(() => licenceItemTotals(importGroups), [importGroups]);
    const activeGroups = productView ? productGroups : importGroups;
    const activeLoading = productView ? products.loading : loading;

    const exportExcel = async () => {
        setExporting(true);
        try {
            await downloadLicenceItems(activeGroups, productView ? productTotals : importTotals, itemNameUpdates,
                snapshotTime, productView ? "item_report_products.xlsx" : "item_report.xlsx");
        } catch {
            toast.error("Failed to export the Item Report.");
        } finally {
            setExporting(false);
        }
    };

    const sortLicences = useCallback((field: LicenceSortField) => {
        setSort((current) => ({
            field,
            direction: current?.field === field && current.direction === "ascending" ? "descending" : "ascending",
        }));
    }, []);

    return (
        <div className="min-h-screen bg-background">
            <WorkspaceToolbar
                start={<WorkspaceTitle title="Item Report" breadcrumbs={[{ label: "Home", to: "/" }, { label: "Reports" }]}
                                       count={reportReady ? (productView ? productGroups : importGroups).length : undefined} countNoun="licence" />}
                search={<SearchInput key={searchReset} label="Product description or HSN code" placeholder="Search product description or HSN code"
                                     value={search} onChange={changeSearch} delay={300} className="[&_input]:h-9" />}
                isUpdating={isPending || previewPending}
                filterActions={
                    <Button type="button" variant="ghost" size="sm" onClick={reset} disabled={!hasActiveFilters && !appliedRule && !search && !rule.conditions.length}>
                        <X className="size-3.5" aria-hidden="true" />Reset
                    </Button>
                }
                actions={
                    <Button
                        variant="outline"
                        size="sm"
                        onClick={exportExcel}
                        disabled={exporting || activeLoading || isPending || previewPending || !activeGroups.length}
                    >
                        {exporting ? <Loader2 className="size-3.5 animate-spin shrink-0" /> : <FileSpreadsheet className="size-3.5 shrink-0" />}
                        <span className="hidden sm:inline">{exporting ? 'Generating…' : 'Export Excel'}</span>
                        <span className="sm:hidden">{exporting ? '…' : 'Export'}</span>
                    </Button>
                }
                filters={<ItemReportFilters
                    itemReport
                    productView={productView}
                    minBalance={minBalance}
                    onMinBalanceChange={setMinBalance}
                    minAvailQty={minAvailQty}
                    onMinAvailQtyChange={setMinAvailQty}
                    licenseStatus={licenseStatus}
                    onLicenseStatusChange={setLicenseStatus}
                    expiryDateFrom={expiryDateFrom}
                    onExpiryDateFromChange={setExpiryDateFrom}
                    expiryDateTo={expiryDateTo}
                    onExpiryDateToChange={setExpiryDateTo}
                    selectedCompanies={selectedCompanies}
                    onCompanyChange={handleCompanyChange}
                    excludeCompanies={excludeCompanies}
                    onExcludeCompanyChange={handleExcludeCompanyChange}
                    isRestricted={isRestricted}
                    onIsRestrictedChange={setIsRestricted}
                    purchaseStatusOptions={purchaseStatusOptions}
                    purchaseStatus={purchaseStatus}
                    onPurchaseStatusChange={handlePurchaseStatusChange}
                    normOptions={normOptions}
                    selectedNorms={selectedNorms}
                    onNormsChange={handleNormsChange}
                    notificationOptions={notificationOptions}
                    selectedNotifications={selectedNotifications}
                    onNotificationsChange={handleNotificationsChange}
                    itemNameOptions={itemNameOptions}
                    selectedItemNames={selectedItemNames}
                    onItemNameChange={handleItemNameChange}
                    licenseNumbers={licenseNumbers}
                    onLicenseNumbersChange={setLicenseNumbers}
                />}
            />

            <ItemReportRules rule={rule} onChange={setRule} onApply={applyRule} applied={Boolean(appliedRule)}
                             previewing={Boolean(previewRule)} previewPending={previewPending || activeLoading || isPending}
                             requestError={previewPending ? "" : productView ? products.ruleError : ruleError}
                             matchingCount={reportReady ? activeGroups.reduce((count, group) => count + group.length, 0) : undefined} />

            {/* Active Filters Display */}
            <ItemReportActiveFiltersDisplay
                filters={{
                    selectedItemNames,
                    minBalance,
                    minAvailQty,
                    licenseStatus,
                    selectedCompanies,
                    excludeCompanies,
                    isRestricted,
                    purchaseStatus,
                    productDescSearch: search,
                    selectedNorms,
                    selectedNotifications,
                    expiryDateFrom,
                    expiryDateTo,
                    licenseNumbers,
                }}
                onRemoveFilter={(key) => {
                    switch (key) {
                        case 'selectedItemNames': handleItemNameChange(null); break;
                        case 'minBalance': setMinBalance(200); break;
                        case 'minAvailQty': setMinAvailQty(0); break;
                        case 'licenseStatus': setLicenseStatus('active'); break;
                        case 'selectedCompanies': handleCompanyChange(null); break;
                        case 'excludeCompanies': handleExcludeCompanyChange(null); break;
                        case 'isRestricted': setIsRestricted('all'); break;
                        case 'purchaseStatus': handlePurchaseStatusChange(purchaseStatusOptions.map(o => o.value)); break;
                        case 'productDescSearch': changeSearch(''); break;
                        case 'selectedNorms': handleNormsChange(null); break;
                        case 'selectedNotifications': handleNotificationsChange(null); break;
                        case 'expiryDateFrom': setExpiryDateFrom(''); break;
                        case 'expiryDateTo': setExpiryDateTo(''); break;
                        case 'licenseNumbers': setLicenseNumbers(''); break;
                    }
                }}
                onClearAll={reset}
                purchaseStatusOptions={purchaseStatusOptions}
            />

            <Tabs value={view} onValueChange={(value) => {
                if (value === view) return;
                setView(value as ReportView);
            }} className="mt-3 min-w-0">
                <TabsList aria-label="Report view" className="h-auto max-w-full flex-wrap justify-start">
                    {VIEW_OPTIONS.map(({ value, label }) => <TabsTrigger key={value} value={value}>{label}</TabsTrigger>)}
                </TabsList>
                <div className="mt-2 flex min-w-0 flex-wrap items-center gap-x-4 gap-y-2 rounded-lg border border-border/70 bg-card px-3 py-2 shadow-sm">
                    {/* Planning Status (server-side filter; counts are within the other active filters) */}
                    <div className="flex flex-wrap items-center gap-2">
                        <label id="planning-status-label" htmlFor="planning-status" className="text-sm font-medium">Planning Status</label>
                        <Select value={planningStatus} onValueChange={(value) => setPlanningStatus(value as PlanningStatus)}>
                            <SelectTrigger id="planning-status" aria-labelledby="planning-status-label" className="h-8 w-[220px]">
                                <SelectValue />
                            </SelectTrigger>
                            <SelectContent>
                                {PLANNING_STATUS_OPTIONS.map((option) => (
                                    <SelectItem key={option.value} value={option.value}>
                                        {option.label}{planningCounts ? ` (${planningCounts[option.value].toLocaleString("en-IN")})` : ""}
                                    </SelectItem>
                                ))}
                            </SelectContent>
                        </Select>
                    </div>

                    {productView && products.data && !products.loading && (
                        <div className="flex min-w-0 flex-wrap items-center gap-2">
                            <label className="flex items-center gap-2 text-sm font-medium">
                                Product / SION
                                <select className="h-8 max-w-[60vw] rounded-md border bg-card px-2 text-sm"
                                        value={activeProduct} onChange={(event) => {
                                            setProductKey(event.target.value);
                                            setExpandedProduct(null);
                                        }}>
                                    <option value="">All products</option>
                                    {products.data.products.filter(({ key }) => matchingProducts.has(key)).map((product) => (
                                        <option key={product.key} value={product.key}>{product.item_name} × {product.sion || "—"}</option>
                                    ))}
                                </select>
                            </label>
                            {activeProduct && (
                                <Button size="sm" variant="outline" aria-expanded={expandedProduct === activeProduct}
                                        onClick={() => setExpandedProduct(expandedProduct === activeProduct ? null : activeProduct)}>
                                    {expandedProduct === activeProduct ? "Hide licence references" : "Show licence references"}
                                </Button>
                            )}
                            <ReconciliationBadge reconciliation={products.data.reconciliation} />
                        </div>
                    )}

                </div>

                <TabsContent value="product" forceMount hidden={!productView} aria-hidden={!productView} className={productView ? "mt-3 min-w-0" : "hidden"}>
                    {products.data && hasMappingUpdates && productView && (
                        <p className="mb-2 text-xs text-muted-foreground">Item Names show saved corrections. Product grouping and totals reflect the loaded report.</p>
                    )}
                    <ReportListPane groups={productGroups} totals={productTotals} loading={products.loading} error={products.error}
                                    ready={!!products.data} emptyMessage={EMPTY_MESSAGE[planningStatus]} editable={hasRole(ROLES.LICENSE_MANAGER)}
                                    updates={itemNameUpdates} requestedAt={products.requestedAt} sort={sort}
                                    onSort={sortLicences} productKey={activeProduct} />
                    {productView && !products.loading && activeProduct && expandedProduct === activeProduct && (
                        <div className="mt-3">
                            <ProductDrilldown productKey={activeProduct} filters={debouncedFilters} />
                        </div>
                    )}
                </TabsContent>
                <TabsContent value="import" forceMount hidden={productView} aria-hidden={productView} className={productView ? "hidden" : "mt-3 min-w-0"}>
                    <ReportListPane groups={importGroups} totals={importTotals} loading={loading} error={error} ready={!!reportData}
                                    emptyMessage={EMPTY_MESSAGE[planningStatus]} editable={hasRole(ROLES.LICENSE_MANAGER)}
                                    updates={itemNameUpdates} requestedAt={requestedAt} sort={sort} onSort={sortLicences} />
                    {reportData && hasMappingUpdates && !productView && selectedItemNames.length > 0 && (
                        <p className="mt-2 text-xs text-muted-foreground">Item Names show saved corrections. Rows stay in the loaded filter results while you edit.</p>
                    )}
                </TabsContent>
            </Tabs>
        </div>
    );
}

function groupLicences(rows: LicenceItemRow[] | undefined, sort: LicenceSort | null) {
    const groups = new Map<number, LicenceItemRow[]>();
    for (const item of rows ?? []) {
        const group = groups.get(item.license_id);
        if (group) group.push(item);
        else groups.set(item.license_id, [item]);
    }
    const result = [...groups.values()];
    if (!sort) return result;
    return result.sort(([a], [b]) => {
        const left = a[sort.field];
        const right = b[sort.field];
        if (!left) return right ? 1 : 0;
        if (!right) return -1;
        return left.localeCompare(right) * (sort.direction === "ascending" ? 1 : -1);
    });
}

const ReportListPane = memo(function ReportListPane({
    groups, totals, loading, error, ready, emptyMessage, editable, updates, requestedAt, sort, onSort, productKey,
}: {
    groups: LicenceItemRow[][];
    totals: ReturnType<typeof licenceItemTotals>;
    loading: boolean;
    error: boolean;
    ready: boolean;
    emptyMessage: string;
    editable: boolean;
    updates: ReturnType<typeof createItemNameUpdates>;
    requestedAt: number;
    sort: LicenceSort | null;
    onSort: (field: LicenceSortField) => void;
    productKey?: string;
}) {
    const pagination = usePagination({ initialPageSize: 25 });
    const { setTotalItems, goToPage } = pagination;
    useEffect(() => {
        setTotalItems(groups.length);
        goToPage(1);
    }, [groups, goToPage, setTotalItems]);
    const groupStart = (pagination.currentPage - 1) * pagination.pageSize;
    const startSrNo = groups.slice(0, groupStart).reduce((sum, group) => sum + group.length, 0);
    const pageGroups = useMemo(
        () => groups.slice(groupStart, groupStart + pagination.pageSize),
        [groups, groupStart, pagination.pageSize],
    );

    if (loading) {
        return (
            <div role="status" aria-label="Loading Item Report" className="overflow-hidden rounded-lg border border-border/70 bg-card shadow-sm">
                <TableSkeletonLoader columns={14} />
            </div>
        );
    }
    if (error) return <Card><CardContent role="alert" className="py-5 text-center">Unable to load the Item Report.</CardContent></Card>;
    if (!ready) return null;
    if (!pageGroups.length) return <EmptyState size="page" title={emptyMessage} description="Try adjusting your search or filters." />;
    return (
        <>
            <LicenceItemList key={`${productKey ?? ""}:${groupStart}`} groups={pageGroups} startSrNo={startSrNo}
                             editable={editable} updates={updates} requestedAt={requestedAt} sort={sort} onSort={onSort}
                             totals={groupStart + pageGroups.length === groups.length ? totals : undefined} />
            <DataPagination
                currentPage={pagination.currentPage}
                totalPages={pagination.totalPages}
                pageSize={pagination.pageSize}
                hasNext={!pagination.isLastPage}
                hasPrevious={!pagination.isFirstPage}
                totalItems={groups.length}
                onPageChange={pagination.goToPage}
                onPageSizeChange={pagination.setPageSize}
            />
        </>
    );
});

/**
 * ItemReportActiveFiltersDisplay — shows all active filters with individual remove buttons
 */
function ItemReportActiveFiltersDisplay({
    filters,
    onRemoveFilter,
    onClearAll,
    purchaseStatusOptions,
}: {
    filters: {
        selectedItemNames: unknown[];
        minBalance: number;
        minAvailQty: number;
        licenseStatus: string;
        selectedCompanies: unknown[];
        excludeCompanies: unknown[];
        isRestricted: string;
        purchaseStatus: string[];
        productDescSearch: string;
        selectedNorms: string[];
        selectedNotifications: string[];
        expiryDateFrom: string;
        expiryDateTo: string;
        licenseNumbers: string;
    };
    onRemoveFilter: (key: string) => void;
    onClearAll: () => void;
    purchaseStatusOptions: { value: string; label: string }[];
}) {
    const activeFilters: ActiveFilterItem[] = useMemo(() => {
        const items: ActiveFilterItem[] = [];

        // Item Names
        if (filters.selectedItemNames.length > 0) {
            items.push({
                key: 'selectedItemNames',
                label: 'Item Names',
                value: `${filters.selectedItemNames.length} selected`,
            });
        }

        // Min Balance
        if (filters.minBalance !== 200) {
            items.push({
                key: 'minBalance',
                label: 'Min Balance (CIF)',
                value: `₹${filters.minBalance}`,
            });
        }

        // Min Avail Qty
        if (filters.minAvailQty !== 0) {
            items.push({
                key: 'minAvailQty',
                label: 'Min Available Qty',
                value: filters.minAvailQty.toString(),
            });
        }

        // License Status
        if (filters.licenseStatus !== 'active') {
            items.push({
                key: 'licenseStatus',
                label: 'License Status',
                value: filters.licenseStatus,
            });
        }

        // Companies
        if (filters.selectedCompanies.length > 0) {
            items.push({
                key: 'selectedCompanies',
                label: 'Companies',
                value: `${filters.selectedCompanies.length} selected`,
            });
        }

        // Exclude Companies
        if (filters.excludeCompanies.length > 0) {
            items.push({
                key: 'excludeCompanies',
                label: 'Exclude Companies',
                value: `${filters.excludeCompanies.length} excluded`,
            });
        }

        // Restricted
        if (filters.isRestricted !== 'all') {
            items.push({
                key: 'isRestricted',
                label: 'Restricted Items',
                value: filters.isRestricted === 'true' ? 'Yes' : 'No',
            });
        }

        // Purchase Status
        const defaultPurchaseStatus = purchaseStatusOptions.map(o => o.value);
        const isDefaultPurchaseStatus = filters.purchaseStatus.length === defaultPurchaseStatus.length &&
            filters.purchaseStatus.every(ps => defaultPurchaseStatus.includes(ps));
        if (!isDefaultPurchaseStatus && filters.purchaseStatus.length > 0) {
            items.push({
                key: 'purchaseStatus',
                label: 'Purchase Status',
                value: `${filters.purchaseStatus.length} selected`,
            });
        }

        // Product Description Search
        if (filters.productDescSearch) {
            items.push({
                key: 'productDescSearch',
                label: 'Product Description or HSN',
                value: `"${filters.productDescSearch}"`,
            });
        }

        if (filters.selectedNorms.length > 0) {
            items.push({
                key: 'selectedNorms',
                label: 'SION Norms',
                value: `${filters.selectedNorms.length} selected`,
            });
        }

        if (filters.licenseNumbers.trim()) {
            items.push({
                key: 'licenseNumbers',
                label: 'Licence numbers',
                value: filters.licenseNumbers.trim(),
            });
        }

        // Notifications
        if (filters.selectedNotifications.length > 0) {
            items.push({
                key: 'selectedNotifications',
                label: 'Notifications',
                value: `${filters.selectedNotifications.length} selected`,
            });
        }

        // Expiry Date Range
        if (filters.expiryDateFrom || filters.expiryDateTo) {
            const dateRange = [
                filters.expiryDateFrom || '—',
                filters.expiryDateTo || '—',
            ].join(' to ');
            items.push({
                key: 'expiryDateRange',
                label: 'Expiry Date Range',
                value: dateRange,
            });
        }

        return items;
    }, [filters, purchaseStatusOptions]);

    if (activeFilters.length === 0) {
        return null;
    }

    return (
        <div className="mb-4">
            <ActiveFilters
                filters={activeFilters}
                onRemove={onRemoveFilter}
                onClearAll={onClearAll}
                showCount={true}
            />
        </div>
    );
}
