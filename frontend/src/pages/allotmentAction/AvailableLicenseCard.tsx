import { FileText, Unlock } from "lucide-react";
import { toast } from "sonner";
import api from "../../api/axios";
import ConditionBadge from "../../components/ConditionBadge";
import { openPdfPreview } from "../../utils/pdfPreview";
import { formatDate } from "../../utils/dateFormatter";
import { cn } from "@/lib/utils";
import type { AvailableItem } from "./types";

interface Props {
    licenseKey: string;
    groupItems: AvailableItem[];
    allocationData: Record<string, any>;
    /** Server-paired Qty/CIF ceiling for an item under the current basis. */
    calculateMaxAllocation: (item: AvailableItem) => Record<string, any>;
    /** `available_value_gte` filter, used to flag rows below the minimum. */
    minValueFilterRaw: string | number | undefined;
    isAllocating: boolean;
    allocatingItemId: number | string | null;
    handleQuantityChange: (itemId: any, qty: any) => void;
    handleValueChange: (itemId: any, value: any) => void;
    handleMaxQuantity: (item: any) => void;
    handleMaxValue: (item: any) => void;
    handleConfirmAllot: (item: any) => void;
}

/** One licence in the candidate queue: its header (document link, expiry, exporter) and one allocation row per item. */
export default function AvailableLicenseCard({
    licenseKey, groupItems, allocationData, calculateMaxAllocation, minValueFilterRaw,
    isAllocating, allocatingItemId, handleQuantityChange, handleValueChange, handleMaxQuantity, handleMaxValue, handleConfirmAllot,
}: Props) {
    const firstItem = groupItems[0];
    const licenseId = firstItem.license_id || firstItem.license;

    return (
        <div key={licenseKey} className="mb-3 overflow-hidden rounded-lg border border-border/80 bg-card shadow-sm transition-shadow duration-200 hover:shadow-md hover:shadow-primary/5">
            {/* ── LICENSE HEADER (compact) ── */}
            <div className="px-3 py-1.5 bg-muted/50 border-b border-border/60 text-xs">
                <div className="flex items-center gap-2 flex-wrap">
                    <button
                        onClick={async () => {
                            try {
                                const response = await api.get(`licenses/${licenseId}/merged-documents/`, { responseType: 'blob' });
                                openPdfPreview(response.data, `${licenseKey}-copy.pdf`);
                            } catch {
                                toast.error('Failed to load license document');
                            }
                        }}
                        title="View license document"
                        className="inline-flex items-center gap-1 bg-transparent border-none p-0 cursor-pointer font-bold text-sm text-primary underline decoration-dotted underline-offset-[2px] hover:opacity-80"
                    >
                        <FileText className="size-3.5" aria-hidden="true" />
                        {licenseKey}
                    </button>
                    <span className="text-muted-foreground">|</span>
                    <span className="text-muted-foreground">{formatDate(firstItem.license_expiry_date) || '—'}</span>
                    <span className="text-foreground font-semibold">{firstItem.exporter_name || '—'}</span>
                    {firstItem.license_expiry_date && (
                        <span className="text-muted-foreground">Exp: {formatDate(firstItem.license_expiry_date) || '—'}</span>
                    )}
                    {firstItem.notification_number && (
                        <span className="text-muted-foreground">Notif: {firstItem.notification_number}</span>
                    )}
                </div>
            </div>

            {/* ── GROUPED ITEMS WITH ITEM-SPECIFIC PLANNING ── */}

            {/* ── ITEMS WITH ITEM-SPECIFIC PLANNING ── */}
            <div className="p-2 space-y-3">
                {groupItems.map((item, itemIdx) => {
                    const maxAllocation = calculateMaxAllocation(item);
                    const currentAllocation = allocationData[item.id];
                    // Both figures are always shown. In Plan mode the row's
                    // legacy available_* fields describe the plan line, so use
                    // the explicit canonical positions for the common UI.
                    const actualQty = parseFloat(item.actual_position?.available_qty ?? item.available_quantity ?? "0");
                    const actualCif = parseFloat(item.actual_position?.balance_cif ?? item.balance_cif_fc ?? "0");
                    const planQty = parseFloat(item.plan_position?.remaining_qty ?? item.remaining_planned_qty ?? "0");
                    const planCif = parseFloat(item.plan_position?.remaining_cif ?? item.remaining_planned_cif ?? "0");
                    const remainingRequirementCif = parseFloat(item.allotment_requirement?.remaining_cif ?? "0");
                    const plannedQty = parseFloat(item.original_planned_quantity ?? "0");
                    const plannedCif = parseFloat(item.original_planned_cif_fc ?? "0");
                    const average = actualQty > 0 ? (actualCif / actualQty).toFixed(2) : '0.00';
                    const isReady = currentAllocation && parseFloat(currentAllocation.qty) > 0 && parseFloat(currentAllocation.cif_fc) > 0;
                    const isBlocked = !maxAllocation.enabled;
                    // Below the active Min Value filter: display only, no Qty/Value inputs.
                    const minValueFilter = Number(minValueFilterRaw) || 0;
                    const isBelowMinValue = !isBlocked && minValueFilter > 0 && maxAllocation.value < minValueFilter;

                    return (
                        <div key={item.id} className="border border-border/60 rounded p-2 bg-muted/20">
                            {/* Item header with item-specific info */}
                            {itemIdx === 0 && (
                                <div className="px-1 py-1 mb-1.5 text-xs border-b border-border/60">
                                    <div className="flex items-center gap-1.5 flex-wrap">
                                        <span className="font-bold text-foreground">{item.description}</span>
                                    {item.cif_mode && (
                                        <span
                                            className={cn("ml-2 rounded px-1.5 py-0.5 text-xs font-semibold", item.cif_mode === "INDIVIDUAL" ? "bg-warning/15 text-warning" : "bg-sky-100 text-sky-900")}
                                            title={item.cif_mode === "INDIVIDUAL" ? "Individual-value licence: value is this item's own CIF" : "Licence-level CIF: value is the shared licence balance"}
                                        >{item.cif_mode === "INDIVIDUAL" ? "Individual CIF" : "Licence CIF"}</span>
                                    )}
                                        {item.hs_code_label && (
                                            <>
                                                <span className="text-muted-foreground">·</span>
                                                <span className="text-muted-foreground">HS: {item.hs_code_label}</span>
                                            </>
                                        )}
                                    </div>
                                </div>
                            )}

                            {/* Item identifier + availability info (compact inline) */}
                            <div className="mb-1.5 flex flex-col gap-2 text-xs sm:flex-row sm:items-center sm:justify-between">
                                <div className="flex items-center gap-1.5">
                                    <span className="font-semibold text-foreground">SR #{item.serial_number}</span>
                                    {item.condition_type
                                        ? <ConditionBadge type={item.condition_type} size="xs" />
                                        : (
                                            <span className="inline-flex items-center gap-0.5 rounded border border-success/30 bg-success/10 px-1 py-px text-xs text-success">
                                                <Unlock className="size-2.5" aria-hidden="true" />Open
                                            </span>
                                        )}
                                </div>
                                <div className="flex flex-wrap items-center gap-1.5 text-muted-foreground sm:ml-auto">
                                    <span>Actual Qty: <span className="font-semibold text-foreground">{actualQty.toFixed(3)}</span></span>
                                    <span>Actual $: <span className="font-semibold text-foreground">${actualCif.toFixed(2)}</span></span>
                                    <span>Avg: <span className="font-semibold text-foreground">{average}</span></span>
                                    {item.plan_position?.exists && <>
                                        <span>Planned Qty: <span className="font-semibold text-foreground">{plannedQty.toFixed(3)}</span></span>
                                        <span>Planned $: <span className="font-semibold text-foreground">${plannedCif.toFixed(2)}</span></span>
                                        <span>Plan Remaining Qty: <span className="font-semibold text-foreground">{planQty.toFixed(3)}</span></span>
                                        <span>Plan Remaining $: <span className="font-semibold text-foreground">${planCif.toFixed(2)}</span></span>
                                    </>}
                                    <span>Max Qty: <span className="font-semibold text-foreground">{maxAllocation.qty.toFixed(3)}</span></span>
                                    <span>Max $: <span className="font-semibold text-foreground">${(remainingRequirementCif || maxAllocation.value).toFixed(2)}</span>{remainingRequirementCif > 0 && <span className="ml-1">+$20 buf</span>}</span>
                                </div>
                            </div>

                            {/* Allocation controls (compact inline) */}
                            {isBelowMinValue ? <div className="flex items-center gap-3 text-xs text-muted-foreground" role="status">
                                <span>Qty: <span className="font-semibold text-foreground">{maxAllocation.qty.toFixed(3)}</span></span>
                                <span>Value: <span className="font-semibold text-foreground">${maxAllocation.value.toFixed(2)}</span></span>
                            </div> : isBlocked ? <div className="rounded border border-warning/30 bg-warning/10 px-2 py-1 text-xs text-warning" role="status">
                                <strong className="mr-1">Allocation unavailable</strong>
                                {maxAllocation.message || "No quantity or CIF remains for the selected mode."}
                            </div> : <div className="flex items-center gap-2 flex-wrap text-xs">
                                <div className="flex min-w-[200px] flex-1 items-center gap-1 sm:min-w-[200px]">
                                    <label className="text-muted-foreground font-semibold whitespace-nowrap">Qty:</label>
                                    <input
                                        type="number"
                                        className="flex h-11 flex-1 rounded border border-input bg-card px-2 py-1 text-base outline-none transition-[color,box-shadow] placeholder:text-muted-foreground focus-visible:border-ring sm:h-7 sm:px-1.5 sm:py-0.5 sm:text-xs"
                                        value={currentAllocation?.qty || ""}
                                        onChange={(e) => handleQuantityChange(item.id, e.target.value)}
                                        placeholder="Qty"
                                        step="1"
                                        min="0"
                                        max={maxAllocation.qty}
                                        title={`Max: ${maxAllocation.qty}`}
                                    />
                                    <button
                                        className="min-h-11 rounded border border-border bg-card px-2 py-1 font-semibold text-muted-foreground cursor-pointer hover:bg-muted whitespace-nowrap sm:min-h-0 sm:px-1.5 sm:py-0.5"
                                        type="button"
                                        onClick={() => handleMaxQuantity(item)}
                                        title={`Set to max: ${maxAllocation.qty}`}
                                    >Max</button>
                                </div>

                                <div className="flex min-w-[200px] flex-1 items-center gap-1 sm:min-w-[200px]">
                                    <label className="text-muted-foreground font-semibold whitespace-nowrap">Value:</label>
                                    <input
                                        type="number"
                                        className="flex h-11 flex-1 rounded border border-input bg-card px-2 py-1 text-base outline-none transition-[color,box-shadow] placeholder:text-muted-foreground focus-visible:border-ring sm:h-7 sm:px-1.5 sm:py-0.5 sm:text-xs"
                                        value={currentAllocation?.cif_fc || ""}
                                        onChange={(e) => handleValueChange(item.id, e.target.value)}
                                        placeholder="Value"
                                        step="0.01"
                                        min="0"
                                        title={`Max: ${maxAllocation.value.toFixed(2)}`}
                                    />
                                    <button
                                        className="min-h-11 rounded border border-border bg-card px-2 py-1 font-semibold text-muted-foreground cursor-pointer hover:bg-muted whitespace-nowrap sm:min-h-0 sm:px-1.5 sm:py-0.5"
                                        type="button"
                                        onClick={() => handleMaxValue(item)}
                                        title={`Set to max: ${maxAllocation.value.toFixed(2)}`}
                                    >Max</button>
                                </div>

                                {/* Confirm button */}
                                <button
                                    className={cn(
                                        "rounded px-2.5 py-1 font-semibold whitespace-nowrap transition-all duration-200",
                                        isReady
                                            ? "bg-gradient-to-br from-primary to-primary/70 text-primary-foreground cursor-pointer hover:opacity-90"
                                            : "bg-muted text-muted-foreground cursor-not-allowed"
                                    )}
                                    onClick={() => handleConfirmAllot(item)}
                                    disabled={!isReady || isAllocating}
                                    title="Allocate this item"
                                >
                                    {allocatingItemId === item.id ? (
                                        <span className="inline-block size-2.5 animate-spin rounded-full border-2 border-current border-t-transparent" aria-hidden="true" />
                                    ) : (
                                        'Confirm'
                                    )}
                                </button>
                            </div>}
                        </div>
                    );
                })}
            </div>
        </div>
    );
}
