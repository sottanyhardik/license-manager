import {useCallback, useEffect, useState, useMemo, useRef} from "react";
import {useParams, useNavigate, useLocation} from "react-router-dom";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import api from "../api/axios";
import HybridSelect from "../components/HybridSelect";
import TransferLetterForm from "../components/TransferLetterForm";
import {useBackButton} from "../hooks/useBackButton";
import {usePurchaseStatusOptions} from "../hooks/useMasterOptions";
import {useDebounce} from "@/hooks/useDebounce";
import AllotmentFilters from "./AllotmentFilters";
import AvailableLicenseCard from "./allotmentAction/AvailableLicenseCard";
import AllotmentPageHeader from "./allotmentAction/AllotmentPageHeader";
import AllotmentSummaryCard from "./allotmentAction/AllotmentSummaryCard";
import AllottedItemsTable from "./allotmentAction/AllottedItemsTable";
import AllotmentActionActiveFiltersDisplay from "./allotmentAction/AllotmentActiveFiltersDisplay";
import { aggregateAllottedDetails, getAllocationErrorMessage } from "./allotmentAction/allocationHelpers";
import type { AllocationBasis, AllocationInitialization, AllottedDetailGroup, AvailableItem, DebitBasis, PlanningOption, SearchMode } from "./allotmentAction/types";
import LicensePlanningPanel from "../components/planning/LicensePlanningPanel";
import { CheckCircle2, ChevronDown, FileText, Inbox, ListChecks, TriangleAlert, X } from "lucide-react";
import { cn } from "@/lib/utils";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import EmptyState from "@/components/EmptyState";
import DataPagination from "@/components/DataPagination";
import { mulRound } from "@/utils/money";

// Re-exported so existing importers (and tests) keep working.
// eslint-disable-next-line react-refresh/only-export-components
export { aggregateAllottedDetails };

export default function AllotmentAction({ allotmentId: propId, isModal = false, onClose: _onClose }) {
    const {id: paramId} = useParams();
    const navigate = useNavigate();
    const location = useLocation();
    const qc = useQueryClient();

    // Use prop ID if provided (for modal), otherwise use URL param (for page)
    const id = propId || paramId;

    const [allocationData, setAllocationData] = useState({});
    const [transferLetterOpen, setTransferLetterOpen] = useState(false);
    // When an allot is rejected for exceeding the utilization plan, we stash the
    // item here so the planning panel can open and retry the allot after editing.
    const [planModal, setPlanModal] = useState(null);
    const [filters, setFilters] = useState({
        description: "",
        exporter: "",
        exclude_exporter: "",
        license_number: "",
        available_quantity_gte: "50",
        available_quantity_lte: "",
        available_value_gte: "100",
        available_value_lte: "",
        notification_number: "",
        norm_class: "",
        hs_code: "",
        is_expired: "all",
        is_restricted: "all",
        // Purchase Status default is applied once the master data loads
        // (see the usePurchaseStatusOptions effect below) — never hardcoded.
        purchase_status: "",
        // Available licences start with an active-only view; users can still
        // deliberately switch the filter to All or Expired.
        license_status: "active",
        item_id: "",
        expiry_date_from: "",
        expiry_date_to: "",
        // Plan balances are the safe default; Actual is an explicit override.
        // or 'plan' (one row per LicenseItemPlan line — see AvailableItem's
        // planned_item_name/import_item_id fields).
        debit_based_on: null as DebitBasis | null
    });
    // Purchase Status options + default selection both come from the
    // Purchase Status master (never hardcoded) — see useMasterOptions.ts.
    const { options: purchaseStatusOptions } = usePurchaseStatusOptions();
    const purchaseStatusDefaultApplied = useRef(false);
    useEffect(() => {
        if (!purchaseStatusDefaultApplied.current && purchaseStatusOptions.length > 0) {
            purchaseStatusDefaultApplied.current = true;
            setFilters(prev => ({...prev, purchase_status: purchaseStatusOptions.map(o => o.value).join(',')}));
        }
    }, [purchaseStatusOptions]);
    const [hydratedRouteId, setHydratedRouteId] = useState<string | number | null>(null);
    const [currentPage, setCurrentPage] = useState(1);
    // The candidate area is a working queue, not an unbounded search-result
    // table.  The server remains responsible for eligibility and ordering;
    // Keep a substantial working queue on screen so operators rarely need to
    // paginate while allocating, while retaining server-side pagination for
    // large result sets.
    const pageSize = 25;
    const [error, setError] = useState("");
    const [success, setSuccess] = useState("");
    const [hasUnsavedChanges, setHasUnsavedChanges] = useState(false);

    // A draft is scoped to the selected balance source.  Never let a Qty/CIF
    // entered for one Planning Target be submitted after the target changes.
    const updateFilters = (nextFilters: typeof filters) => {
        if (filters.debit_based_on !== nextFilters.debit_based_on || filters.item_id !== nextFilters.item_id) {
            setAllocationData({});
        }
        setFilters(nextFilters);
    };

    // Keep text inputs responsive while avoiding a full licence-query reload
    // for each character typed into description, licence number, or HS code.
    const debouncedDescription = useDebounce(filters.description, 400);
    const debouncedLicenseNumber = useDebounce(filters.license_number, 400);
    const debouncedHsCode = useDebounce(filters.hs_code, 400);

    // Confirm dialogs (replaces window.confirm)
    const [deleteConfirm, setDeleteConfirm] = useState<{ show: boolean; allotmentItemId: number | null }>({ show: false, allotmentItemId: null });
    const [copyConfirm, setCopyConfirm] = useState(false);
    const [fetchingOwnershipIds, setFetchingOwnershipIds] = useState<Set<number>>(new Set());

    // Enable browser back button support with filter preservation
    useBackButton('allotments', !isModal);

    // ---------------------------------------------------------------------------
    // Queries
    // ---------------------------------------------------------------------------

    // Notification options — quasi-static, no need to re-fetch per session
    const { data: rawNotificationOptions = [] } = useQuery({
        queryKey: ['allotments-notification-options'],
        queryFn: () =>
            api.get('masters/notification-numbers/', { params: { page_size: 200, ordering: 'code' } })
               .then(r => (r.data?.results ?? r.data ?? []).map(({ code, label }) => ({
                   value: code,
                   display_name: label ? `${code} — ${label}` : code,
               }))),
        staleTime: Infinity,
    });
    const notificationOptions = rawNotificationOptions;

    // Available item names — quasi-static per session
    const { data: rawItemNames = [] } = useQuery({
        queryKey: ['allotments-item-names'],
        queryFn: () =>
            api.get('item-report/available-items/').then(r =>
                (r.data || []).map((item: { id: unknown; name: string }) => ({ value: item.id, label: item.name }))
            ),
        staleTime: Infinity,
    });
    const availableItemNames = rawItemNames;

    // Planned Item Name options (Plan mode filter) — item names actually
    // used as a planning-item target on at least one LicenseItemPlan line.
    const { data: rawPlannedItemNames = [] } = useQuery({
        queryKey: ['allotments-planned-item-names'],
        queryFn: () =>
            api.get('item-report/planned-item-names/').then(r =>
                (r.data || []).map((item: { id: unknown; name: string }) => ({ value: item.id, label: item.name }))
            ),
        staleTime: Infinity,
    });
    const isPlanMode = filters.debit_based_on === "PLAN";

    // Allotment header info (details, progress, allotted items)
    const {
        data: allotment,
        isError: allotmentFailed,
    } = useQuery({
        queryKey: ['allotments', id, 'info'],
        queryFn: () => api.get(`allotments/${id}/`).then(r => r.data),
        enabled: Boolean(id),
        // Allocation edits explicitly invalidate this key.  Avoid refetching
        // a stable header merely because the operator returns to this tab.
        staleTime: 30_000,
        refetchOnWindowFocus: false,
    });

    // The server is authoritative for route defaults.  In particular, a
    // Planning Target Item alone is metadata; it does not prove that a
    // current plan exists for the target and canonical SION.
    const {
        data: allocationInitialization,
        isLoading: initializationLoading,
        isError: initializationFailed,
        refetch: retryInitialization,
    } = useQuery<AllocationInitialization>({
        queryKey: ['allotment-allocation-initialization', id],
        queryFn: () => api.get(`allotment-actions/${id}/allocation-initialization/`).then(r => r.data),
        enabled: Boolean(id),
        // Route defaults are immutable for the mounted allocation session;
        // the candidate list remains the only post-mutation authority.
        staleTime: 30_000,
        refetchOnWindowFocus: false,
    });

    const itemFilterOptions = useMemo(() => {
        const options = isPlanMode ? rawPlannedItemNames : availableItemNames;
        if (isPlanMode && allotment?.planning_target_item && !options.some(option => String(option.value) === String(allotment.planning_target_item))) {
            return [{ value: allotment.planning_target_item, label: allotment.planning_target_item_name || String(allotment.planning_target_item) }, ...options];
        }
        return options;
    }, [isPlanMode, rawPlannedItemNames, availableItemNames, allotment]);

    const allottedDetailGroups = useMemo(
        () => aggregateAllottedDetails(allotment?.allotment_details || []),
        [allotment?.allotment_details],
    );

    // Do not infer a Plan default from target-item presence.  The backend
    // verifies the current plan identity and supplies the only valid default.
    useEffect(() => {
        if (!allotment || !allocationInitialization || hydratedRouteId === id) return;
        const defaultItem = allocationInitialization.default_item;
        setFilters(prev => ({
            ...prev,
            debit_based_on: allocationInitialization.default_search_mode,
            item_id: defaultItem == null ? "" : String(defaultItem.id),
            // This runs only once per route identity, so later filter edits
            // and allocation refetches remain entirely user-owned.
            description: allotment.item_name || "",
        }));
        setAllocationData({});
        setCurrentPage(1);
        setHydratedRouteId(id);
    }, [allotment, allocationInitialization, hydratedRouteId, id]);

    useEffect(() => {
        // A route change must never reuse an already-hydrated target.
        if (hydratedRouteId != null && hydratedRouteId !== id) {
            setHydratedRouteId(null);
        }
    }, [id, hydratedRouteId]);

    // Surface allotment load failure into the error banner
    useEffect(() => {
        if (allotmentFailed) {
            setError("Failed to load allotment info");
        }
    }, [allotmentFailed]);

    // Build API params from current filter state (skip empty values)
    const apiParams = useMemo(() => {
        const params: Record<string, string | number> = { page: currentPage, page_size: pageSize };
        Object.entries(filters).forEach(([k, v]) => {
            // These free-text filters are attached below from debounced state.
            if (k !== "description" && k !== "license_number" && k !== "hs_code" && v != null && v !== "") {
                params[k] = v as string;
            }
        });
        if (debouncedDescription) params.description = debouncedDescription;
        if (debouncedLicenseNumber) params.license_number = debouncedLicenseNumber;
        if (debouncedHsCode) params.hs_code = debouncedHsCode;
        if (filters.debit_based_on === "PLAN" && filters.item_id) {
            // The filter is the current target.  The route target only
            // supplies the initial selection, never a later override.
            params.planning_target_item_id = filters.item_id;
            if (String(filters.item_id) === String(allocationInitialization?.default_item?.id) && allocationInitialization?.sion) {
                params.sion = allocationInitialization.sion;
            }
        }
        return params;
    }, [filters, currentPage, pageSize, allocationInitialization, debouncedDescription, debouncedLicenseNumber, debouncedHsCode]);

    const planFiltersReady = hydratedRouteId === id
        && filters.debit_based_on === "PLAN";
    // Actual availability does not require a plan or a canonical Planning
    // Target Item.  An actual item identity is ideal, but Item Description is
    // also an established Actual-mode filter (for example, `7607`).
    const actualFiltersReady = hydratedRouteId === id
        && filters.debit_based_on === "ACTUAL"
        && Boolean(filters.item_id || debouncedDescription.trim());
    const filtersReady = planFiltersReady || actualFiltersReady;

    const previousDebitBasis = useRef<DebitBasis | null>(null);
    useEffect(() => {
        const currentDebitBasis = filters.debit_based_on;
        if (!currentDebitBasis) return;
        if (previousDebitBasis.current && previousDebitBasis.current !== currentDebitBasis) {
            // A Plan child is never an implicit selection in Actual mode.
            // Clear drafts as well, so an old Plan response cannot be submitted
            // after the user changes the authoritative mode.
            setAllocationData({});
            setCurrentPage(1);
        }
        previousDebitBasis.current = currentDebitBasis;
    }, [filters.debit_based_on]);

    // Available licenses list — re-fetches when filters or page changes,
    // but only after the first-load description filter has been applied.
    const {
        data: availableLicensesData,
        isLoading: initialLoading,
        isFetching: tableLoading,
        refetch: refetchAvailableLicenses,
    } = useQuery({
        queryKey: ['allotment-available-licenses', id, filters.debit_based_on, allotment?.planning_target_item ?? null, allotment?.planning_target_sion ?? null, apiParams],
        // React Query aborts an obsolete query when its key changes.  Passing
        // its signal to Axios is important here: an old filter/refill response
        // must not put a completed candidate back into the live queue.
        queryFn: ({ signal }) => api.get(`allotment-actions/${id}/available-licenses/`, { params: apiParams, signal }).then(r => r.data),
        enabled: Boolean(id) && filtersReady,
        // Changing a filter should refresh just the results, not blank the
        // workspace and make the page appear to reload.
        placeholderData: (previousData) => previousData,
        refetchOnWindowFocus: false,
    });

    const availableItems: AvailableItem[] = useMemo(() => {
        if (!filtersReady) return [];
        const serverItems: AvailableItem[] = availableLicensesData?.available_items ?? availableLicensesData?.results ?? [];
        // A PLAN line and an ACTUAL licence item have different canonical row
        // identities.  Deduplicate only identical server candidates, rather
        // than collapsing legitimate split plan lines from the same licence.
        const seen = new Set<string>();
        return serverItems.filter(item => {
            const identity = `${filters.debit_based_on}:${item.id}`;
            if (seen.has(identity)) return false;
            seen.add(identity);
            return true;
        }).slice(0, pageSize);
    }, [filtersReady, availableLicensesData, filters.debit_based_on, pageSize]);
    const totalItems: number = availableLicensesData?.count ?? 0;
    const totalPages: number = totalItems > 0 ? Math.ceil(totalItems / pageSize) : 0;

    // Confirming or deleting can shrink the final page.  Never leave the
    // operator on an empty, now-out-of-range page after its fresh response.
    useEffect(() => {
        if (totalPages > 0 && currentPage > totalPages) {
            setCurrentPage(totalPages);
        }
    }, [currentPage, totalPages]);
    // Candidate grouping and ID lookup are presentation-only, but allocation
    // drafts change on every keystroke.  Keep that local input update from
    // repeatedly regrouping the full server page or linearly searching it.
    const availableItemsById = useMemo(
        () => new Map(availableItems.map(item => [item.id, item])),
        [availableItems],
    );
    const groupedAvailableItems = useMemo(() => {
        const groups = new Map<string, AvailableItem[]>();
        for (const item of availableItems) {
            const key = String(item.license_number || item.license || "unknown");
            const group = groups.get(key);
            if (group) group.push(item);
            else groups.set(key, [item]);
        }
        return [...groups.entries()];
    }, [availableItems]);

    // Track unsaved changes
    useEffect(() => {
        if (Object.keys(allocationData).length > 0) {
            setHasUnsavedChanges(true);
        } else {
            setHasUnsavedChanges(false);
        }
    }, [allocationData]);

    // Warn user before leaving page with unsaved changes
    useEffect(() => {
        const handleBeforeUnload = (e) => {
            if (hasUnsavedChanges) {
                e.preventDefault();
                e.returnValue = '';
            }
        };
        window.addEventListener('beforeunload', handleBeforeUnload);
        return () => window.removeEventListener('beforeunload', handleBeforeUnload);
    }, [hasUnsavedChanges]);

    // ---------------------------------------------------------------------------
    // Mutations
    // ---------------------------------------------------------------------------

    const invalidateAllotment = () => {
        qc.invalidateQueries({ queryKey: ['allotments', id] });
    };

    const handleFetchOwnership = useCallback(async () => {
        if (allottedDetailGroups.length === 0) {
            toast.error('No licenses to fetch');
            return;
        }
        const licenseIds = [...new Set(allottedDetailGroups.map(d => d.license_id))].filter(Boolean);
        setFetchingOwnershipIds(new Set(licenseIds));
        let successCount = 0;
        let failCount = 0;
        try {
            for (const licenseId of licenseIds) {
                try {
                    const r = await api.post(`license-actions/${licenseId}/fetch-ownership/`);
                    successCount++;
                } catch (err: any) {
                    failCount++;
                }
            }
            const msg = failCount > 0
                ? `Updated ${successCount}/${licenseIds.length} license transfers`
                : `Updated ${successCount} license transfers`;
            toast.success(msg);
            qc.invalidateQueries({ queryKey: ['allotments', id, 'info'] });
        } catch (err: any) {
            toast.error('Failed to fetch ownership');
        } finally {
            setFetchingOwnershipIds(new Set());
        }
    }, [allottedDetailGroups, id, qc]);

    // Refresh the exact currently visible query after a mutation.  Broad cache
    // invalidation alone can leave a cancelled request stale until another
    // render; explicitly refetching makes the new balances/items appear as
    // soon as the confirm/delete request completes.
    const refreshAvailableLicenses = async () => {
        await qc.cancelQueries({ queryKey: ['allotment-available-licenses', id] });
        await qc.invalidateQueries({
            queryKey: ['allotment-available-licenses', id],
            refetchType: 'none',
        });
        await refetchAvailableLicenses();
    };

    const allocateMutation = useMutation({
        mutationFn: (payload: { item: AvailableItem; allocation: { qty: string; cif_fc: string } }) => {
            const followsPlan = filters.debit_based_on === "PLAN";
            // Description-driven Actual searches do not have a filter item ID.
            // The candidate's canonical actual item identity is still sent for
            // backend validation, rather than falling back to a plan identity.
            const actualItemId = filters.item_id || payload.item.items_detail?.[0]?.id;
            return api.post(`allotment-actions/${id}/allocate-items/`, {
                allocations: [{
                    item_id: payload.item.import_item_id ?? payload.item.id,
                    qty: payload.allocation.qty,
                    cif_fc: payload.allocation.cif_fc,
                    debit_based_on: filters.debit_based_on,
                    search_mode: filters.debit_based_on,
                    allocation_basis: followsPlan ? "PLAN" : "ACTUAL",
                    license_status: filters.license_status,
                    is_restricted: filters.is_restricted,
                    ...(filters.debit_based_on === "PLAN" ? {
                        planning_target_item_id: payload.item.planning_target_item_id ?? filters.item_id,
                    } : { actual_item_id: actualItemId }),
                }],
            }).then(r => r.data);
        },
        onSuccess: async (data, { item, allocation }) => {
            if (data.errors && data.errors.length > 0) {
                const firstErr = data.errors[0];
                if (firstErr.plan_exceeded) {
                    setPlanModal({ error: firstErr, item });
                    return;
                }
                const errorMsg = getAllocationErrorMessage(firstErr);
                setError(errorMsg);
                toast.error(errorMsg);
                return;
            }

            const successMsg = `Successfully allocated ${allocation.qty} from ${item.license_number}`;
            setSuccess(successMsg);
            toast.success(successMsg);

            // Clear this item's allocation from local draft state
            setAllocationData(prev => {
                const next = { ...prev };
                delete next[item.id];
                return next;
            });

            // Stop an older in-flight list request before requesting the
            // authoritative queue again.  The refreshed first page naturally
            // promotes candidate 11 after candidate 1 is exhausted; a partial
            // allocation stays because the backend continues to return it
            // with its recalculated balances.
            await Promise.all([
                qc.invalidateQueries({ queryKey: ['allotments', id] }),
                refreshAvailableLicenses(),
            ]);

            // Scroll to transfer letter if balance is now exactly 0
            if (data.allotment) {
                const requiredQty = parseInt(data.allotment.required_quantity || 0);
                const allotedQty = parseInt(data.allotment.alloted_quantity || 0);
                if (requiredQty > 0 && (requiredQty - allotedQty) === 0) {
                    setTimeout(() => {
                        document.getElementById('transfer-letter-section')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
                    }, 800);
                }
            }
        },
        onError: (err: unknown) => {
            const errorMsg = getAllocationErrorMessage(err);
            setError(errorMsg);
            toast.error(errorMsg);
            const responseErrors = (err as { response?: { data?: { errors?: Array<{ code?: string }> } } }).response?.data?.errors || [];
            // A stale candidate can race a completed allocation from another
            // tab/operator (or an earlier request that has just committed).
            // The server's exact plan-line ledger remains authoritative; once
            // it reports exhaustion, replace the stale row instead of leaving
            // an enabled Confirm button that can only fail again.
            if (responseErrors.some(({ code }) => code === "NO_PLANNED_BALANCE" || code === "NO_PLANNED_QTY_BALANCE" || code === "NO_PLANNED_CIF_BALANCE")) {
                void Promise.all([
                    qc.invalidateQueries({ queryKey: ['allotments', id] }),
                    refreshAvailableLicenses(),
                ]);
            }
        },
    });

    const deleteAllocationMutation = useMutation({
        mutationFn: (allotmentItemId: number) =>
            api.delete(`allotment-actions/${id}/delete-item/${allotmentItemId}/`).then(r => r.data),
        onSuccess: async (data) => {
            const successMsg = data.message || "Successfully removed allocation";
            setSuccess(successMsg);
            toast.success(successMsg);
            invalidateAllotment();
            await refreshAvailableLicenses();
        },
        onError: (err: unknown) => {
            const errorMsg = (err as { response?: { data?: { error?: string } } }).response?.data?.error || "Failed to delete allocation";
            setError(errorMsg);
            toast.error(errorMsg);
        },
    });

    // Scroll to transfer letter section if navigated from list
    useEffect(() => {
        if (location.state?.scrollToTransferLetter && allotment) {
            setTimeout(() => {
                document.getElementById('transfer-letter-section')?.scrollIntoView({ behavior: 'smooth' });
            }, 500);
        }
    }, [location.state, allotment]);

    // Reset to page 1 when filters change
    useEffect(() => {
        setCurrentPage(1);
    }, [filters]);

    const calculateMaxAllocation = useCallback((item) => {
        // One server-generated paired Decimal cap is the only client cap.
        // React may display this value; it must not rebuild it from balances.
        const basis = filters.debit_based_on === "PLAN" ? "plan" : "actual";
        const limit = item.basis_options?.[basis];
        const pair = limit?.allocation_limit;
        return {
            qty: Number(pair?.paired_max_qty ?? "0"),
            value: Number(pair?.paired_max_cif ?? "0"),
            qtyText: pair?.paired_max_qty ?? "0",
            valueText: pair?.paired_max_cif ?? "0",
            enabled: Boolean(limit?.enabled && pair?.can_allocate),
            reasonCode: limit?.reason_code,
            message: limit?.message,
        };
    }, [filters.debit_based_on]);

    // A response/mode change can turn a formerly valid draft into an invalid
    // Plan allocation.  Remove it immediately; never leave a stale raw-value
    // draft available for Confirm.
    useEffect(() => {
        setAllocationData(previous => {
            let changed = false;
            const next = { ...previous };
            availableItems.forEach(item => {
                const max = calculateMaxAllocation(item);
                const draft = next[item.id];
                if (draft && (max.qty <= 0 || max.value <= 0 || Number(draft.qty) > max.qty || Number(draft.cif_fc) > max.value)) {
                    delete next[item.id];
                    changed = true;
                }
            });
            return changed ? next : previous;
        });
    }, [filters.debit_based_on, availableItems, calculateMaxAllocation]);

    const handleQuantityChange = (itemId, qty) => {
        const item = availableItemsById.get(itemId);
        const maximum = item && calculateMaxAllocation(item);
        if (!item || !maximum?.enabled) return;

        // Qty and CIF are a pair.  The server has already calculated the
        // executable maximum after intersecting actual, plan and allotment
        // caps.  Clamp to that pair before calculating the visible Value so a
        // user cannot type a quantity whose value would exceed Balance/Plan
        // CIF (e.g. $999 at $10/unit becomes 99 / $990, never 100 / $1,000).
        const requestedQty = Number(qty);
        if (!qty || !Number.isFinite(requestedQty) || requestedQty <= 0) {
            setAllocationData(previous => ({
                ...previous,
                [itemId]: { qty, cif_fc: "" },
            }));
            return;
        }
        const boundedQty = Math.min(requestedQty, maximum.qty);
        const unitPrice = Number(allotment?.unit_value_per_unit || 0);
        // Server rule (paired_allocation_max.py): allocation CIF is rounded UP to the cent; exact decimal, no float.
        const calculatedCif = mulRound(boundedQty, unitPrice, 2, "UP") ?? "0.00";
        // Preserve the server's one-cent final-settlement pair exactly when
        // the typed quantity reaches its executable maximum.
        const cif = boundedQty === maximum.qty ? maximum.value : calculatedCif;
        setAllocationData(previous => ({
            ...previous,
            [itemId]: { qty: String(boundedQty), cif_fc: String(cif) },
        }));
    };

    const handleValueChange = (itemId, value) => {
        const item = availableItemsById.get(itemId);
        if (!item || !calculateMaxAllocation(item).enabled) return;
        setAllocationData(previous => ({
            ...previous,
            [itemId]: { qty: previous[itemId]?.qty || "", cif_fc: value },
        }));
    };

    const handleMaxQuantity = (item) => {
        const maxAllocation = calculateMaxAllocation(item);
        if (!maxAllocation.enabled) return;
        setAllocationData({...allocationData, [item.id]: {qty: maxAllocation.qtyText, cif_fc: maxAllocation.valueText}});
    };

    const handleMaxValue = (item) => {
        const maxAllocation = calculateMaxAllocation(item);
        if (!maxAllocation.enabled) return;
        setAllocationData({...allocationData, [item.id]: {qty: maxAllocation.qtyText, cif_fc: maxAllocation.valueText}});
    };

    const handleConfirmAllot = (item) => {
        // A mutation is deliberately single-flight at the screen level.  The
        // backend remains the authority, but this prevents a rapid double
        // click from creating two identical POSTs before React paints the
        // disabled state.
        if (allocateMutation.isPending) return;
        const max = calculateMaxAllocation(item);
        if (max.qty <= 0 || max.value <= 0) {
            const itemName = item.planned_item_name || item.description;
            const message = max.message || `Cannot allocate ${itemName}: no available quantity or value remains.`;
            setError(message);
            toast.error(message);
            return;
        }
        const allocation = allocationData[item.id];
        if (!allocation || parseFloat(allocation.qty) <= 0 || parseFloat(allocation.cif_fc) <= 0) {
            toast.error("Enter a positive quantity and CIF value.");
            setError("Enter a positive quantity and CIF value.");
            return;
        }
        setError("");
        setSuccess("");
        allocateMutation.mutate({ item, allocation });
    };

    const handleDeleteAllotment = (allotmentItemId) => {
        setDeleteConfirm({ show: true, allotmentItemId });
    };

    const confirmDelete = () => {
        if (deleteConfirm.allotmentItemId == null) return;
        setError("");
        setSuccess("");
        deleteAllocationMutation.mutate(deleteConfirm.allotmentItemId);
        setDeleteConfirm({ show: false, allotmentItemId: null });
    };

    if (initialLoading || initializationLoading) return (
        <div className="min-h-screen bg-background">
            <div className="flex justify-between items-center mb-4 animate-pulse">
                <div>
                    <div className="h-7 w-48 rounded-md bg-muted block"></div>
                    <div className="h-3.5 w-32 rounded bg-muted mt-1 block"></div>
                </div>
                <div className="flex gap-2">
                    {[80, 90, 110, 90, 100].map((w, i) => (
                        <div key={i} className="h-8 rounded-md bg-muted" style={{ width: w }}></div>
                    ))}
                </div>
            </div>
            <div className="mb-3 overflow-hidden rounded-xl border border-border bg-card">
                <div className="border-b border-border/60 px-5 py-3">
                    <div className="h-4 w-1/3 rounded bg-muted"></div>
                </div>
                <div className="flex gap-3 p-5">
                    {[1,2,3,4].map(i => <div key={i} className="flex-1 h-[72px] rounded-lg bg-muted"></div>)}
                </div>
            </div>
            <div className="overflow-hidden rounded-xl border border-border bg-card">
                <div className="border-b border-border/60 px-5 py-3">
                    <div className="h-4 w-1/4 rounded bg-muted"></div>
                </div>
                <div className="p-5 space-y-2">
                    {[1,2,3].map(i => <div key={i} className="h-[90px] rounded-lg bg-muted"></div>)}
                </div>
            </div>
        </div>
    );

    if (initializationFailed) return (
        <div className="min-h-screen bg-muted/40 p-6" role="alert">
            <div className="max-w-xl rounded-xl border border-destructive/30 bg-card p-5 text-sm">
                <h1 className="font-semibold text-foreground">Unable to load allocation rules. Retry before selecting licences.</h1>
                <button
                    type="button"
                    onClick={() => retryInitialization()}
                    className="mt-3 rounded bg-primary px-3 py-2 text-primary-foreground"
                >
                    Retry
                </button>
            </div>
        </div>
    );

    return (
        <div className={cn(
            "allotment-action-page flex min-h-0 flex-col",
            isModal ? "h-full" : "h-[calc(100vh-1rem)] bg-muted/40 p-2 sm:h-[calc(100vh-2rem)] sm:p-3"
        )}>
            {!isModal && (
                <AllotmentPageHeader
                    id={id}
                    allotment={allotment}
                    onCopy={() => setCopyConfirm(true)}
                    onShowTransferLetter={() => {
                        setTransferLetterOpen(true);
                        window.setTimeout(() => document.getElementById('transfer-letter-section')?.scrollIntoView({ behavior: 'smooth' }), 0);
                    }}
                    onError={setError}
                />
            )}

            {/* Scrollable content area */}
            <div className="min-h-0 flex-1 overflow-y-auto pr-1">

            {allotment && <AllotmentSummaryCard allotment={allotment} />}

            {allotment?.allotment_details?.length > 0 && (
                <AllottedItemsTable
                    allotment={allotment}
                    groups={allottedDetailGroups}
                    fetchingOwnership={fetchingOwnershipIds.size > 0}
                    onFetchOwnership={handleFetchOwnership}
                    onRemove={handleDeleteAllotment}
                    removingId={deleteAllocationMutation.isPending ? deleteAllocationMutation.variables ?? null : null}
                />
            )}

            <div className="mb-3 overflow-hidden rounded-xl border border-border/80 bg-card shadow-md shadow-primary/5">
                <div className="flex items-center justify-between border-b border-border/60 px-3 py-2">
                    <div className="flex items-center gap-2">
                        <ListChecks className="size-4 text-primary" aria-hidden="true" />
                        <span className="text-sm font-bold tracking-tight text-foreground">Available License Items</span>
                        {totalItems > 0 && (
                            <span className="rounded-full bg-primary/10 px-2 py-0.5 text-xs font-bold text-primary">{totalItems} items</span>
                        )}
                    </div>
                </div>
                <div className="p-3">

                    {allocationInitialization?.plan_status === "AMBIGUOUS_ACTIVE_PLAN" && (
                        <div className="mb-3 flex items-start gap-2 rounded-lg border border-warning/30 bg-warning/10 px-3.5 py-2.5 text-sm text-warning" role="alert">
                            <TriangleAlert className="size-4" aria-hidden="true" />
                            <div>{allocationInitialization.message || allocationInitialization.plan_message}</div>
                        </div>
                    )}

                    {/* Show success/error messages near the table for better visibility */}
                    {error && (
                        <div className="mb-3 flex items-start gap-2 rounded-lg border border-destructive/30 bg-destructive/10 px-3.5 py-2.5 text-sm text-destructive" role="alert">
                            <TriangleAlert className="size-4" aria-hidden="true" />
                            <div className="flex-1">{error}</div>
                            <button type="button" className="ml-auto shrink-0 cursor-pointer opacity-60 hover:opacity-100" onClick={() => setError("")}><X className="size-3.5" /></button>
                        </div>
                    )}
                    {success && (
                        <div className="mb-3 flex items-start gap-2 rounded-lg border border-success/30 bg-success/10 px-3.5 py-2.5 text-sm text-success" role="alert">
                            <CheckCircle2 className="size-4" aria-hidden="true" />
                            <div className="flex-1">{success}</div>
                            <button type="button" className="ml-auto shrink-0 cursor-pointer opacity-60 hover:opacity-100" onClick={() => setSuccess("")}><X className="size-3.5" /></button>
                        </div>
                    )}

                    <AllotmentFilters
                        filters={filters}
                        setFilters={updateFilters}
                        availableItemNames={itemFilterOptions}
                        notificationOptions={notificationOptions}
                        purchaseStatusOptions={purchaseStatusOptions}
                        routePlanningTarget={null}
                        defaultSearchMode={allocationInitialization?.default_search_mode}
                        defaultItemId={allocationInitialization?.default_item?.id ?? null}
                    />

                    {/* Active Filters Display */}
                    <AllotmentActionActiveFiltersDisplay
                        filters={filters}
                        itemFilterOptions={itemFilterOptions}
                        notificationOptions={notificationOptions}
                        purchaseStatusOptions={purchaseStatusOptions}
                        onRemoveFilter={(key) => {
                            const defaults = {
                                description: "",
                                exporter: "",
                                exclude_exporter: "",
                                license_number: "",
                                available_quantity_gte: "50",
                                available_quantity_lte: "",
                                available_value_gte: "100",
                                available_value_lte: "",
                                notification_number: "",
                                norm_class: "",
                                hs_code: "",
                                is_expired: "all",
                                is_restricted: "all",
                                purchase_status: purchaseStatusOptions.map(o => o.value).join(','),
                                license_status: "active",
                                item_id: "",
                                expiry_date_from: "",
                                expiry_date_to: "",
                                debit_based_on: null as DebitBasis | null
                            };
                            // Min qty/value are always shown as chips; removing one clears
                            // it (empty) instead of snapping back to the hidden default.
                            const clearToEmpty = key === 'available_quantity_gte' || key === 'available_value_gte';
                            updateFilters({ ...filters, [key]: clearToEmpty ? "" : defaults[key as keyof typeof defaults] });
                        }}
                        onClearAll={() => {
                            updateFilters({
                                description: "",
                                exporter: "",
                                exclude_exporter: "",
                                license_number: "",
                                available_quantity_gte: "50",
                                available_quantity_lte: "",
                                available_value_gte: "100",
                                available_value_lte: "",
                                notification_number: "",
                                norm_class: "",
                                hs_code: "",
                                is_expired: "all",
                                is_restricted: "all",
                                purchase_status: purchaseStatusOptions.map(o => o.value).join(','),
                                license_status: "active",
                                item_id: "",
                                expiry_date_from: "",
                                expiry_date_to: "",
                                debit_based_on: filters.debit_based_on
                            });
                        }}
                    />

                    {filtersReady && (
                        <div className="mb-3 rounded-lg border border-primary/25 bg-primary/5 px-3 py-2 text-xs text-primary">
                            {filters.debit_based_on === "PLAN" ? <><strong>PLAN BALANCE MODE</strong> — Available values are based on current remaining planned Qty and CIF.</> : <><strong>ACTUAL BALANCE MODE</strong> — Available values are based on current raw licence-item availability.</>}
                        </div>
                    )}

                    <div className="allotment-candidate-queue max-h-[650px] overflow-y-auto pr-1">
                        {groupedAvailableItems.map(([licenseKey, groupItems]) => (
                            <AvailableLicenseCard
                                key={licenseKey}
                                licenseKey={licenseKey}
                                groupItems={groupItems}
                                allocationData={allocationData}
                                calculateMaxAllocation={calculateMaxAllocation}
                                minValueFilterRaw={filters.available_value_gte}
                                isAllocating={allocateMutation.isPending}
                                allocatingItemId={allocateMutation.isPending ? allocateMutation.variables?.item?.id ?? null : null}
                                handleQuantityChange={handleQuantityChange}
                                handleValueChange={handleValueChange}
                                handleMaxQuantity={handleMaxQuantity}
                                handleMaxValue={handleMaxValue}
                                handleConfirmAllot={handleConfirmAllot}
                            />
                        ))}
                    </div>

                    {tableLoading && (
                        <div className="flex items-center justify-center gap-2 py-4 text-sm text-muted-foreground">
                            <span className="inline-block size-4 animate-spin rounded-full border-2 border-primary border-t-transparent" aria-hidden="true" />
                            Loading items…
                        </div>
                    )}

                    {!tableLoading && availableItems.length === 0 && (availableLicensesData?.code === "ALLOTMENT_REQUIREMENT_EXHAUSTED" ? (
                        <div className="flex min-h-12 items-center gap-2 rounded-lg border border-success/30 bg-success/10 px-3 text-sm font-medium text-success" role="status">
                            <CheckCircle2 className="size-4 shrink-0" aria-hidden="true" /> Allotment fully allocated — no further licence allocation is required.
                        </div>
                    ) : (
                        <div className="rounded-xl border-2 border-dashed border-border bg-card"><EmptyState icon={Inbox} title={isPlanMode ? "No applicable active plan" : "No available license items found"} description={isPlanMode ? "PLAN remains selected. Choose ACTUAL to allocate from live licence availability." : "Try adjusting the filters above"} /></div>
                    ))}

                    {/* Pagination */}
                    {totalPages > 1 && (
                        <DataPagination
                            currentPage={currentPage}
                            totalPages={totalPages}
                            pageSize={pageSize}
                            totalItems={totalItems}
                            hasPrevious={currentPage > 1}
                            hasNext={currentPage < totalPages}
                            onPageChange={setCurrentPage}
                            onPageSizeChange={() => undefined}
                            showPageSize={false}
                        />
                    )}
                </div>
            </div>

            {/* Secondary paperwork stays below allocation so the operational
                grid is immediately visible without scrolling past a form. */}
            {allotment && allotment.allotment_details && allotment.allotment_details.length > 0 && (
                <section id="transfer-letter-section" className="mb-3 overflow-hidden rounded-lg border border-border bg-card">
                    <button type="button" onClick={() => setTransferLetterOpen(open => !open)} aria-expanded={transferLetterOpen} className="flex w-full items-center justify-between gap-3 px-3 py-2 text-left hover:bg-muted/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
                        <span className="flex min-w-0 items-center gap-2"><FileText className="size-4 shrink-0 text-primary" aria-hidden="true" /><span><span className="block text-sm font-bold text-foreground">Generate Transfer Letter</span><span className="block text-xs text-muted-foreground">{allotment.allotment_details.length} selected licence{allotment.allotment_details.length === 1 ? "" : "s"} · expand to manage recipients</span></span></span>
                        <ChevronDown className={cn("size-4 shrink-0 text-muted-foreground transition-transform", transferLetterOpen && "rotate-180")} aria-hidden="true" />
                    </button>
                    <div className={transferLetterOpen ? "border-t border-border/60" : "hidden"}>
                    <TransferLetterForm
                        instanceId={id}
                        instanceType="allotment"
                        items={allotment.allotment_details.map(detail => ({
                            id: detail.id,
                            license_number: detail.license_number || '-',
                            cif_fc: detail.cif_fc || 0,
                            purchase_status: detail.purchase_status || 'N/A'
                        }))}
                        onSuccess={(msg) => toast.success(msg)}
                        onError={(msg) => toast.error(msg)}
                    />
                    </div>
                </section>
            )}

            {/* End scrollable content area */}
            </div>

            {/* Plan gate: when an allot exceeds the item's plan, open the license
                planner so the user can adjust splits, then retry the allot. */}
            <LicensePlanningPanel
                show={!!planModal}
                licenseId={planModal?.item?.license}
                licenseNumber={planModal?.item?.license_number}
                balanceCif={Number(planModal?.item?.balance_cif_fc || 0)}
                onHide={() => setPlanModal(null)}
                onSaved={() => {
                    const item = planModal?.item;
                    setPlanModal(null);
                    if (item) handleConfirmAllot(item);
                }}
            />

            {/* Delete allocation confirm dialog */}
            <ConfirmDialog
                show={deleteConfirm.show}
                title="Remove Allocation"
                message="Are you sure you want to remove this allocation?"
                severity="danger"
                confirmText="Remove"
                onConfirm={confirmDelete}
                onCancel={() => setDeleteConfirm({ show: false, allotmentItemId: null })}
            />

            {/* Copy allotment confirm dialog */}
            <ConfirmDialog
                show={copyConfirm}
                title="Copy Allotment"
                message="Are you sure you want to create a copy of this allotment?"
                severity="info"
                confirmText="Copy"
                onConfirm={async () => {
                    setCopyConfirm(false);
                    try {
                        const response = await api.post(`allotments/${id}/copy/`);
                        toast.success('Allotment copied successfully!');
                        navigate(`/allotments/${response.data.id}/edit`);
                    } catch (err: unknown) {
                        toast.error((err as { response?: { data?: { error?: string } } }).response?.data?.error || 'Failed to copy allotment');
                    }
                }}
                onCancel={() => setCopyConfirm(false)}
            />

        </div>
    );
}
