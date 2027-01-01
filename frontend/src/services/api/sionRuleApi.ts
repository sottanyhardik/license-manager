import api from "@/api/axios";

// Decimals are strings end to end (3dp quantity, 2dp cif); never parse them to float for maths.
export type SionRuleKind = "planning" | "pivot";
export type SionSplitRow = { import_item_id: number; item_name: string; percentage: string; unit_price: string | null };
export type SionRule = {
    kind: SionRuleKind; id: number; norm: string; name: string; priority: number; is_active: boolean;
    strategy: string | null; category: string | null; version: number | null;
    condition: unknown; split_rows: SionSplitRow[];
};
export type SionRuleList = { count: number; results: SionRule[] };

export type SionExplainRequest = { norm: string; hs_code?: string; description?: string; quantity?: string | null; cif?: string | null };
export type SionExplainResult = {
    planning: { rule_id: number; name: string; priority: number; strategy: string; matched: boolean }[];
    pivot: { category: string | null; rule_id: number | null; stage?: number; outcome: string } | null;
    split_preview: { item: string; percentage: string; quantity: string | null; cif: string | null }[];
};

const BASE = "sion-rules/";

export const listRules = (params: { norm?: string; kind?: SionRuleKind[]; active?: boolean } = {}) =>
    api.get<SionRuleList>(BASE, {
        // axios would send kind[]=...; the API wants repeated kind=...
        params: { norm: params.norm || undefined, kind: params.kind, active: params.active },
        paramsSerializer: { indexes: null },
    }).then((r) => r.data);

export const explainLine = (body: SionExplainRequest) =>
    api.post<SionExplainResult>(`${BASE}explain/`, body).then((r) => r.data);
