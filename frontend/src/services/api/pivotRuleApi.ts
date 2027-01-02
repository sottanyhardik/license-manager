import api from "@/api/axios";

export type PivotLeaf = { op: string; value?: string[] };
export type PivotGroup = { operator: "AND" | "OR" | "NOT"; conditions: PivotNode[] };
export type PivotNode = PivotLeaf | PivotGroup;

export type PivotRule = {
    id: number;
    norm_scope: string;
    stage: number;
    priority: number;
    category: string;
    outcome: "CONFIRMED" | "AMBIGUOUS";
    resolution: "FIRST" | "UNIQUE";
    condition: PivotNode;
    key: string;
    reason: string;
    multi_signals: PivotNode[];
    sort_order: number;
    is_active: boolean;
};
export type PivotRuleInput = Omit<PivotRule, "id">;

export type PivotRuleMeta = {
    condition_ops: { op: string; label: string; hint: string }[];
    outcomes: { value: string; label: string }[];
    resolutions: { value: string; label: string }[];
    norm_scopes: string[];
    fingerprint: string;
};

export type PivotRuleTestResult = {
    category: string | null;
    scope: string | null;
    rule_key: string;
    status: "CONFIRMED" | "AMBIGUOUS" | "UNMATCHED";
    reason: string;
    multi_product: boolean;
};

const BASE = "pivot-category-rules/";

export const listPivotRules = () => api.get<PivotRule[]>(BASE).then((r) => r.data);
export const getPivotRuleMeta = () => api.get<PivotRuleMeta>(`${BASE}meta/`).then((r) => r.data);
export const createPivotRule = (rule: PivotRuleInput) => api.post<PivotRule>(BASE, rule).then((r) => r.data);
export const updatePivotRule = (id: number, patch: Partial<PivotRuleInput>) =>
    api.patch<PivotRule>(`${BASE}${id}/`, patch).then((r) => r.data);
export const deletePivotRule = (id: number) => api.delete(`${BASE}${id}/`);
export const testPivotRule = (line: { hs_code: string; description: string; norm: string }) =>
    api.post<PivotRuleTestResult>(`${BASE}test/`, line).then((r) => r.data);

export type PivotNormColumns = { id: number; norm_scope: string; position: number; categories: string[] };

const COLUMNS = "pivot-column-orders/";
export const listColumnOrders = () => api.get<PivotNormColumns[]>(COLUMNS).then((r) => r.data);
export const createColumnOrder = (row: Omit<PivotNormColumns, "id">) => api.post<PivotNormColumns>(COLUMNS, row).then((r) => r.data);
export const updateColumnOrder = (id: number, patch: Partial<Omit<PivotNormColumns, "id">>) =>
    api.patch<PivotNormColumns>(`${COLUMNS}${id}/`, patch).then((r) => r.data);
export const deleteColumnOrder = (id: number) => api.delete(`${COLUMNS}${id}/`);

/** Renumbers one scope+stage in the given order. 409 means the list changed under you. */
export const reorderPivotRules = (body: { norm_scope: string; stage: number; ids: number[] }) =>
    api.post<PivotRule[]>(`${BASE}reorder/`, body).then((r) => r.data);

export type PivotImpactMove = {
    from: string | null; to: string | null; lines: number; licences: number; licence_numbers: string[];
    examples: { hsn: string; description: string; norm: string; lines: number; licence_numbers: string[] }[];
};
export type PivotImpact = {
    scanned_lines: number; scanned_licences: number; moved_lines: number; moved_licences: number;
    truncated: boolean; moves: PivotImpactMove[];
};
export type PivotPreviewRequest =
    | { id?: number; rule: Partial<PivotRuleInput> }
    | { delete_id: number }
    | { reorder: { norm_scope: string; stage: number; ids: number[] } };

/** Which DFIAs would change pivot column if this change were saved. Writes nothing. */
export const previewPivotChange = (body: PivotPreviewRequest) =>
    api.post<PivotImpact>(`${BASE}preview/`, body).then((r) => r.data);

export type PivotColumnLayout = {
    changed: boolean; moved_columns: number; scanned_licences: number;
    norms: { norm: string; before: string[]; after: string[]; moved: string[] }[];
    norm_order_before: string[]; norm_order_after: string[];
};
export type PivotColumnPreviewRequest =
    | { id?: number; columns: Partial<Omit<PivotNormColumns, "id">> }
    | { positions: Record<number, number> };

/** How the pivot's columns would be laid out if this column-order change were saved. Writes nothing. */
export const previewColumnChange = (body: PivotColumnPreviewRequest) =>
    api.post<PivotColumnLayout>(`${COLUMNS}preview/`, body).then((r) => r.data);

export type EffectiveColumn = { name: string; source: "planning_rule" | "stored_column"; rule_id: number | null; rule_name: string | null };
/** One norm's pivot columns in display order, each with the planning rule that places it (or none). */
export const getEffectiveColumns = (norm: string) =>
    api.get<{ norm: string; columns: EffectiveColumn[] }>(`${COLUMNS}effective/`, { params: { norm } }).then((r) => r.data.columns);
