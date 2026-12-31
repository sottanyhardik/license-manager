/** Shapes used by the Allocate screen (API payloads and display groups). */

export interface PlanningOption {
    planning_target_item_id: number | null;
    item_name: string;
    remaining_quantity?: string;
    remaining_cif_fc?: string;
    [key: string]: any;
}
export type SearchMode = "PLAN" | "ACTUAL";
export type AllocationBasis = "PLAN" | "ACTUAL";
export type DebitBasis = SearchMode;

export interface AllocationInitialization {
    default_search_mode: SearchMode;
    default_allocation_basis: AllocationBasis;
    default_item: { id: number; name: string } | null;
    planning_target_item: { id: number; name: string } | null;
    sion: string | null;
    has_active_plan: boolean;
    plan_status: string;
    plan_message: string | null;
    reason_code?: string | null;
    message?: string | null;
}

export interface AvailableItem {
    id: number | string;
    license_id?: number;
    license?: number;
    cif_mode?: "INDIVIDUAL" | "LICENCE";
    license_number: string;
    serial_number: string | number;
    condition_type?: string;
    hs_code_label?: string;
    notification_number?: string;
    license_expiry_date?: string;
    description: string;
    exporter_name?: string;
    items_detail?: Array<{ id?: number; name: string }>;
    available_quantity: string;
    balance_cif_fc: string;
    // Utilization-plan status for this item's product group (always present;
    // the numeric fields are only set when has_plan is true). Original = the
    // Plan tab / auto-plan cap (immutable from allotment code). Used = live
    // sum of existing allotments for the group. Remaining = Original − Used
    // — recomputed on every fetch, so it reflects allotment create/delete/edit
    // automatically with no client-side bookkeeping.
    has_plan?: boolean;
    original_planned_quantity?: string;
    used_planned_quantity?: string;
    remaining_planned_quantity?: string;
    original_planned_cif_fc?: string;
    used_planned_cif_fc?: string;
    remaining_planned_cif_fc?: string;
    has_active_plan?: boolean;
    remaining_planned_qty?: string;
    remaining_planned_cif?: string;
    display_plan_qty?: string;
    display_plan_cif?: string;
    max_allotment_qty?: string;
    max_allotment_cif?: string;
    can_create_allotment?: boolean;
    reason_code?: string | null;
    message?: string | null;
    actual_position?: { available_qty: string; balance_cif: string };
    plan_position?: { exists: boolean; is_active: boolean; status: string; remaining_qty: string; remaining_cif: string };
    allotment_requirement?: { remaining_qty: string; remaining_cif: string };
    basis_options?: Record<"actual" | "plan", {
        enabled: boolean;
        max_qty: string;
        max_cif: string;
        allocation_limit?: { paired_max_qty: string; paired_max_cif: string; limiting_factor: string; can_allocate: boolean };
        reason_code?: string | null;
        message?: string | null;
    }>;
    // Plan mode (Debit Based On = Plan) only — one row per LicenseItemPlan
    // line. `id` is the plan line's own id (unique per split row); the real
    // underlying import item is `import_item_id` — the Confirm-allot payload
    // must submit that, never the plan line's id. `available_quantity`/
    // `balance_cif_fc` above are ALIASED to this row's own planned amount in
    // Plan mode (see backend `_available_licenses_plan_mode`), so this
    // interface's existing fields already cover display; these two are only
    // needed for submission + the new "Planned Item Name" column.
    import_item_id?: number;
    planning_target_item_id?: number | null;
    planned_item_name?: string;
    // Item-specific planning splits (DWP, SWP, PKO, etc.)
    // Only present when the item has planning relationships
    planning_options?: PlanningOption[];
}


export type AllottedDetailGroup = Record<string, any> & {
    allocationIds: Array<string | number>;
    allocationCount: number;
};

