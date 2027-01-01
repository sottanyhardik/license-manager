import api from "@/api/axios";

// Read-only licence plan endpoints. Decimals are strings (3dp quantity, 2dp cif); never parse for maths.
export type MappingStatus = "MAPPED" | "NOT_VERIFIED" | "MULTI_MATCH" | "UNMAPPED";
export type MappingInfo = { status: MappingStatus; items: { id: number; name: string }[]; reason: string };
export type LicenseRef = { id: number; license_number: string };

export type MappingReviewRow = MappingInfo & {
    import_item_id: number; serial_number: number | null; hs_code: string; description: string;
};
export type MappingReview = { license: LicenseRef; counts: Record<MappingStatus, number>; import_items: MappingReviewRow[] };

export type PlanLine = { target_item: string; quantity: string; cif: string };
export type PlanOverview = {
    license: LicenseRef; warnings: string[];
    sions: {
        norm: string; engine_vs_saved: "SAME" | "DIFFERENT" | "NOT_SAVED"; engine_error: string | null;
        export_items: { id: number; description: string; cif_fc: string }[];
        rules: { rule_id: number; name: string; priority: number; strategy: string;
            outcome: "MATCHED" | "SHADOWED" | "NO_MATCH"; shadowed_by: number | null }[];
        import_items: {
            id: number; hs_code: string; description: string; quantity: string; available_quantity: string;
            mapping: MappingInfo;
            engine_plan: (PlanLine & { rule_id: number | null })[];
            saved_plan: (PlanLine & { plan_id: number; stage: string; allotted_quantity: string; remaining_quantity: string })[];
        }[];
    }[];
};

export type PlanGroupBy = "licence" | "export_item" | "import_item" | "rule";
export type PlanViewsParams = {
    group_by?: PlanGroupBy; norm?: string; license_number?: string; rule_id?: number; item_name?: string; hs_code?: string;
};
export type PlanViews = {
    group_by: PlanGroupBy | null; stage: string;
    summary: { lines: number; planned_quantity: string; planned_cif_fc: string; allotted_quantity: string; remaining_quantity: string };
    results: Record<string, unknown>[];
};

export const getMappingReview = (licenseId: number) =>
    api.get<MappingReview>(`licenses/${licenseId}/mapping-review/`).then((r) => r.data);

export const getPlanOverview = (licenseId: number) =>
    api.get<PlanOverview>(`licenses/${licenseId}/plan-overview/`).then((r) => r.data);

export const getPlanViews = (params: PlanViewsParams = {}) =>
    api.get<PlanViews>("license-item-plans/views/", { params }).then((r) => r.data);

export type DatasetRow = {
    license_id: number; license_number: string; sion: string; rule_id: number | null; rule_name: string | null;
    rule_priority: number | null; rule_outcome: string | null; export_items: number[];
    import_item_id: number; import_item: string; import_hsn: string; mapping_status: MappingStatus | null;
    target_item: string; plan_id: number | null; plan_status: "PLANNED" | "NOT_SAVED";
    eligible_quantity: string; eligible_cif: string; planned_quantity: string; planned_cif: string;
    allotted_quantity: string; remaining_quantity: string;
};
export type ImportItemDataset = {
    license: LicenseRef; warnings: string[]; count: number; rows: DatasetRow[];
    totals: { eligible_quantity: string; planned_quantity: string; allotted_quantity: string; remaining_quantity: string; planned_cif: string };
};

export const getImportItemDataset = (licenseId: number) =>
    api.get<ImportItemDataset>(`licenses/${licenseId}/import-item-dataset/`).then((r) => r.data);
