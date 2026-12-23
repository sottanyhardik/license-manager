import api from "@/api/axios";

export type RuleCondition = {
    field: "HSN" | "HSN_DIGITS" | "PRODUCT_DESCRIPTION" | "ITEM_KEY" | string;
    comparator?: string;
    operator?: string;
    value: string;
};
export type RuleGroup = { operator: "AND" | "OR"; conditions: Array<RuleCondition | RuleGroup> };

export type PlanningStrategy = "STANDARD" | "SPLIT_BY_UNIT_VALUE" | "SPLIT_BY_PERCENT";
export type SplitAllocationBucket = { code: string; min_price: string; max_price: string; reference_price: string };
export type SplitAllocationConfig = { algorithm: "SPLIT_BY_UNIT_VALUE"; basis: "BALANCE_CIF_PER_QUANTITY"; buckets: SplitAllocationBucket[] };
export type RuleAllocationStrategy = {
    strategy?: PlanningStrategy;
    import_item?: number | null;
    group_members?: number[];
    group_member_names?: string[];
    /** {member id: match tree}: the member is linked only when the import line matches it (empty = always). */
    group_member_conditions?: Record<string, RuleGroup>;
    /** The main item's own Link rule (null/absent = always linked). */
    group_parent_condition?: RuleGroup | null;
    unit_value_rows?: UnitValueRow[];
    percentage_rows?: PercentageRow[];
    config?: SplitAllocationConfig | Record<string, unknown>;
};

export type UnitValueRow = {
    id?: number;
    import_item: number;
    item_name?: string;
    min_unit_price: string;
    max_unit_price: string;
    preferred_unit_price: string;
    cif_restriction_percentage?: string | null;
    priority?: number;
};

export type PercentageRow = {
    id?: number;
    import_item: number;
    percentage: string;
    unit_price: string;
    max_quantity?: string | null;
    cif_restriction_percentage?: string | null;
    priority?: number;
    /** Extra items pooled with `import_item` (norm-scoped group); names are read-only echoes. */
    group_members?: number[];
    group_member_names?: string[];
    /** {member id: match tree}: the member is linked only when the import line matches it (empty = always). */
    group_member_conditions?: Record<string, RuleGroup>;
    group_parent_condition?: RuleGroup | null;
};

export type SionPlanningRule = {
    id?: number;
    sion: number;
    name: string;
    expression: RuleGroup;
    max_unit_price: string;
    unit: string;
    priority: number;
    is_active: boolean;
    execution_output?: string;
    strategy?: PlanningStrategy;
    import_item?: number | null;
    group_members?: number[];
    group_member_names?: string[];
    /** {member id: match tree}: the member is linked only when the import line matches it (empty = always). */
    group_member_conditions?: Record<string, RuleGroup>;
    group_parent_condition?: RuleGroup | null;
    standard_item_name?: string | null;
    unit_value_rows?: UnitValueRow[];
    percentage_rows?: PercentageRow[];
    percentage_constraint?: string | number | null;
    rule_type?: string;
    cif_restriction_percentage?: string | number | null;
    output_item?: number | null;
    stable_key?: string | null;
    modified_on?: string;
    modified_by_username?: string;
};

export function safeRuleExpression(value: unknown): RuleGroup {
    if (!value || typeof value !== "object") return { operator: "AND", conditions: [] };
    const node = value as Record<string, unknown>;
    const rawChildren = Array.isArray(node.conditions) ? node.conditions : Array.isArray(node.args) ? node.args : null;
    if (rawChildren) {
        const operator = String(node.operator ?? "AND").toUpperCase() === "OR" ? "OR" : "AND";
        return { operator, conditions: rawChildren.filter((child) => child && typeof child === "object").map((child) => {
            const candidate = child as Record<string, unknown>;
            return Array.isArray(candidate.conditions) || Array.isArray(candidate.args) ? safeRuleExpression(candidate) : candidate as RuleCondition;
        }) };
    }
    return node.field ? { operator: "AND", conditions: [node as RuleCondition] } : { operator: "AND", conditions: [] };
}

function normalizeRule(rule: SionPlanningRule): SionPlanningRule {
    return { ...rule, expression: safeRuleExpression(rule.expression) };
}

export async function fetchSionPlanningRules(sion: number): Promise<SionPlanningRule[]> {
    const { data } = await api.get("sion-planning-rules/", { params: { sion, is_active: true } });
    return (data?.results ?? data ?? []).map(normalizeRule);
}
export type SionItemGroup = { import_item: number; name: string; members: { id: number; name: string }[] };
export async function fetchSionItemGroups(sion: number): Promise<SionItemGroup[]> {
    return (await api.get("sion-planning-rules/item-groups/", { params: { sion } })).data;
}
export async function createSionPlanningRule(payload: SionPlanningRule): Promise<SionPlanningRule> {
    return (await api.post("sion-planning-rules/", payload)).data;
}
export async function updateSionPlanningRule(id: number, payload: Partial<SionPlanningRule>): Promise<SionPlanningRule> {
    return (await api.patch(`sion-planning-rules/${id}/`, payload)).data;
}
/** Saves one group member's Link rule alone (null = always add); the member must already be saved on the rule. */
export async function saveMemberLinkRule(sion: number, parent: number, product: number, expression: RuleGroup | null): Promise<void> {
    await api.post("sion-planning-rules/member-link-rule/", { sion, parent, product, expression });
}
export async function deleteSionPlanningRule(id: number): Promise<void> {
    await api.delete(`sion-planning-rules/${id}/`);
}
export type ImportItemOption = { id: number; name: string; unit?: string; sionCode?: string };
export type ImportItemPage = { items: ImportItemOption[]; nextPage: number | null };

function normalizeImportItems(data: unknown): ImportItemPage {
    const payload = data as { results?: unknown[]; next?: string | null } | unknown[] | null;
    const rows = Array.isArray(payload) ? payload : Array.isArray(payload?.results) ? payload.results : [];
    const items = rows.flatMap((raw) => {
        if (!raw || typeof raw !== "object") return [];
        const item = raw as Record<string, unknown>;
        const id = Number(item.id);
        const name = typeof item.name === "string" ? item.name : "";
        if (!Number.isInteger(id) || !name) return [];
        return [{ id, name, unit: typeof item.unit === "string" ? item.unit : undefined,
            sionCode: typeof item.sion_code === "string" ? item.sion_code : undefined }];
    });
    const next = !Array.isArray(payload) && payload?.next ? new URL(payload.next, window.location.origin).searchParams.get("page") : null;
    return { items, nextPage: next ? Number(next) : null };
}

export async function searchSionImportItems(sionId: number, search = "", page = 1): Promise<ImportItemPage> {
    const { data } = await api.get("sion-planning-rules/import-items/", { params: { sion_id: sionId, search, page } });
    return normalizeImportItems(data);
}

export async function fetchSionImportItem(sionId: number, itemId: number): Promise<ImportItemOption | null> {
    const { data } = await api.get("sion-planning-rules/import-items/", { params: { sion_id: sionId, item_id: itemId } });
    return normalizeImportItems(data).items[0] ?? null;
}
/** @deprecated Retained for older planning surfaces during their migration. */
export async function fetchRuleAllocationStrategy(id: number): Promise<RuleAllocationStrategy> {
    return (await api.get(`sion-planning-rules/${id}/allocation-strategy/`)).data;
}
/** @deprecated Retained for older planning surfaces during their migration. */
export async function updateRuleAllocationStrategy(id: number, payload: RuleAllocationStrategy): Promise<RuleAllocationStrategy> {
    return (await api.patch(`sion-planning-rules/${id}/allocation-strategy/`, payload)).data;
}
export type SionPlanningMode = "NEW" | "ALL";
export type SionPlanningChangeStatus = "NEW" | "CHANGE" | "NO_CHANGE" | "SHORTAGE" | "SKIPPED";
export type SionPlanningPreviewItem = {
    id?: number; item_id?: number; import_item_id?: number; rule_id?: number; rule_uid?: string; rule_name?: string; rule_priority?: number;
    item_name?: string; description?: string; product_description?: string; hsn?: string; hsn_code?: string; unit?: string;
    current_unit_price?: string; unit_price?: string; max_unit_price?: string; price_status?: string;
    available_qty?: string; available_quantity?: string; existing_planned_qty?: string; current_planned_quantity?: string;
    proposed_planned_qty?: string; proposed_planned_quantity?: string; quantity_change?: string; shortage_qty?: string; status?: string;
    allocation?: SplitAllocationPreview;
};
export type SplitAllocationPreviewLine = { bucket: string; quantity: string; unit_price: string; cif: string };
export type SplitAllocationPreview = {
    strategy: "SPLIT_BY_UNIT_VALUE"; status: string; total_quantity: string; balance_cif: string;
    effective_unit_price?: string; quantity_remaining: string; cif_remaining: string; reason?: string;
    lines: SplitAllocationPreviewLine[];
};
export type SionPlanningPreviewLicense = {
    license_id: number; license_number: string; license_type?: string; sion?: string;
    matched_item_count: number; matched_rule_count: number; matched_rule_priorities?: number[];
    existing_plan?: Record<string, unknown> | null; proposed_plan?: Record<string, unknown> | null;
    existing_plan_summary?: string; proposed_plan_summary?: string;
    change_status: SionPlanningChangeStatus; has_shortage: boolean; shortage_qty?: string;
    status?: string; items: SionPlanningPreviewItem[];
};
export type SionPlanningPreview = {
    sion?: string; sion_code?: string; mode?: SionPlanningMode; rules_processed?: number | unknown[]; rules_executed?: unknown[];
    total_results?: { sions_executed?: number; total_lines_written?: number }; total_lines_written?: number;
    summary?: { licenses_matched?: number; licenses_new?: number; licenses_changed?: number; licenses_unchanged?: number; licenses_shortage?: number; licenses_skipped?: number; rules_processed?: number };
    licenses?: SionPlanningPreviewLicense[]; conflicts?: unknown[];
    diagnostics?: { skip_reasons?: Array<{ item_key: string; reason: string }> };
};

function planningPayload(sionId: number, mode: SionPlanningMode, licenseIds?: number[]) {
    return licenseIds?.length ? { sion_id: sionId, mode, license_ids: licenseIds } : { sion_id: sionId, mode };
}

export async function testSionPlanningRule(id: number, licenseIds?: number[]) {
    const payload = licenseIds?.length ? { license_ids: licenseIds } : {};
    return (await api.post(`sion-planning-rules/${id}/test/`, payload)).data;
}
export type GlobalPlanOperation = "PLAN_ALL" | "PLAN_ACTIVE";
export type GlobalPlanJob = {
    job_id: number; job_uid: string; operation: GlobalPlanOperation;
    status: "pending" | "running" | "succeeded" | "completed_with_errors" | "failed" | "interrupted";
    total: number; processed: number; successful: number; zero_balance: number; skipped: number; failed: number; pending: number;
    progress_percent: number; requested_by: string; started_at: string | null; created_on: string; completed_at: string | null;
    is_active: boolean; error_summary: Array<{ license_number?: string; reason?: string; error?: string }>;
    /** Database-derived outcome, present once the job has finished. */
    criteria?: { sion?: string | null; phase?: "MAPPING" | "MAPPING_VERIFICATION" | "PLANNING" | "DONE"; mapping_completed_at?: string; mapping_progress?: { done: number; total: number }; verification?: GlobalPlanVerification; mapping?: Partial<Record<"evaluated" | "matched" | "mapped" | "overridden" | "already_mapped" | "manual_kept" | "errors" | "conflicts" | "unmatched" | "multi_target" | "licences_mapped" | "mappings_checked" | "mappings_persisted" | "mapping_failed_licences", number>> };
};
export type GlobalPlanVerification = {
    licences_with_saved_plan: number; saved_plan_lines: number; licences_no_plan_lines: number; persistence_failures: number;
};
/** Queue a global run over every licence (all SION norms); progress comes from `fetchGlobalPlanStatus`. */
export async function startGlobalPlan(operation: GlobalPlanOperation, sionId?: number | null): Promise<GlobalPlanJob & { message: string }> {
    return (await api.post(operation === "PLAN_ALL" ? "sion-planning-rules/plan-all/" : "sion-planning-rules/plan-active/", sionId ? { sion_id: sionId } : {})).data;
}
export async function fetchGlobalPlanStatus(jobId?: number): Promise<GlobalPlanJob | null> {
    return (await api.get("sion-planning-rules/global-plan-status/", { params: jobId ? { job_id: jobId } : {} })).data.job;
}
export async function previewSavedSionRules(sionId: number, mode: SionPlanningMode = "NEW", licenseIds?: number[]): Promise<SionPlanningPreview> {
    return (await api.post("sion-planning-rules/preview-sion/", planningPayload(sionId, mode, licenseIds))).data;
}

/** Exact URL-scoped planning contract.  Values are calculated only on the server. */
export type ScopedPlanPreview = { licence_number: string; licence_id: number; SION: string; lines: any[]; unresolved_rows: any[]; save_allowed: boolean; preview_version: string; grand_totals: Record<string, string>; balance_cif?: string };
export async function previewScopedSionPlan(license_number: string, sion: string): Promise<ScopedPlanPreview> {
    return (await api.post("sion-planning-rules/preview-scoped/", { license_number, sion })).data;
}
export async function saveScopedSionPlan(license_number: string, sion: string, preview_version: string): Promise<ScopedPlanPreview> {
    return (await api.post("sion-planning-rules/save-scoped/", { license_number, sion, preview_version })).data;
}
export async function reorderSionPlanningRules(sionId: number, ruleOrder: number[]): Promise<SionPlanningRule[]> {
    return (await api.post("sion-planning-rules/reorder/", { sion_id: sionId, rule_order: ruleOrder })).data;
}
export async function planLicense(licenseId: number, mode: SionPlanningMode = "NEW"): Promise<SionPlanningPreview> {
    return (await api.post("sion-planning-rules/plan-license/", { license_id: licenseId, mode })).data;
}

/** Result of the synchronous canonical Auto Plan action. */
export type AutoPlanResponse = {
    license_id: number;
    license_number: string;
    planning_state: "CURRENT";
    message: string;
    result: { write_results?: number; sion_ids?: number[] };
};

/**
 * Execute a forced canonical Auto Plan for one licence.  This is deliberately
 * the only browser entry point: the server remains authoritative and resolves
 * only after its transaction has committed.
 */
export async function autoPlanLicense(licenseId: number): Promise<AutoPlanResponse> {
    try {
        const response = await api.post<AutoPlanResponse>(`licenses/${licenseId}/auto-plan/`, { force: true });
        return response.data;
    } catch (error) {
        console.error('[autoPlanLicense] Error:', error);
        throw error;
    }
}

// ── /planning SION workspace (read-only configuration views) ────────────────
export type SionNormSummary = {
    id: number; norm_class: string; description?: string | null; is_active: boolean;
    active_rule_count: number; split_rule_count: number; last_updated: string | null;
    profile_action_count: number;
    registry_rule_count: number; registry_action_count: number; registry_split_count: number; profile_split_count?: number;
    has_entitlement_profile: boolean;
};
export type PlanningActionConfig = { stable_key: string; priority: number; action_type: string; config: Record<string, unknown>; is_active?: boolean };
export type RegistryRule = { stable_key: string; name: string; priority: number; expression: RuleGroup | RuleCondition; max_unit_price: string; unit: string; output_key: string };
export type RegistryMapping = { stable_key: string; priority: number; source_key: string; output_name: string; rate: string; conversion_factor: string; unit: string };
export type EntitlementProduct = { name: string; entitlement: string; aliases: string[] };
export type EntitlementGroupConfig = { key: string; label: string; entitlement_items: string[]; source_rule: string | null; split_action: string | null; products: EntitlementProduct[] };
export type EntitlementConfig = { item: string; label?: string; split_target?: string; valuation?: string; sequence?: number };
export type PlanningProfileRow = {
    id: number; stable_key: string; strategy_type: string; is_active: boolean; modified_on: string | null;
    actions: PlanningActionConfig[];
    output_mappings: { stable_key: string; source_rule_id: number | null; source_rule_name: string | null; output_item: string | null; rate: string | null; unit: string; priority: number; is_active: boolean }[];
};
export type SionAuditEvent = { id: number; timestamp: string | null; username: string | null; event: string; rule_id: number | null };
export type SionNormConfiguration = {
    sion: { id: number; norm_class: string; description?: string | null; is_active: boolean };
    profiles: PlanningProfileRow[];
    registry: { source: string; rules: RegistryRule[]; actions: PlanningActionConfig[]; mappings: RegistryMapping[] } | null;
    entitlement_profile: { source: string; groups: EntitlementGroupConfig[]; entitlements: EntitlementConfig[] } | null;
    audit: SionAuditEvent[];
};
export async function fetchSionNormSummaries(): Promise<SionNormSummary[]> {
    const { data } = await api.get("sion-planning-rules/norm-summary/");
    return Array.isArray(data) ? data : [];
}
export async function fetchSionNormConfiguration(sion: number): Promise<SionNormConfiguration> {
    return (await api.get("sion-planning-rules/norm-configuration/", { params: { sion } })).data;
}

/** Read-only licence reconciliation. All values are Decimal strings computed by the backend. */
export type LicenseReconciliation = {
    license_id: number;
    license_number: string;
    kpis: Record<"license_total_cif" | "actual_boe_cif" | "actual_allotment_cif" | "total_actual_used_cif" | "actual_balance_cif" | "new_planned_cif" | "total_accounted_cif" | "final_balance_cif" | "overdrawn_cif", string>;
    items: Array<{
        plan_id: number; item_name: string | null; import_item_id: number | null; serial_number: number | null;
        planned_quantity: string; remaining_quantity: string; unit_price: string; planned_cif_fc: string; remaining_cif_fc: string;
        actual_boe_quantity: string; actual_boe_cif: string; allotment_quantity: string; allotment_cif: string;
        rule_id: number | null; rule_name: string | null;
    }>;
    exceptions: Array<{ source: string; record_id: number; record_number: string | null; source_item_id: number | null; quantity: string; cif_fc: string; mapping_status: string }>;
};
export async function fetchLicenseReconciliation(licenseId: number): Promise<LicenseReconciliation> {
    return (await api.get("sion-planning-rules/license-reconciliation/", { params: { license_id: licenseId } })).data;
}

export type ItemPivotSnapshot = {
    generated_at: string; source: string; source_ref: string; license_count: number;
    report: { summary?: Record<string, string | number> };
};
/** Pivot stored when planning last finished; `null` when none exists yet (404). */
export async function fetchItemPivotSnapshot(sionNorm: string): Promise<ItemPivotSnapshot | null> {
    try {
        return (await api.get("item-pivot/snapshot/", { params: { sion_norm: sionNorm } })).data;
    } catch (error) {
        if ((error as { response?: { status?: number } }).response?.status === 404) return null;
        throw error;
    }
}
