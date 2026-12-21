/**
 * PlanningEditor — shared planning core used by both License Overview
 * and LicensePlanningPanel (modal).
 *
 * Behaviour (Notion / Airtable / GitHub Projects pattern):
 *   • Always in view mode — a clean read-only table.
 *   • Clicking Edit on a row expands an inline editor BELOW that row only.
 *   • All other rows remain read-only.
 *   • Only one row is editable at a time.
 *   • Save / Cancel operate on that single row.
 *   • Summary cards update immediately after each Save.
 *   • onSaved() fires after every successful row-level save so the caller
 *     (report, list, modal) can refresh its own data.
 *
 * No global "Edit Planning" mode. No full-page toggle. No modals inside.
 *
 * Business logic — identical in tab and modal:
 *   fetchLicense / fetchItemPlans / bulkUpsertItemPlans
 *   3-way auto-calc  ·  remaining cap per split  ·  bulkUpsert on save
 */

import { Fragment, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { AuthContext } from "@/context/AuthContext";
import { ROLES } from "@/routes/authorizationRoles";
import { formatDate } from "@/utils/dateFormatter";
import {
    AlertTriangle,
    BookOpen,
    CheckCircle2,
    ChevronDown,
    ChevronRight,
    Circle,
    ClipboardList,
    Loader2,
    MinusCircle,
    Pencil,
    Plus,
    Save,
    Target,
    Trash2,
    X,
    XCircle,
} from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { licenseDetailKey, licenseDetailQuery } from "@/pages/license-overview/useLicenseDetail";
import { toast } from "sonner";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import {
    bulkUpsertItemPlans,
    previewItemPlanPrices,
    type PlanningPricePreview,
    deleteItemPlan,
    fetchItemPlans,
} from "@/api/licenseApi";
import { autoPlanLicense } from "@/api/planningRuleApi";

// ─────────────────────────────────────────────────────────────────────────────
// Pure helpers
// ─────────────────────────────────────────────────────────────────────────────

let _sk = 0;
const nextKey = () => `s${++_sk}`;
const num = (v: string | number | undefined | null) => parseFloat(String(v ?? 0)) || 0;
const round2 = (x: number) => Math.round((x + Number.EPSILON) * 100) / 100;
const fmt2 = (x: number) => (x ? String(round2(x)) : "");
const fmt3 = (x: number) => (x ? String(Math.round((x + Number.EPSILON) * 1000) / 1000) : "");
const fmtQty = (v: number) => v.toLocaleString("en-US", { minimumFractionDigits: 3, maximumFractionDigits: 3 });
const fmtUsd = (v: number) => `$${v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

const emptySplit = (): Split => ({
    key: nextKey(), id: null,
    item_name: "", planned_quantity: "", unit_price: "", planned_cif_fc: "", note: "",
});

const cloneSplits = (splits: Split[]): Split[] => splits.map((split) => ({ ...split }));
const cloneGroups = (groups: Group[]): Group[] => groups.map((group) => ({
    ...group,
    serials: [...group.serials],
    memberIds: [...group.memberIds],
    itemNames: group.itemNames.map((item) => ({ ...item })),
    splits: cloneSplits(group.splits),
}));

function apiErrorMessage(error: unknown, fallback: string): string {
    if (!error || typeof error !== "object" || !("response" in error)) return fallback;
    const response = (error as { response?: { data?: unknown } }).response;
    const data = response?.data;
    if (!data || typeof data !== "object") return fallback;
    for (const key of ["message", "error", "detail"] as const) {
        const value = (data as Record<string, unknown>)[key];
        if (typeof value === "string" && value.trim()) return value;
    }
    return fallback;
}

// Percentage entitlements remain visible when the operational plan is zero.
const validSplitsOf = (g: Group): Split[] =>
    g.splits.filter((sp) => sp.split_percentage != null || num(sp.planned_quantity) > 0 || num(sp.planned_cif_fc) > 0);

// Prefer the plan API's authoritative item-name label. The parent group's
// selectable names are only a compatibility fallback for older responses.
const splitLabel = (sp: Split, group: Group, index: number): string => {
    if (sp.planning_item_name) return sp.planning_item_name;
    const item = group.itemNames.find((n) => String(n.id) === sp.item_name);
    const name = item?.name;
    const hsCode = item?.hsCode;
    if (name && hsCode) return `${name} (HSN ${hsCode})`;
    return name || `Planning item ${index + 1}`;
};

// ─────────────────────────────────────────────────────────────────────────────
// Types
// ─────────────────────────────────────────────────────────────────────────────

interface PercentageUtilization {
    target_quantity: string | null;
    target_cif: string | null;
    utilized_quantity: string | null;
    utilized_cif: string | null;
    remaining_quantity: string | null;
    remaining_cif: string | null;
    over_utilized: boolean | null;
    issue: string | null;
    boe_diagnostics?: {
        count: number;
        quantity: string;
        cif: string;
        records: { row_id: number; boe_id: number; boe_number: string; reason: string }[];
    };
}

const utilizationIssueLabels: Record<string, string> = {
    TARGET_ATTRIBUTION_REQUIRED: "Percentage target attribution requires review",
    UNIT_MISMATCH: "Source units require review",
    INVOICE_ATTRIBUTION_REQUIRED: "Invoice attribution requires review",
    BOE_ATTRIBUTION_REQUIRED: "BOE attribution required",
};

const boeIssueLabels: Record<string, string> = {
    UNMAPPED_AMBIGUOUS: "No confirmed target among possible matches",
    UNMAPPED_NO_TARGET: "No eligible planning target",
    MISSING_PLANNING_TARGET: "BOE planning target is missing",
    MISSING_PLAN_TARGET: "Planning line target is missing",
    INVALID_PERSISTED_TARGET: "Saved target is invalid for this source",
    MULTIPLE_PLANNING_LINES: "More than one planning line claims this debit",
};

interface Split {
    key: string;
    id: number | null;
    importItemId?: number;
    childMembershipId?: number | null;
    mappingReviewRequired?: boolean;
    item_name: string;
    planning_item_name?: string | null;
    planned_quantity: string;
    unit_price: string;
    planned_cif_fc: string;
    note: string;
    modified_on?: string | null;
    modified_by_username?: string | null;
    effective_used_quantity?: string;
    effective_used_cif?: string;
    percentage_utilization?: PercentageUtilization | null;
    theoretical_quantity?: string;
    theoretical_cif?: string;
    reconciled_planned_quantity?: string;
    reconciled_planned_cif?: string;
    adjusted_planned_cif?: string;
    effective_unit_price?: string;
    requested_unit_price?: string | null;
    manual_effective_quantity?: string | null;
    effective_planned_cif?: string;
    candidate_planned_cif?: string;
    cif_cap_adjustment?: string;
    split_percentage?: string | null;
    remaining_entitlement_qty?: string;
    remaining_quantity?: string;
    remaining_cif?: string;
    excess_quantity?: string;
    excess_cif?: string;
    reconciliation_status?: "NOT_USED" | "PARTIALLY_UTILIZED" | "FULLY_UTILIZED" | "MANUAL_PLANNING_REQUIRED";
    needs_rebuild?: boolean;
}

interface ConfiguredItemGroup {
    import_item_id: number;
    serial_number: number;
    parent_item_name_id: number;
    parent_item_name?: string | null;
    norm_parent_id?: number | null;
    norm_code?: string | null;
    entitlement_quantity: string;
    entitlement_cif: string;
    children: { id: number; name: string; child_membership_id?: number }[];
}

interface Group {
    id: number;
    description: string;
    serials: number[];
    hsCode?: string;
    memberIds: number[];
    total_quantity: number;
    total_qty?: number;
    total_utilized_qty?: number;
    balance_qty?: number;
    available_quantity: number;
    effective_available_quantity: number;
    license_balance_cif: number;
    effective_license_balance_cif: number;
    balance_cif_fc: number;
    itemNames: { id: number; name: string; hsCode?: string | null }[];
    splits: Split[];
    configuredItemGroups?: ConfiguredItemGroup[];
    normBoeExceptions?: {product: string; quantity: string; status: string}[];
    requiresScopedPlanSave?: boolean;
    // Utilization-plan status (Original/Used/Remaining), identical across
    // every member of the group — see plan_status_for on the backend. Used
    // only counts allotments made since this plan was last (re)saved, so
    // Remaining correctly resets to Original right after a re-plan instead
    // of going permanently negative from allotments made under an older,
    // since-replaced plan.
    has_plan?: boolean;
    original_planned_quantity?: number;
    used_planned_quantity?: number;
    remaining_planned_quantity?: number;
    original_planned_cif_fc?: number;
    used_planned_cif_fc?: number;
    remaining_planned_cif_fc?: number;
    has_reconciliation?: boolean;
    reconciliation_manual_required?: boolean;
    operational_status?: "PLANNED" | "MANUAL_PLANNING_REQUIRED" | "FEASIBLE" | "SHORT" | "UNPLANNED" | "BLOCKED_UNIT_MISMATCH";
    planning_status?: "FEASIBLE" | "SHORT" | "UNPLANNED" | "BLOCKED_UNIT_MISMATCH";
    presentation_status?: string;
    shortage_qty?: number;
    feasible?: boolean;
}


function configuredParent(group: Group, split: Split) {
    return group.configuredItemGroups?.find((parent) => parent.import_item_id === split.importItemId);
}

function availableForSplit(group: Group, split: Split): number {
    const otherSplits = group.splits.filter((other) => other.key !== split.key);
    const groupAvailable = group.available_quantity
        - otherSplits.reduce((sum, other) => sum + num(other.planned_quantity), 0);
    const parent = configuredParent(group, split);
    if (!parent) return Math.max(0, groupAvailable);
    const parentAllocated = otherSplits
        .filter((other) => other.importItemId === parent.import_item_id)
        .reduce((sum, other) => sum + num(other.planned_quantity), 0);
    return Math.max(0, Math.min(groupAvailable, num(parent.entitlement_quantity) - parentAllocated));
}

type PlanStatus = "not_planned" | "partial" | "completed" | "over" | "blocked";

export interface PlanningEditorProps {
    // A route may contain a licence number rather than its database PK. Keep
    // this identifier as text so leading zeroes are not discarded.
    licenseId: string | number;
    licenseNumber: string;
    balanceCif?: number;
    canWrite: boolean;
    /** Called after every successful per-row save so the parent can refresh its data. */
    onSaved?: () => void;
}

// ─────────────────────────────────────────────────────────────────────────────
// Status helpers
// ─────────────────────────────────────────────────────────────────────────────

function groupStatus(g: Group): PlanStatus {
    if (g.presentation_status) {
        return ({ planned: "completed", partially_planned: "partial", fully_utilized: "completed", over_utilized: "over", over_planned: "over", not_planned: "not_planned" } as Record<string, PlanStatus>)[g.presentation_status] ?? "not_planned";
    }
    if (g.effective_available_quantity < 0 || g.effective_license_balance_cif < 0) return "over";

    // Reconciled child rows are authoritative for the operational plan.  The
    // backend group status predates BOE/allotment reconciliation and compares
    // theoretical planning with availability, which can incorrectly report
    // "Over Planned" after legitimate utilization.
    if (g.has_reconciliation) {
        if (g.reconciliation_manual_required) return "over";
        if (g.operational_status === "MANUAL_PLANNING_REQUIRED") return "over";
        if (g.operational_status === "PLANNED") return "completed";
        // Operational completion uses backend-normalized live balances. Small
        // non-negative residuals are zeroed centrally by the backend; negative
        // balances remain visible as genuine excess/manual-review conditions.
        const theoreticalQty = g.original_planned_quantity ?? 0;
        const theoreticalCif = g.original_planned_cif_fc ?? 0;
        if (theoreticalQty <= 1e-6 && theoreticalCif <= 1e-6) return "not_planned";
        if (g.effective_license_balance_cif === 0) return "completed";
        if (g.effective_available_quantity === 0) return "completed";
        const remainingQty = g.remaining_planned_quantity ?? 0;
        const remainingCif = g.remaining_planned_cif_fc ?? 0;
        if (remainingQty <= 1e-6 && remainingCif <= 1e-6) return "completed";
        return "partial";
    }

    if (g.operational_status === "MANUAL_PLANNING_REQUIRED") return "over";
    if (g.operational_status === "PLANNED") return "completed";

    if (g.has_plan && (
        g.effective_license_balance_cif === 0 || g.effective_available_quantity === 0
    )) {
        return "completed";
    }

    // Persisted feasibility is canonical backend data. Local arithmetic below
    // is retained only as a fallback for a new, unsaved draft.
    if (g.planning_status === "BLOCKED_UNIT_MISMATCH") return "blocked";
    if (g.planning_status === "SHORT") return "over";
    if (g.planning_status === "FEASIBLE") {
        return (g.remaining_planned_quantity ?? 0) <= 1e-6 ? "completed" : "partial";
    }
    if (g.planning_status === "UNPLANNED") return "not_planned";

    const planned = g.splits.reduce((s, sp) => s + num(sp.planned_quantity), 0);
    if (planned <= 0) return "not_planned";

    // Prefer the live Remaining Plan (Original minus usage since THIS plan
    // was last saved — see plan_status_for on the backend) over a static
    // "planned vs. currently-available" comparison. The old comparison trips
    // "Over Planned" every time a plan gets mostly/fully allotted — Available
    // Qty already nets out ALL-time consumption (including allotments made
    // under an earlier, since-replaced plan), so `planned > available` goes
    // "over" even when nothing is actually wrong. Remaining resets to
    // Original right after a re-plan and only goes negative when allotments
    // made AFTER that re-plan actually exceed it — a real problem worth
    // flagging.
    if (g.has_plan && g.remaining_planned_quantity != null) {
        const remaining = g.remaining_planned_quantity;
        if (remaining < -1e-6) return "over";
        if (remaining <= 1e-6) return "completed";
        return "partial";
    }

    if (planned > g.available_quantity + 1e-6) return "over";
    if (planned >= g.available_quantity - 1e-6) return "completed";
    return "partial";
}

const STATUS_CFG: Record<PlanStatus, { label: string; Icon: React.ElementType; badge: string }> = {
    not_planned: { label: "Not Planned",       Icon: Circle,       badge: "bg-muted text-muted-foreground ring-1 ring-border" },
    partial:     { label: "Partially Planned", Icon: MinusCircle,  badge: "bg-amber-50 text-amber-700 ring-1 ring-amber-200" },
    completed:   { label: "Planned",           Icon: CheckCircle2, badge: "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200" },
    over:        { label: "Over Planned",      Icon: XCircle,      badge: "bg-destructive/10 text-destructive ring-1 ring-destructive/30" },
    blocked:     { label: "Blocked: Unit Mismatch", Icon: XCircle, badge: "bg-destructive/10 text-destructive ring-1 ring-destructive/30" },
};

function StatusBadge({ status }: { status: PlanStatus }) {
    const { label, Icon, badge } = STATUS_CFG[status];
    return (
        <span className={cn("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-semibold", badge)}>
            <Icon className="size-3" aria-hidden="true" />
            {label}
        </span>
    );
}

// ─────────────────────────────────────────────────────────────────────────────
// SummaryCard
// ─────────────────────────────────────────────────────────────────────────────

function SummaryCard({ label, value, variant = "default", tooltip }: {
    label: string; value: string;
    variant?: "default" | "primary" | "success" | "danger" | "muted";
    tooltip?: string;
}) {
    const cls = { default: "text-foreground", primary: "text-primary", success: "text-emerald-700", danger: "text-destructive", muted: "text-muted-foreground" }[variant];
    const bg  = { default: "bg-card", primary: "bg-primary/5", success: "bg-emerald-50/50", danger: "bg-destructive/5", muted: "bg-muted/40" }[variant];
    return (
        <div title={tooltip} className={cn("flex flex-col rounded-xl border border-border/60 px-3.5 py-3", bg)}>
            <div className="text-xs font-semibold uppercase tracking-widest text-muted-foreground">{label}</div>
            <div className={cn("mt-0.5 text-base font-bold tabular-nums leading-tight", cls)}>{value}</div>
        </div>
    );
}

// ─────────────────────────────────────────────────────────────────────────────
// SplitCard — compact editable card for a single planning entry
// ─────────────────────────────────────────────────────────────────────────────

function SplitCard({
    split, index, group, canRemove, price,
    onChange, onRemove,
}: {
    split: Split; index: number; group: Group; canRemove: boolean;
    price?: PlanningPricePreview["lines"][number];
    onChange: (key: string, field: string, value: string) => void;
    onRemove: (key: string) => void;
}) {
    const parent = configuredParent(group, split);
    const fixedProduct = parent || split.childMembershipId;
    const maxForRow = availableForSplit(group, split);
    const rowOver   = num(split.planned_quantity) > maxForRow + 1e-6;

    return (
        <div className={cn(
            "rounded-xl border bg-card/80 p-4",
            rowOver ? "border-destructive/40 bg-destructive/[0.02]" : "border-border/60",
        )}>
            <div className="mb-3 flex items-center justify-between">
                <div className="flex items-center gap-2">
                    <span className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">
                        {parent ? `S.No ${parent.serial_number}` : `Planning Entry ${index + 1}`}
                    </span>
                    {rowOver && (
                        <span className="rounded-full bg-destructive/10 px-1.5 py-0.5 text-xs font-semibold text-destructive">Over</span>
                    )}
                </div>
                {canRemove && (
                    <button type="button" onClick={() => onRemove(split.key)}
                        className="flex size-6 cursor-pointer items-center justify-center rounded-md text-muted-foreground/50 hover:bg-destructive/10 hover:text-destructive transition-colors"
                        aria-label="Remove entry">
                        <Trash2 className="size-3.5" />
                    </button>
                )}
            </div>

            <div className="grid gap-2.5 sm:grid-cols-2">
                <div className="sm:col-span-2">
                    <label className="mb-1 block text-xs font-semibold uppercase tracking-wider text-muted-foreground">Item Name</label>
                    {fixedProduct ? (
                        <div className="text-sm">{splitLabel(split, group, index)}</div>
                    ) : <select value={split.item_name} onChange={(e) => onChange(split.key, "item_name", e.target.value)}
                        className="h-8 w-full rounded-lg border border-input bg-background px-2.5 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                        aria-label="Item name">
                        <option value="">— None —</option>
                        {group.itemNames.map((n) => <option key={n.id} value={n.id}>{n.name}{n.hsCode ? ` (HSN ${n.hsCode})` : ''}</option>)}
                    </select>}
                </div>

                <div>
                    <label className="mb-1 block text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                        Qty <span className="font-normal normal-case opacity-60">max {fmtQty(maxForRow)}</span>
                    </label>
                    <Input type="number" min="0" step="0.001" max={maxForRow}
                        value={split.planned_quantity}
                        onChange={(e) => onChange(split.key, "planned_quantity", e.target.value)}
                        className={cn("h-8 text-right tabular-nums", rowOver && "border-destructive")}
                        placeholder="0.000" aria-label="Planned quantity" />
                </div>

                <div>
                    <label className="mb-1 block text-xs font-semibold uppercase tracking-wider text-muted-foreground">Requested Unit Price ($)</label>
                    <Input type="number" min="0" step="0.01" value={split.unit_price}
                        onChange={(e) => onChange(split.key, "unit_price", e.target.value)}
                        className="h-8 text-right tabular-nums" placeholder="0.00" aria-label="Unit price" />
                </div>

                <div>
                    <label className="mb-1 block text-xs font-semibold uppercase tracking-wider text-muted-foreground">Requested CIF ($)</label>
                    <Input type="number" min="0" step="0.01" value={split.planned_cif_fc}
                        onChange={(e) => onChange(split.key, "planned_cif_fc", e.target.value)}
                        className="h-8 text-right tabular-nums" placeholder="0.00" aria-label="Planned CIF" />
                </div>

                <div>
                    <label className="mb-1 block text-xs font-semibold uppercase tracking-wider text-muted-foreground">Remarks</label>
                    <Input value={split.note} onChange={(e) => onChange(split.key, "note", e.target.value)}
                        className="h-8" placeholder="Optional notes…" aria-label="Remarks" />
                </div>
            </div>

            {price && (
                <div className="mt-2.5 flex flex-wrap justify-between gap-2 rounded-lg bg-muted/40 px-2.5 py-1.5 text-xs">
                    <span>Effective Unit Price {fmtUsd(num(price.unit_price))}</span>
                    <span>Planned CIF {fmtUsd(num(price.planned_cif_fc))}</span>
                    {num(price.unit_price) < num(split.unit_price) && <span>Adjusted to available CIF</span>}
                </div>
            )}
        </div>
    );
}

// ─────────────────────────────────────────────────────────────────────────────
// InlineEditor — the expanded panel that appears below the row being edited
// ─────────────────────────────────────────────────────────────────────────────

function InlineEditor({
    group, previewPrices, remainingCif, priceError, saving,
    onChange, onAddSplit, onRemoveSplit,
    onSave, onCancel,
}: {
    group: Group;
    previewPrices: Record<string, PlanningPricePreview["lines"][number]>;
    remainingCif?: string;
    priceError: string;
    saving: boolean;
    onChange: (key: string, field: string, value: string) => void;
    onAddSplit: () => void;
    onRemoveSplit: (key: string) => void;
    onSave: () => void;
    onCancel: () => void;
}) {
    const planned    = group.splits.reduce((s, sp) => s + num(sp.planned_quantity), 0);
    const remaining  = group.available_quantity - planned;
    const configuredParents = group.configuredItemGroups ?? [];
    const groupQtyOver = planned > group.available_quantity + 1e-6;
    const parentQtyOver = configuredParents.some((parent) =>
        group.splits.filter((split) => split.importItemId === parent.import_item_id)
            .reduce((sum, split) => sum + num(split.planned_quantity), 0) > num(parent.entitlement_quantity) + 1e-6,
    );
    const qtyOver = groupQtyOver || parentQtyOver;

    return (
        <div className="border-t border-border/50 bg-muted/5 px-4 pb-4 pt-3">
            {/* Per-item mini summary */}
            <div className="mb-3 grid grid-cols-3 gap-2 sm:grid-cols-5">
                <SummaryCard label="Available Qty"  value={fmtQty(group.available_quantity)} />
                <SummaryCard label="Planned Qty"    value={planned > 0 ? fmtQty(planned) : "—"}
                    variant={qtyOver ? "danger" : planned > 0 ? "default" : "muted"} />
                <SummaryCard label="Remaining Qty"  value={fmtQty(remaining)}
                    variant={remaining < -1e-6 ? "danger" : remaining < 1e-6 && planned > 0 ? "success" : "muted"} />
                <SummaryCard label="Balance CIF"    value={fmtUsd(group.balance_cif_fc)} variant="muted" />
                <SummaryCard label="Remaining CIF"  value={remainingCif === undefined ? "—" : fmtUsd(num(remainingCif))} />
            </div>

            {configuredParents.map((parent) => {
                const parentSplits = group.splits.filter((split) => split.importItemId === parent.import_item_id);
                const allocated = parentSplits.reduce((total, split) => total + num(split.planned_quantity), 0);
                const allocatedCif = parentSplits.reduce((total, split) => total + num(split.planned_cif_fc), 0);
                const parentName = parent.parent_item_name
                    ?? group.itemNames.find((name) => name.id === parent.parent_item_name_id)?.name
                    ?? group.description;
                return (
                    <section key={parent.import_item_id} className="mb-3" aria-label={`Parent entitlement for serial ${parent.serial_number}`}>
                        <h4 className="mb-1 text-sm font-semibold">
                            {parentName} · S.No {parent.serial_number}{parent.norm_code && ` · ${parent.norm_code}`}
                        </h4>
                        <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
                            <SummaryCard label="Entitlement Qty" value={fmtQty(num(parent.entitlement_quantity))} />
                            <SummaryCard label="Entitlement CIF" value={fmtUsd(num(parent.entitlement_cif))} />
                            <SummaryCard label="Allocated Qty" value={fmtQty(allocated)} />
                            <SummaryCard label="Allocated CIF" value={fmtUsd(allocatedCif)} />
                            <SummaryCard label="Unallocated Qty" value={fmtQty(num(parent.entitlement_quantity) - allocated)}
                                variant={allocated > num(parent.entitlement_quantity) + 1e-6 ? "danger" : "default"} />
                        </div>
                    </section>
                );
            })}

            {/* Over-planned warning */}
            {groupQtyOver && (
                <div className="mb-3 flex items-start gap-3 rounded-xl border border-destructive/30 bg-destructive/5 px-4 py-3">
                    <AlertTriangle className="mt-0.5 size-4 shrink-0 text-destructive" />
                    <div>
                        <div className="text-sm font-semibold text-destructive">Over Planned</div>
                        <div className="mt-1 flex flex-wrap gap-4 text-xs">
                            <span className="text-muted-foreground">Available <b className="text-foreground">{fmtQty(group.available_quantity)}</b></span>
                            <span className="text-muted-foreground">Planned <b className="text-destructive">{fmtQty(planned)}</b></span>
                            <span className="text-muted-foreground">Over by <b className="text-destructive">{fmtQty(planned - group.available_quantity)}</b></span>
                        </div>
                        <p className="mt-1.5 text-xs text-muted-foreground">Reduce planned quantity to save this item.</p>
                    </div>
                </div>
            )}

            {/* Split cards */}
            <div className="space-y-2.5">
                {group.splits.map((sp, idx) => (
                    // Saved zero-quantity rows are a compact read-only line; data and totals are unchanged.
                    sp.id !== null && group.splits.length > 1 && num(sp.planned_quantity) === 0 && num(sp.planned_cif_fc) === 0 ? (
                        <div key={sp.key} data-testid="usage-only-row" className="flex items-center justify-between rounded border border-dashed px-3 py-1.5 text-xs text-muted-foreground">
                            <span>{group.itemNames.find((n) => String(n.id) === sp.item_name)?.name ?? "Item"} — usage only (no planned quantity)</span>
                            <span className="tabular-nums">Used {fmtQty(num(sp.effective_used_quantity))} · {fmtUsd(num(sp.effective_used_cif))}</span>
                        </div>
                    ) :
                    <SplitCard
                        key={sp.key}
                        split={sp} index={idx} group={group} price={previewPrices[sp.key]}
                        canRemove={group.splits.length > 1 && !configuredParent(group, sp)}
                        onChange={onChange}
                        onRemove={onRemoveSplit}
                    />
                ))}
            </div>

            {/* Add split */}
            {(configuredParents.length === 0 || configuredParents.length < group.memberIds.length) && <button type="button" onClick={onAddSplit}
                className="mt-2.5 flex w-full cursor-pointer items-center justify-center gap-1.5 rounded-xl border border-dashed border-border py-2.5 text-sm font-medium text-muted-foreground transition-colors hover:border-primary hover:bg-primary/5 hover:text-primary">
                <Plus className="size-3.5" />Add Split
            </button>}

            {priceError && <p role="alert" className="mt-2 text-sm text-destructive">{priceError}</p>}

            {/* Action bar */}
            <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                    <Button variant="outline" size="sm" onClick={onCancel}
                        disabled={saving} className="h-7 gap-1.5 text-xs">
                        <X className="size-3.5" />Cancel
                    </Button>
                    <Button size="sm" onClick={onSave}
                        disabled={saving || qtyOver || Boolean(priceError)} className="h-7 gap-1.5 text-xs">
                        {saving ? <Loader2 className="size-3.5 animate-spin" /> : <Save className="size-3.5" />}
                        Save Changes
                    </Button>
                </div>
            </div>
        </div>
    );
}

// ─────────────────────────────────────────────────────────────────────────────
// PlanningEditor root
// ─────────────────────────────────────────────────────────────────────────────

/** Plan row shape returned by `license-item-plans/` (fields as consumed below). */
type LoadedPlanRow = {
                id: number; import_item: number; item_name?: number | null; child_membership_id?: number | null;
                item_name_review_required?: boolean;
                planning_item_name?: string | null; item_name_label?: string | null;
                planned_quantity?: number | null; unit_price?: number | null;
                requested_unit_price?: string | null; manual_effective_quantity?: string | null;
                planned_cif_fc?: number | null; note?: string | null;
                modified_on?: string | null; modified_by_username?: string | null;
                effective_used_quantity?: string; effective_used_cif?: string;
                percentage_utilization?: PercentageUtilization | null;
                theoretical_quantity?: string; theoretical_cif?: string;
                reconciled_planned_quantity?: string; reconciled_planned_cif?: string;
                adjusted_planned_cif?: string; effective_unit_price?: string;
                effective_planned_cif?: string; candidate_planned_cif?: string; cif_cap_adjustment?: string;
                split_percentage?: string | null;
                remaining_entitlement_qty?: string;
                remaining_quantity?: string; remaining_cif?: string;
                excess_quantity?: string; excess_cif?: string;
                reconciliation_status?: Split["reconciliation_status"];
                needs_rebuild?: boolean;
            };

export default function PlanningEditor({
    licenseId, licenseNumber: _licenseNumber, balanceCif = 0, canWrite, onSaved,
}: PlanningEditorProps) {
    const { hasRole } = useContext(AuthContext);
    const canMapBoe = hasRole(ROLES.BOE_MANAGER);
    const [loading, setLoading]           = useState(false);
    const [isPlanning, setIsPlanning]     = useState(false);

    const [groups, setGroups]             = useState<Group[]>([]);
    const [savedGroups, setSavedGroups]   = useState<Group[]>([]);
    const [licenseTotalCif, setLicenseTotalCif] = useState(Number(balanceCif) || 0);
    const [operational, setOperational] = useState<Record<string, number> | null>(null);

    const [editingGroupId, setEditingGroupId]   = useState<number | null>(null);
    const [savingGroupId, setSavingGroupId]     = useState<number | null>(null);
    const [deletingGroupId, setDeletingGroupId] = useState<number | null>(null);

    // Per-group split-breakdown disclosure. Defaults to expanded (every
    // planning allocation's item name/price/qty/CIF should be visible without
    // an extra click) — collapsing is an opt-in density choice, never a way
    // to hide required info.
    const [expandedIds, setExpandedIds]         = useState<Record<number, boolean>>({});
    const toggleExpand = useCallback((gId: number) => {
        setExpandedIds((prev) => ({ ...prev, [gId]: !(prev[gId] ?? true) }));
    }, []);

    // ── Load ─────────────────────────────────────────────────────────────────

    const queryClient = useQueryClient();
    const markLicenceStale = useCallback(() => {
        // Stale-only (no refetch): load() below refetches and refreshes the shared entry.
        void queryClient.invalidateQueries({ queryKey: licenseDetailKey(licenseId), exact: true, refetchType: "none" });
    }, [queryClient, licenseId]);

    const load = useCallback(async () => {
        if (!licenseId) return;
        setLoading(true);
        try {
            const [license, rawPlans] = await Promise.all([
                // Shared cache entry (`licenses/:id/`): reuses the overview page's
                // fetch when fresh; mutations mark it stale first (see markLicenceStale).
                queryClient.fetchQuery(licenseDetailQuery(licenseId)),
                fetchItemPlans(licenseId),
            ]);
            const reconciliation = (license as { operational_reconciliation?: Record<string, string | number> }).operational_reconciliation;
            if (reconciliation) {
                const numeric = Object.fromEntries(Object.entries(reconciliation).map(([key, value]) => [key, num(value)]));
                setOperational(numeric);
                setLicenseTotalCif(numeric.license_total_cif || 0);
            }
            const planList: LoadedPlanRow[] = (Array.isArray(rawPlans) ? rawPlans : (rawPlans as { results?: unknown[] })?.results ?? []) as LoadedPlanRow[];

            const splitsByItem: Record<number, Split[]> = {};
            planList.forEach((p) => {
                (splitsByItem[p.import_item] ||= []).push({
                    key: nextKey(), id: p.id,
                    importItemId: p.import_item,
                    childMembershipId: p.child_membership_id,
                    mappingReviewRequired: p.item_name_review_required,
                    item_name:        p.item_name != null ? String(p.item_name) : "",
                    planning_item_name: p.planning_item_name ?? p.item_name_label ?? null,
                    planned_quantity: p.planned_quantity != null ? String(p.planned_quantity) : "",
                    unit_price:       p.requested_unit_price ?? (p.unit_price != null ? String(p.unit_price) : ""),
                    requested_unit_price: p.requested_unit_price,
                    manual_effective_quantity: p.manual_effective_quantity,
                    planned_cif_fc:   p.planned_cif_fc != null ? String(p.planned_cif_fc) : "",
                    note:             p.note ?? "",
                    modified_on:           p.modified_on,
                    modified_by_username:  p.modified_by_username,
                    effective_used_quantity: p.effective_used_quantity,
                    effective_used_cif: p.effective_used_cif,
                    percentage_utilization: p.percentage_utilization,
                    theoretical_quantity: p.theoretical_quantity,
                    theoretical_cif: p.theoretical_cif,
                    reconciled_planned_quantity: p.reconciled_planned_quantity,
                    reconciled_planned_cif: p.reconciled_planned_cif,
                    adjusted_planned_cif: p.adjusted_planned_cif,
                    effective_unit_price: p.effective_unit_price,
                    effective_planned_cif: p.effective_planned_cif,
                    candidate_planned_cif: p.candidate_planned_cif,
                    cif_cap_adjustment: p.cif_cap_adjustment,
                    split_percentage: p.split_percentage,
                    remaining_entitlement_qty: p.remaining_entitlement_qty,
                    remaining_quantity: p.remaining_quantity,
                    remaining_cif: p.remaining_cif,
                    excess_quantity: p.excess_quantity,
                    excess_cif: p.excess_cif,
                    reconciliation_status: p.reconciliation_status,
                    needs_rebuild: p.needs_rebuild,
                });
            });

            // The backend's shared Plan Utilization service already merges
            // import items that share a planning group (same grouping
            // `plan_enforcement` uses for real allotment-cap math) into one
            // row per group — this component no longer re-derives groups
            // from the raw `import_license` list itself, so there is exactly
            // one place (the backend) that decides what counts as "the same
            // planning item". See `plan_utilization_rows` on the backend.
            const groupRows: {
                group_id: number; description?: string | null; hs_code?: string | null;
                serials?: number[]; member_ids?: number[];
                item_names?: { id: number; name: string; hs_code?: string | null }[];
                configured_item_groups?: ConfiguredItemGroup[];
                norm_boe_exceptions?: Group["normBoeExceptions"];
                requires_scoped_plan_save?: boolean;
                available_quantity?: string | number; total_quantity?: string | number;
                total_qty?: string | number; total_utilized_qty?: string | number; balance_qty?: string | number;
                effective_available_quantity?: string | number;
                license_balance_cif?: string | number;
                effective_license_balance_cif?: string | number;
                balance_cif_fc?: string | number;
                has_plan?: boolean;
                original_quantity?: string | number; used_quantity?: string | number; remaining_quantity?: string | number;
                original_cif_fc?: string | number; used_cif_fc?: string | number; remaining_cif_fc?: string | number;
                shortage_qty?: string | number; feasible?: boolean;
                status?: "FEASIBLE" | "SHORT" | "UNPLANNED" | "BLOCKED_UNIT_MISMATCH";
                presentation_status?: string;
                operational_status?: Group["operational_status"];
                reconciled_totals?: {
                    original_quantity: string; original_cif_fc: string; used_quantity: string; used_cif_fc: string;
                    remaining_quantity: string; remaining_cif_fc: string; manual_required: boolean;
                };
            }[] = Array.isArray(license?.plan_utilization) ? license.plan_utilization : [];

            const built: Group[] = groupRows.map((grp) => {
                const memberIds = grp.member_ids ?? [];
                // Union every merged member's plan lines — defensive, same as
                // the backend's own union across group_ids_of — rather than
                // assuming plans only ever live on the representative member.
                const splits = memberIds.flatMap((mid) => splitsByItem[mid] ?? []);
                const configuredItemGroups = grp.configured_item_groups ?? [];
                const missingChildren = configuredItemGroups.flatMap((parent) =>
                    parent.children
                        .filter((child) => !(splitsByItem[parent.import_item_id] ?? [])
                            .some((split) => !split.mappingReviewRequired
                                && split.item_name === String(child.id)
                                && (!split.childMembershipId || split.childMembershipId === child.child_membership_id)))
                        .map((child): Split => ({
                            ...emptySplit(),
                            importItemId: parent.import_item_id,
                            childMembershipId: child.child_membership_id,
                            item_name: String(child.id),
                            planning_item_name: child.name,
                        })),
                );
                const firstStandalone = memberIds.find((memberId) =>
                    !configuredItemGroups.some((parent) => parent.import_item_id === memberId),
                );
                const editableSplits = [...splits, ...missingChildren];
                if (configuredItemGroups.length && firstStandalone !== undefined
                    && !splits.some((split) => !configuredItemGroups.some((parent) =>
                        parent.import_item_id === split.importItemId,
                    ))) {
                    editableSplits.push({ ...emptySplit(), importItemId: firstStandalone });
                }
                const group: Group = {
                    id: grp.group_id,
                    description: grp.description || `ID:${grp.group_id}`,
                    serials: grp.serials ?? [],
                    hsCode: grp.hs_code || undefined,
                    memberIds,
                    total_quantity: Number(grp.total_quantity ?? 0),
                    total_qty: Number(grp.total_qty ?? grp.total_quantity ?? 0),
                    // Keep an omitted aggregate distinct from an explicit
                    // zero so the view can safely use reconciled split usage
                    // as its backwards-compatible display fallback.
                    total_utilized_qty: grp.total_utilized_qty == null ? undefined : Number(grp.total_utilized_qty),
                    balance_qty: Number(grp.balance_qty ?? 0),
                    available_quantity: Number(grp.available_quantity ?? 0),
                    effective_available_quantity: Number(grp.effective_available_quantity ?? grp.available_quantity ?? 0),
                    license_balance_cif: Number(grp.license_balance_cif ?? license?.get_balance_cif ?? 0),
                    effective_license_balance_cif: Number(
                        grp.effective_license_balance_cif ?? grp.license_balance_cif ?? license?.get_balance_cif ?? 0,
                    ),
                    balance_cif_fc: Number(grp.balance_cif_fc ?? 0),
                    itemNames: (grp.item_names ?? []).map(n => ({ id: n.id, name: n.name, hsCode: n.hs_code || undefined })),
                    configuredItemGroups,
                    normBoeExceptions: grp.norm_boe_exceptions,
                    requiresScopedPlanSave: grp.requires_scoped_plan_save
                        || splits.some((split) => !!split.childMembershipId),
                    splits: editableSplits.length ? editableSplits : [emptySplit()],
                    operational_status: grp.operational_status,
                    presentation_status: grp.presentation_status,
                };
                // Group totals are computed once on the backend (`reconciled_totals`); never summed here.
                const totals = grp.reconciled_totals;
                if (totals) {
                    group.has_plan = true;
                    group.has_reconciliation = true;
                    group.original_planned_quantity = Number(totals.original_quantity);
                    group.original_planned_cif_fc = Number(totals.original_cif_fc);
                    group.used_planned_quantity = Number(totals.used_quantity);
                    group.used_planned_cif_fc = Number(totals.used_cif_fc);
                    group.remaining_planned_quantity = Number(totals.remaining_quantity);
                    group.remaining_planned_cif_fc = Number(totals.remaining_cif_fc);
                    group.reconciliation_manual_required = totals.manual_required;
                } else if (grp.has_plan) {
                    group.has_plan = true;
                    group.original_planned_quantity  = Number(grp.original_quantity ?? 0);
                    group.used_planned_quantity      = Number(grp.used_quantity ?? 0);
                    group.remaining_planned_quantity = Number(grp.remaining_quantity ?? 0);
                    group.original_planned_cif_fc    = Number(grp.original_cif_fc ?? 0);
                    group.used_planned_cif_fc        = Number(grp.used_cif_fc ?? 0);
                    group.remaining_planned_cif_fc    = Number(grp.remaining_cif_fc ?? 0);
                }
                // Retain the legacy status only for records that do not yet
                // have child-level reconciliation data.
                group.planning_status = group.has_reconciliation ? undefined : grp.status;
                group.shortage_qty = Number(grp.shortage_qty ?? 0);
                group.feasible = grp.feasible;
                return group;
            });

            setGroups(built);
            setSavedGroups(cloneGroups(built));
            const exportItems = Array.isArray(license?.export_license) ? license.export_license : [];
            const totalCif = exportItems.reduce(
                (sum: number, item: { cif_fc?: string | number | null }) => sum + Number(item.cif_fc ?? 0),
                0,
            );
            setLicenseTotalCif(totalCif || Number(license?.total_cif ?? balanceCif) || 0);
            setEditingGroupId(null);
        } catch { toast.error("Failed to load plan data"); }
        finally { setLoading(false); }
    }, [licenseId, balanceCif, queryClient]);

    useEffect(() => { void load(); }, [load]);
    useEffect(() => {
        if (editingGroupId !== null) return;
        const refresh = () => { markLicenceStale(); void load(); };
        window.addEventListener("focus", refresh);
        return () => window.removeEventListener("focus", refresh);
    }, [editingGroupId, load, markLicenceStale]);

    // ── Edit / Cancel ─────────────────────────────────────────────────────────

    const openEditor = useCallback((gId: number) => {
        setGroups((prev) => prev.map((g) => {
            if (g.id === editingGroupId) {
                const saved = savedGroups.find((s) => s.id === editingGroupId);
                return saved ? { ...g, splits: cloneSplits(saved.splits) } : g;
            }
            return g;
        }));
        setEditingGroupId(gId);
    }, [editingGroupId, savedGroups]);

    const cancelEditor = useCallback(() => {
        if (editingGroupId === null) return;
        const saved = savedGroups.find((s) => s.id === editingGroupId);
        setGroups((prev) => prev.map((g) =>
            g.id === editingGroupId && saved ? { ...g, splits: cloneSplits(saved.splits) } : g,
        ));
        setEditingGroupId(null);
    }, [editingGroupId, savedGroups]);

    // ── 3-way auto-calc ───────────────────────────────────────────────────────

    const changeSplit = useCallback((gId: number, key: string, field: string, value: string) => {
        setGroups((prev) => prev.map((g) => {
            if (g.id !== gId) return g;
            return {
                ...g,
                splits: g.splits.map((sp) => {
                    if (sp.key !== key) return sp;
                    const updated = { ...sp, [field]: value };
                    const q = num(updated.planned_quantity);
                    const p = num(updated.unit_price);
                    const c = num(updated.planned_cif_fc);
                    const maxForRow = availableForSplit(g, sp);
                    if (field === "planned_quantity" || field === "unit_price") {
                        if (q > 0 && p > 0) updated.planned_cif_fc = fmt2(q * p);
                        else if (configuredParent(g, sp)) updated.planned_cif_fc = "";
                    } else if (field === "planned_cif_fc") {
                        if (p > 0 && c > 0) updated.planned_quantity = fmt3(Math.min(c / p, maxForRow));
                        else if (q > 0 && c > 0) updated.unit_price = fmt2(c / q);
                    }
                    return updated;
                }),
            };
        }));
    }, []);

    const addSplit = useCallback((gId: number) => {
        setGroups((prev) => prev.map((g) => {
            if (g.id !== gId) return g;
            const importItemId = g.memberIds.find((id) =>
                !g.configuredItemGroups?.some((parent) => parent.import_item_id === id),
            );
            return { ...g, splits: [...g.splits, { ...emptySplit(), importItemId }] };
        }));
    }, []);

    const removeSplit = useCallback((gId: number, key: string) => {
        setGroups((prev) => prev.map((g) =>
            g.id === gId && g.splits.length > 1
                ? { ...g, splits: g.splits.filter((s) => s.key !== key) }
                : g,
        ));
    }, []);

    // ── Save (per-row) ────────────────────────────────────────────────────────

    const buildPlanDraft = useCallback((group: Group) => {
        const original = savedGroups.find((saved) => saved.id === group.id);
        const splits = group.splits.filter((split) => {
            const saved = original?.splits.find((row) => row.id !== null && row.id === split.id);
            return saved
                ? saved.item_name !== split.item_name || saved.note !== split.note
                    || num(saved.planned_quantity) !== num(split.planned_quantity)
                    || num(saved.unit_price) !== num(split.unit_price)
                : num(split.planned_quantity) > 0;
        });
        const lines = splits.map((split) => {
            const configuredChild = !split.mappingReviewRequired
                ? configuredParent(group, split)?.children.find((child) => String(child.id) === split.item_name)
                : undefined;
            const membershipId = split.childMembershipId ?? configuredChild?.child_membership_id;
            return {
                ...(split.id !== null ? { id: split.id } : {}),
                ...(membershipId ? { child_membership_id: membershipId } : {}),
                import_item: split.importItemId ?? group.id,
                item_name: split.item_name ? Number(split.item_name) : null,
                planned_quantity: num(split.planned_quantity),
                requested_unit_price: split.unit_price || "0",
                note: split.note || "",
            };
        });
        const removed = (original?.splits ?? []).filter((split) =>
            split.id !== null && !group.splits.some((current) => current.id === split.id));
        return {
            keys: splits.map((split) => split.key),
            lines: [...lines, ...removed.map((split) => ({
                id: split.id, import_item: split.importItemId ?? group.id,
                item_name: split.item_name ? Number(split.item_name) : null,
                planned_quantity: 0, requested_unit_price: "0",
            }))],
        };
    }, [savedGroups]);

    const editingGroup = groups.find((group) => group.id === editingGroupId);
    const draft = useMemo(() => editingGroup ? buildPlanDraft(editingGroup) : null, [editingGroup, buildPlanDraft]);
    const [pricePreview, setPricePreview] = useState<{
        draft: typeof draft; result?: PlanningPricePreview; error?: string;
    } | null>(null);
    useEffect(() => {
        if (!draft?.lines.length || editingGroupId === null) return;
        const controller = new AbortController();
        const timer = setTimeout(() => {
            void previewItemPlanPrices(licenseId, draft.lines, editingGroupId, controller.signal)
                .then((result) => { if (!controller.signal.aborted) setPricePreview({ draft, result }); })
                .catch((error: unknown) => {
                    if (!controller.signal.aborted) setPricePreview({
                        draft, error: apiErrorMessage(error, "Unable to calculate the planning price."),
                    });
                });
        }, 300);
        return () => { clearTimeout(timer); controller.abort(); };
    }, [draft, editingGroupId, licenseId]);
    const currentPreview = pricePreview?.draft === draft ? pricePreview : null;
    const previewPrices = Object.fromEntries((currentPreview?.result?.lines ?? []).map(
        (line) => [draft?.keys[line.request_index], line],
    ));

    const saveGroup = useCallback(async (gId: number) => {
        const g = groups.find((gr) => gr.id === gId);
        if (!g) return;

        const totalQty = g.splits.reduce((s, sp) => s + num(sp.planned_quantity), 0);
        if (totalQty > g.available_quantity + 1e-6) {
            toast.error(`Planned qty (${totalQty.toFixed(3)}) exceeds available (${g.available_quantity.toFixed(3)})`);
            return;
        }
        const { lines } = buildPlanDraft(g);

        setSavingGroupId(gId);
        try {
            await bulkUpsertItemPlans(licenseId, lines, g.id);
            toast.success(`Saved — ${g.description}`);
            setSavedGroups((prev) => prev.map((sg) =>
                sg.id === gId ? { ...sg, splits: cloneSplits(g.splits) } : sg,
            ));
            setEditingGroupId(null);
            markLicenceStale();
            await load();
            onSaved?.();
        } catch (err: unknown) {
            const data = (err as { response?: { data?: { error?: string; message?: string; errors?: unknown } } })?.response?.data;
            toast.error(data?.message || data?.error || (data?.errors ? JSON.stringify(data.errors) : null) || "Failed to save");
        } finally {
            setSavingGroupId(null);
        }
    }, [groups, licenseId, load, markLicenceStale, onSaved, buildPlanDraft]);

    // ── Delete (per-row) ──────────────────────────────────────────────────────

    const deleteGroup = useCallback(async (gId: number) => {
        const g = groups.find((gr) => gr.id === gId);
        if (!g) return;

        const savedSplitIds = g.splits.map((sp) => sp.id).filter((id): id is number => id !== null);
        if (savedSplitIds.length === 0) return;

        const ok = window.confirm(`Delete the plan for "${g.description}"?\n\nThis removes every saved planning entry for this item and cannot be undone.`);
        if (!ok) return;

        setDeletingGroupId(gId);
        try {
            await Promise.all(savedSplitIds.map((id) => deleteItemPlan(id)));
            toast.success(`Plan deleted — ${g.description}`);
            if (editingGroupId === gId) setEditingGroupId(null);
            markLicenceStale();
            await load();
            onSaved?.();
        } catch {
            toast.error("Failed to delete plan");
        } finally {
            setDeletingGroupId(null);
        }
    }, [groups, editingGroupId, load, markLicenceStale, onSaved]);

    // ── Auto Plan ────────────────────────────────────────────────────────

    const requiresManualNormPlanning = groups.some((group) =>
        group.configuredItemGroups?.some((parent) => !!parent.norm_parent_id)
        || group.splits.some((split) => !!split.childMembershipId),
    );

    const handleAutoPlan = useCallback(async () => {
        if (!licenseId || isPlanning || requiresManualNormPlanning) {
            return;
        }
        setIsPlanning(true);
        try {
            const result = await autoPlanLicense(Number(licenseId));
            // The synchronous endpoint only resolves after the planner's
            // transaction commits. Refresh this licence's canonical planning
            // projection once, rather than polling a background status.
            markLicenceStale();
            await load();
            onSaved?.();
            toast.success(result.message || "Auto Plan completed.");
        } catch (error: unknown) {
            toast.error(apiErrorMessage(error, "Failed to auto-plan license"));
        } finally {
            setIsPlanning(false);
        }
    }, [licenseId, isPlanning, load, markLicenceStale, onSaved, requiresManualNormPlanning]);

    // ── Derived totals ─────────────────────────────────────────────────────────

    const totals = useMemo(() => {
        let totalAvail = 0, theoreticalPlanned = 0, theoreticalCif = 0;
        let effectivePlanned = 0, effectiveCif = 0, usedQuantity = 0, usedCif = 0;
        let lastUpdated: string | null = null;
        groups.forEach((g) => {
            totalAvail   += g.available_quantity;
            const groupTheoreticalQty = g.splits.reduce(
                (s, sp) => s + num(sp.theoretical_quantity ?? sp.reconciled_planned_quantity ?? sp.planned_quantity), 0,
            );
            const groupTheoreticalCif = g.splits.reduce(
                (s, sp) => s + num(sp.theoretical_cif ?? sp.reconciled_planned_cif ?? sp.planned_cif_fc), 0,
            );
            theoreticalPlanned += groupTheoreticalQty;
            theoreticalCif += groupTheoreticalCif;
            effectivePlanned += g.splits.reduce((sum, split) =>
                sum + num(split.manual_effective_quantity ?? split.theoretical_quantity
                    ?? split.reconciled_planned_quantity ?? split.planned_quantity), 0);
            effectiveCif += g.splits.reduce((sum, split) =>
                sum + num(split.requested_unit_price != null ? split.effective_planned_cif
                    : split.theoretical_cif ?? split.reconciled_planned_cif ?? split.planned_cif_fc), 0);
            usedQuantity += g.has_reconciliation ? (g.used_planned_quantity ?? 0) : 0;
            usedCif += g.has_reconciliation ? (g.used_planned_cif_fc ?? 0) : 0;
            g.splits.forEach((sp) => {
                if (sp.modified_on) {
                    const d = new Date(sp.modified_on);
                    if (!isNaN(d.getTime()) && (!lastUpdated || sp.modified_on > lastUpdated)) {
                        lastUpdated = sp.modified_on;
                    }
                }
            });
        });
        const lastUpdatedLabel = lastUpdated
            ? formatDate(lastUpdated)
            : null;
        return {
            totalAvail, theoreticalPlanned, theoreticalCif,
            effectivePlanned, effectiveCif, usedQuantity, usedCif,
            remaining: totalAvail - effectivePlanned,
            cifRemaining: licenseTotalCif - effectiveCif,
            lastUpdatedLabel,
        };
    }, [groups, licenseTotalCif]);

    const anyPlanExists = groups.some((g) => g.splits.some((s) => s.id !== null));

    // ── Render ─────────────────────────────────────────────────────────────────

    if (loading) {
        return (
            <div className="space-y-3 py-4">
                <Skeleton className="h-20 w-full rounded-xl" />
                <Skeleton className="h-48 w-full rounded-xl" />
            </div>
        );
    }

    if (!canWrite) {
        return <div className="py-8 text-center text-sm text-muted-foreground">You don't have permission to plan utilization for this license.</div>;
    }

    return (
        <div className="py-3 space-y-4">
            {/* ── Header ───────────────────────────────────────────── */}
            <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                    <div className="flex items-center gap-2 text-sm font-semibold text-foreground">
                        <Target className="size-4 text-primary" aria-hidden="true" />
                        Plan utilization
                    </div>
                    {totals.lastUpdatedLabel && (
                        <span className="text-xs text-muted-foreground">
                            · Last updated: {totals.lastUpdatedLabel}
                        </span>
                    )}
                </div>
                <div className="flex items-center gap-2">
                    <Button
                        type="button"
                        onClick={handleAutoPlan}
                        disabled={isPlanning || requiresManualNormPlanning}
                        title={requiresManualNormPlanning ? "Use Edit to plan norm-scoped sub-items." : undefined}
                        size="sm"
                        className="gap-2 bg-amber-50 text-amber-600 border border-amber-200 hover:bg-amber-100"
                    >
                        {isPlanning ? (
                            <Loader2 className="size-3.5 animate-spin" aria-hidden="true" />
                        ) : (
                            <Target className="size-3.5" aria-hidden="true" />
                        )}
                        {isPlanning ? "Planning…" : "Auto Plan"}
                    </Button>
                </div>
            </div>

            {/* Backend reconciliation is the sole source for these values. */}
            <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
                <SummaryCard label="License Total CIF" value={fmtUsd(operational?.license_total_cif ?? licenseTotalCif)} variant="muted" />
                <SummaryCard label="Actual BOE CIF" value={fmtUsd(operational?.actual_boe_cif ?? 0)} variant="muted" />
                <SummaryCard label="Actual Allotment CIF" value={fmtUsd(operational?.actual_allotment_cif ?? 0)} variant="muted" />
                <SummaryCard label="Total Actual Used CIF" value={fmtUsd(operational?.total_actual_cif ?? 0)} variant="muted" />
                <SummaryCard label="Actual Balance CIF" value={fmtUsd(operational?.actual_balance_cif ?? 0)} variant="success" tooltip="Licence Total CIF minus actual BOE and allotment CIF. This is the CIF available before new planning." />
                <SummaryCard label="New Planned CIF" value={fmtUsd(operational?.new_planned_cif ?? totals.effectiveCif)} variant="primary" />
                <SummaryCard label="Total Accounted CIF" value={fmtUsd(operational?.total_accounted_cif ?? 0)} variant="primary" />
                <SummaryCard label={operational?.remaining_planning_cif === undefined ? "Final Balance CIF" : "Remaining Planning CIF"}
                    value={fmtUsd(operational?.remaining_planning_cif ?? operational?.final_balance_cif ?? operational?.balance_cif ?? 0)}
                    variant="success" />
                <SummaryCard label="Overdrawn CIF" value={fmtUsd(operational?.overdrawn_cif ?? 0)} variant={(operational?.overdrawn_cif ?? 0) > 0 ? "danger" : "muted"} />
            </div>
            {totals.cifRemaining < -1e-6 && (
                <div className="rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-3">
                    <div className="font-semibold text-destructive">Manual Planning Required</div>
                    <div className="text-xs text-muted-foreground">
                        The effective remaining plan exceeds License Total CIF by {fmtUsd(Math.abs(totals.cifRemaining))}. Reason: TOTAL_CIF_EXCEEDED.
                    </div>
                </div>
            )}

            {/* ── Planned Items table ──────────────────────────────── */}
            <div className="overflow-hidden rounded-xl border border-border/60">
                <div className="flex items-center justify-between border-b border-border/50 bg-muted/30 px-4 py-2.5">
                    <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                        <ClipboardList className="size-3.5" />Planned Items
                        <span className="ml-1 rounded-full bg-muted px-1.5 py-0.5 text-xs font-semibold text-muted-foreground">
                            {groups.length}
                        </span>
                    </div>
                    {editingGroupId !== null && (
                        <span className="text-xs font-medium text-amber-700">
                            1 item open for editing
                        </span>
                    )}
                </div>

                <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                        <thead className="bg-muted/50">
                            <tr className="border-b border-border/50 text-left text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                                <th scope="col" className="px-4 py-2.5">Item</th>
                                <th scope="col" className="px-4 py-2.5">HS Code</th>
                                <th scope="col" className="px-4 py-2.5">S.No</th>
                                <th scope="col" className="px-4 py-2.5">Status</th>
                                <th scope="col" className="px-4 py-2.5 text-right">Total Qty</th>
                                <th scope="col" className="px-4 py-2.5 text-right">Total Utilized Qty</th>
                                <th scope="col" className="px-4 py-2.5 text-right">Available Qty</th>
                                <th scope="col" className="px-4 py-2.5 text-right">Planned Qty</th>
                                <th scope="col" className="px-4 py-2.5 text-right">Balance Qty</th>
                                <th scope="col" className="px-4 py-2.5 text-right">Unit Price</th>
                                <th scope="col" className="px-4 py-2.5 text-right">Planned CIF</th>
                                <th scope="col" className="px-4 py-2.5 text-center">Actions</th>
                            </tr>
                        </thead>
                        <tbody>
                            {groups.map((g) => {
                                const status     = groupStatus(g);
                                const planned    = g.splits.reduce((s, sp) => s + num(sp.manual_effective_quantity ?? sp.planned_quantity), 0);
                                const plannedCif = g.splits.reduce((s, sp) => s + num(sp.effective_planned_cif), 0);
                                const totalQty = g.total_qty ?? g.total_quantity;
                                // Older utilization responses omit the group aggregate while
                                // retaining authoritative reconciled usage on every split.
                                // Do not render a misleading zero in that case: derive the
                                // displayed group total from those mutually-exclusive split
                                // rows.  Newer responses still take the explicit aggregate.
                                const totalUtilized = g.total_utilized_qty ?? g.splits.reduce(
                                    (sum, split) => sum + num(split.effective_used_quantity), 0,
                                );
                                const balanceQty = g.balance_qty ?? 0;
                                const isEditing  = editingGroupId === g.id;
                                const isSaving   = savingGroupId === g.id;
                                const splitRows  = validSplitsOf(g);
                                const hasSplitRows = splitRows.length > 0;
                                const hasManualPrice = splitRows.some((split) => split.requested_unit_price != null);
                                const effectivePrice = hasManualPrice
                                    ? splitRows.length === 1 ? fmtUsd(num(splitRows[0].effective_unit_price)) : "Per line"
                                    : planned > 0 && plannedCif > 0 ? fmtUsd(round2(plannedCif / planned)) : "—";
                                const isExpanded   = hasSplitRows && (expandedIds[g.id] ?? true);
                                const splitRowsId  = `plan-splits-${g.id}`;

                                // Planned Qty/CIF are the license-specific actual-first
                                // allocation. Remaining is explicit beneath it; status still
                                // derives from the backend-toleranced remaining values.
                                // Main table is the actual saved plan. Targets
                                // remain in expanded detail and never replace
                                // this quantity/CIF pair.
                                const displayQty      = planned;
                                const displayCif      = plannedCif;

                                return (
                                    <Fragment key={g.id}>
                                        <tr
                                            key={g.id}
                                            className={cn(
                                                "border-b border-border/40 transition-colors",
                                                isEditing ? "bg-primary/5 border-primary/20" : "hover:bg-muted/20",
                                            )}
                                        >
                                            <td className="px-4 py-3">
                                                <div className="flex items-start gap-1.5">
                                                    {hasSplitRows ? (
                                                        <button
                                                            type="button"
                                                            onClick={() => toggleExpand(g.id)}
                                                            aria-expanded={isExpanded}
                                                            aria-controls={splitRowsId}
                                                            aria-label={`${isExpanded ? "Collapse" : "Expand"} ${splitRows.length} planning item${splitRows.length > 1 ? "s" : ""} for ${g.description}`}
                                                            className="mt-0.5 flex size-4 shrink-0 cursor-pointer items-center justify-center rounded text-muted-foreground/60 transition-colors hover:text-foreground"
                                                        >
                                                            {isExpanded ? <ChevronDown className="size-3.5" /> : <ChevronRight className="size-3.5" />}
                                                        </button>
                                                    ) : (
                                                        <span className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
                                                    )}
                                                    <div>
                                                        <div className="font-medium text-foreground">{g.description}</div>
                                                        {g.normBoeExceptions?.map((row, index) => <div key={index} className="mt-1 text-xs text-destructive">
                                                            {row.product || "BOE product"} · {fmtQty(num(row.quantity))} · {row.status}
                                                        </div>)}
                                                        {hasSplitRows && (
                                                            <span className="sr-only">
                                                                {splitRows.length} planning item{splitRows.length > 1 ? "s" : ""}
                                                            </span>
                                                        )}
                                                    </div>
                                                </div>
                                            </td>
                                            <td className="px-4 py-3 text-muted-foreground">{g.hsCode || "—"}</td>
                                            <td className="px-4 py-3 text-muted-foreground">{g.serials.join(", ")}</td>
                                            <td className="px-4 py-3">
                                                <StatusBadge status={status} />
                                            </td>
                                            <td className="px-4 py-3 text-right tabular-nums">{fmtQty(totalQty)}</td>
                                            <td className="px-4 py-3 text-right tabular-nums">{fmtQty(totalUtilized)}</td>
                                            <td className="px-4 py-3 text-right tabular-nums">{fmtQty(g.available_quantity)}</td>
                                            <td className="px-4 py-3 text-right tabular-nums font-semibold">
                                                {planned > 0 ? (
                                                    <span className={displayQty < -1e-6 ? "text-destructive" : undefined}>{fmtQty(displayQty)}</span>
                                                ) : <span className="font-normal text-muted-foreground">—</span>}
                                            </td>
                                            <td className="px-4 py-3 text-right tabular-nums">{fmtQty(balanceQty)}</td>
                                            <td className="px-4 py-3 text-right tabular-nums text-muted-foreground">
                                                {effectivePrice}
                                            </td>
                                            <td className="px-4 py-3 text-right tabular-nums">
                                                {plannedCif > 0 ? (
                                                    <span className={cn("font-semibold", displayCif < -1e-6 ? "text-destructive" : "text-primary")}>{fmtUsd(displayCif)}</span>
                                                ) : <span className="text-muted-foreground">—</span>}
                                            </td>
                                            <td className="px-4 py-3 text-center">
                                                {isEditing ? (
                                                    <span className="text-xs font-medium text-primary">Editing ↓</span>
                                                ) : (
                                                    <div className="flex items-center justify-center gap-1">
                                                        <Button
                                                            variant="ghost" size="sm"
                                                            onClick={() => openEditor(g.id)}
                                                            disabled={savingGroupId !== null || deletingGroupId !== null}
                                                            className="h-7 gap-1.5 text-xs text-muted-foreground hover:text-foreground"
                                                            aria-label={`Edit planning for ${g.description}`}
                                                        >
                                                            <Pencil className="size-3.5" />Edit
                                                        </Button>
                                                        {g.has_plan && (
                                                            <Button
                                                                variant="ghost" size="sm"
                                                                onClick={() => deleteGroup(g.id)}
                                                                disabled={savingGroupId !== null || deletingGroupId !== null}
                                                                className="h-7 gap-1.5 text-xs text-muted-foreground hover:bg-destructive/10 hover:text-destructive"
                                                                aria-label={`Delete plan for ${g.description}`}
                                                            >
                                                                {deletingGroupId === g.id
                                                                    ? <Loader2 className="size-3.5 animate-spin" />
                                                                    : <Trash2 className="size-3.5" />}
                                                                Delete
                                                            </Button>
                                                        )}
                                                    </div>
                                                )}
                                            </td>
                                        </tr>

                                        {isExpanded && splitRows.map((sp, si) => (
                                            <tr
                                                key={`${g.id}-split-${sp.key}`}
                                                id={si === 0 ? splitRowsId : undefined}
                                                className="border-b border-border/30 bg-primary/[0.02]"
                                            >
                                                <td colSpan={12} className="px-4 py-2 pl-11">
                                                    <div className="flex flex-wrap items-center gap-2 text-xs">
                                                        <span className="text-muted-foreground/50" aria-hidden="true">└</span>
                                                        <span className="text-muted-foreground">Planning Item:</span>
                                                        <span className="font-medium text-foreground">{splitLabel(sp, g, si)}</span>
                                                        {sp.split_percentage == null && (
                                                            <span className="rounded-full bg-muted px-1.5 py-0.5 text-[9.5px] font-semibold text-muted-foreground">
                                                                {(sp.reconciliation_status ?? "NOT_USED").replace(/_/g, " ")}
                                                            </span>
                                                        )}
                                                        {sp.percentage_utilization?.over_utilized && <span className="font-semibold text-destructive">Over-utilized</span>}
                                                        {sp.percentage_utilization?.issue && (
                                                            <span className="font-semibold text-amber-800">
                                                                {utilizationIssueLabels[sp.percentage_utilization.issue] ?? "Utilization unavailable"}
                                                            </span>
                                                        )}
                                                        {sp.needs_rebuild && <span className="rounded-full bg-amber-100 px-1.5 py-0.5 text-[9.5px] font-semibold text-amber-800">Needs Rebuild</span>}
                                                    </div>
                                                    {sp.percentage_utilization?.boe_diagnostics && (() => {
                                                        const diagnostic = sp.percentage_utilization.boe_diagnostics;
                                                        return <details id={`boe-unresolved-${sp.key}`} className="mt-2 text-xs">
                                                            <summary className="cursor-pointer">
                                                                {diagnostic.count} unresolved BOE {diagnostic.count === 1 ? "debit row" : "debit rows"} · {fmtQty(num(diagnostic.quantity))} · {fmtUsd(num(diagnostic.cif))}
                                                            </summary>
                                                            <ul className="mt-1 space-y-1">
                                                                {diagnostic.records.map((row) => <li key={row.row_id}>
                                                                    BOE {row.boe_number} · {boeIssueLabels[row.reason] ?? row.reason.replace(/_/g, " ").toLowerCase()} ·{" "}
                                                                    <a className="underline" href={`/bill-of-entries/${row.boe_id}${canMapBoe ? "/edit" : ""}`}>{canMapBoe ? "Review and map" : "Review BOE"}</a>
                                                                </li>)}
                                                            </ul>
                                                        </details>;
                                                    })()}
                                                    <dl className="mt-2 grid max-w-[calc(100vw-6rem)] grid-cols-2 gap-x-4 gap-y-1 text-xs md:max-w-none md:grid-cols-4 xl:grid-cols-7">
                                                        {(() => {
                                                            const utilization = sp.percentage_utilization;
                                                            const unitPrice = fmtUsd(num(sp.effective_unit_price ?? sp.unit_price));
                                                            const fields: [string, string | null | undefined, (value: number) => string, string?][] =
                                                                sp.split_percentage != null ? [
                                                                    ["Percentage Target Qty", utilization?.target_quantity, fmtQty],
                                                                    ["Percentage Target CIF", utilization?.target_cif, fmtUsd],
                                                                    ["Utilized Qty", utilization?.utilized_quantity, fmtQty, "text-emerald-800 dark:text-emerald-400"],
                                                                    ["Utilized CIF", utilization?.utilized_cif, fmtUsd, "text-emerald-800 dark:text-emerald-400"],
                                                                    ["Remaining Qty", utilization?.remaining_quantity, fmtQty],
                                                                    ["Remaining CIF", utilization?.remaining_cif, fmtUsd],
                                                                ] : [
                                                                    ["Remaining Qty", sp.remaining_entitlement_qty, fmtQty],
                                                                    ["Remaining CIF", sp.effective_planned_cif, fmtUsd],
                                                                ];
                                                            return <>
                                                                {fields.map(([label, value, format, tone]) => {
                                                                    const numeric = num(value);
                                                                    const negative = numeric < 0;
                                                                    const formatted = negative ? `(${format(Math.abs(numeric))})` : format(numeric);
                                                                    const unavailable = sp.split_percentage != null ? (utilization?.issue ? "Attribution required" : "Unavailable") : "Calculation contract error";
                                                                    return (
                                                                        <div key={label}>
                                                                            <dt className="text-muted-foreground">{label}</dt>
                                                                            <dd className={cn("font-medium tabular-nums", tone, negative && "text-destructive")}>
                                                                                {value == null ? (utilization?.boe_diagnostics ? (
                                                                                <a href={`#boe-unresolved-${sp.key}`} className="text-amber-700 underline" title={`Show the ${utilization.boe_diagnostics.count} unresolved BOE debit row(s)`}
                                                                                    onClick={(e) => { e.preventDefault(); const el = document.getElementById(`boe-unresolved-${sp.key}`) as HTMLDetailsElement | null; if (el) { el.open = true; el.scrollIntoView({ block: "nearest" }); } }}>
                                                                                    {unavailable}
                                                                                </a>
                                                                            ) : unavailable) : formatted}
                                                                            </dd>
                                                                        </div>
                                                                    );
                                                                })}
                                                                <div><dt className="text-muted-foreground">Unit Price</dt><dd className="font-medium tabular-nums">{unitPrice}</dd></div>
                                                                {sp.requested_unit_price != null && <>
                                                                    <div><dt className="text-muted-foreground">Planned Qty</dt><dd>{fmtQty(num(sp.manual_effective_quantity))}</dd></div>
                                                                    <div><dt className="text-muted-foreground">Planned CIF</dt><dd>{fmtUsd(num(sp.effective_planned_cif))}</dd></div>
                                                                    {num(sp.effective_unit_price) < num(sp.requested_unit_price) && (
                                                                        <div><dt className="text-muted-foreground">Requested Price</dt><dd>{fmtUsd(num(sp.requested_unit_price))} · Adjusted</dd></div>
                                                                    )}
                                                                </>}
                                                            </>;
                                                        })()}
                                                    </dl>
                                                </td>
                                            </tr>
                                        ))}

                                        {isEditing && (
                                            <tr key={`${g.id}-editor`} className="border-b border-primary/20 bg-primary/[0.02]">
                                                <td colSpan={10} className="p-0">
                                                    <InlineEditor
                                                        group={g}
                                                        previewPrices={previewPrices}
                                                        remainingCif={currentPreview?.result?.remaining_cif}
                                                        priceError={currentPreview?.error ?? ""}
                                                        saving={isSaving}
                                                        onChange={(key, field, value) => changeSplit(g.id, key, field, value)}
                                                        onAddSplit={() => addSplit(g.id)}
                                                        onRemoveSplit={(key) => removeSplit(g.id, key)}
                                                        onSave={() => saveGroup(g.id)}
                                                        onCancel={cancelEditor}
                                                    />
                                                </td>
                                            </tr>
                                        )}
                                    </Fragment>
                                );
                            })}

                            {/* Totals follow the semantic planning-position columns. */}
                            {anyPlanExists && (
                                <tr className="border-t-2 border-border bg-muted/40 font-semibold text-sm">
                                    <td className="px-4 py-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">Totals</td>
                                    <td />
                                    <td />
                                    <td />
                                    <td className="px-4 py-2 text-right tabular-nums">{fmtQty(groups.reduce((sum, g) => sum + (g.total_qty ?? g.total_quantity), 0))}</td>
                                    <td className="px-4 py-2 text-right tabular-nums">{fmtQty(groups.reduce((sum, g) => sum + (g.total_utilized_qty ?? g.splits.reduce((used, split) => used + num(split.effective_used_quantity), 0)), 0))}</td>
                                    <td className="px-4 py-2 text-right tabular-nums">{fmtQty(totals.totalAvail)}</td>
                                    <td className="px-4 py-2 text-right tabular-nums">{fmtQty(totals.effectivePlanned)}</td>
                                    <td className="px-4 py-2 text-right tabular-nums">{fmtQty(groups.reduce((sum, g) => sum + (g.balance_qty ?? 0), 0))}</td>
                                    <td />{/* Unit Price — rate, not summed */}
                                    <td className="px-4 py-2 text-right tabular-nums text-primary">{fmtUsd(totals.effectiveCif)}</td>
                                    <td />
                                </tr>
                            )}
                        </tbody>
                    </table>
                </div>

                {/* Empty state */}
                {groups.length === 0 && (
                    <div className="flex flex-col items-center py-12 text-center">
                        <div className="mb-3 flex size-12 items-center justify-center rounded-full bg-muted">
                            <BookOpen className="size-6 text-muted-foreground/50" />
                        </div>
                        <div className="text-sm font-medium text-muted-foreground">No import items found</div>
                        <div className="mt-1 text-xs text-muted-foreground/70">This license has no import items to plan.</div>
                    </div>
                )}
            </div>
        </div>
    );
}
