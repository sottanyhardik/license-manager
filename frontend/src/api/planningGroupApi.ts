import api from "./axios";
import type { ApiId, ApiParams } from "@/types/api/common";

export type PlanningGroupItem = {
    id: number;
    canonical_item?: number;
    canonical_item_name: string;
    priority: number;
    rate_mode: string;
    rate?: string | null;
    min_rate?: string | null;
    max_rate?: string | null;
    split_percentage?: string | null;
};

export type PlanningGroup = {
    id: number;
    name: string;
    description?: string;
    planning_mode: string;
    priority: number;
    owner_approved: boolean;
    is_active: boolean;
    items: PlanningGroupItem[];
};

export type PlanningGroupAllocation = {
    key: string;
    canonical_item_name: string;
    sion_norm: string;
    quantity: string;
    cif: string;
    rate: string;
    status: string;
    reason: string;
    provenance: {
        direct_sale_source_status?: "VERIFIED_ZERO" | "VERIFIED_SOURCE_ROWS" | "INCOMPLETE" | string;
        warnings?: string[];
        source_transaction_refs?: Record<string, number[]>;
        [key: string]: unknown;
    };
};

export type PlanningGroupPreview = {
    planning_group: number;
    planning_mode: string;
    utilized_quantity: string;
    utilized_cif: string;
    remaining_quantity: string;
    remaining_cif: string;
    is_feasible: boolean;
    residual_explanation: string;
    input_fingerprint: string;
    allocations: PlanningGroupAllocation[];
};

export type PlanningGroupConfirmation = {
    planning_group?: number;
    idempotency_key?: string;
    plan_lines: unknown[];
    [key: string]: unknown;
};

function rows<T>(payload: T[] | { results?: T[] }): T[] {
    return Array.isArray(payload) ? payload : payload.results ?? [];
}

export async function fetchPlanningGroups(params: ApiParams = {}): Promise<PlanningGroup[]> {
    const response = await api.get("planning-groups/", { params });
    return rows<PlanningGroup>(response.data);
}

export async function previewPlanningGroup(
    groupId: ApiId,
    totalQuantity: string,
    totalCif: string,
): Promise<PlanningGroupPreview> {
    const response = await api.post(`planning-groups/${groupId}/preview/`, {
        total_quantity: totalQuantity,
        total_cif: totalCif,
    });
    return response.data;
}

export async function confirmPlanningGroup(
    groupId: ApiId,
    totalQuantity: string,
    totalCif: string,
    previewFingerprint: string,
): Promise<PlanningGroupConfirmation> {
    const response = await api.post(`planning-groups/${groupId}/confirm/`, {
        total_quantity: totalQuantity,
        total_cif: totalCif,
        preview_fingerprint: previewFingerprint,
        idempotency_key: `ui:${groupId}:${previewFingerprint}`,
    });
    return response.data;
}
