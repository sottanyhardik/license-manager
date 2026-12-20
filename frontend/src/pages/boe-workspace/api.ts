import api from "@/api/axios";
import type { BoeDetail, WorkspaceList, WorkspaceParams } from "./types";

/** Drop empty values so the same filters always produce the same key + URL. */
export function normalizeParams(p: WorkspaceParams): Record<string, string | number> {
    const out: Record<string, string | number> = {};
    (Object.keys(p) as (keyof WorkspaceParams)[]).forEach((k) => {
        const v = p[k];
        if (v !== "" && v !== undefined && v !== null) out[k] = v;
    });
    return out;
}

export async function fetchWorkspaceList(params: Record<string, string | number>, signal?: AbortSignal): Promise<WorkspaceList> {
    const { data } = await api.get("bill-of-entries/workspace/", { params, signal });
    return data as WorkspaceList;
}

export async function fetchBoeDetail(id: number, signal?: AbortSignal): Promise<BoeDetail> {
    const { data } = await api.get(`bill-of-entries/${id}/workspace-detail/`, { signal });
    return data as BoeDetail;
}

export const updateInvoiceNo = (id: number, invoice_no: string) =>
    api.post(`bill-of-entries/${id}/update-invoice-no/`, { invoice_no });
export const resolveDispute = (id: number) => api.post(`bill-of-entries/${id}/resolve-dispute/`);
export const updateProductName = (id: number) => api.post(`bill-of-entries/${id}/update-product-name/`);

/** Existing export action accepts `_export`, `search`, bill_of_entry_date_from/to (BOEFilterSet). */
export function exportUrl(p: WorkspaceParams, format: "pdf" | "xlsx"): string {
    const q = new URLSearchParams({ _export: format });
    if (p.search) q.set("search", p.search);
    if (p.date_from) q.set("bill_of_entry_date_from", p.date_from);
    if (p.date_to) q.set("bill_of_entry_date_to", p.date_to);
    return `/api/bill-of-entries/export/?${q.toString()}`;
}
