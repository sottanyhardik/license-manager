import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useCallback, useContext, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { AuthContext } from "@/context/AuthContext";
import { useDebounce } from "@/hooks/useDebounce";
import { fetchBoeDetail, fetchWorkspaceList, normalizeParams } from "./api";
import { ORDERING_KEYS, type WorkspaceParams } from "./types";

export const DEFAULT_ORDERING = "-bill_of_entry_date,-bill_of_entry_number";
const PAGE_SIZES = [25, 50, 100];

export const boeWorkspaceKeys = {
    all: ["boe-workspace"] as const,
    list: (p?: Record<string, string | number>) => (p ? (["boe-workspace", "list", p] as const) : (["boe-workspace", "list"] as const)),
    detail: (id: number) => ["boe-workspace", "detail", id] as const,
};

const TEXT_KEYS = ["search", "bill_of_entry_number", "invoice_no", "license_number", "date_from", "date_to", "reconciliation_status"] as const;

export function sanitizeOrdering(raw: string | null): string {
    if (!raw) return DEFAULT_ORDERING;
    const key = raw.replace(/^-/, "");
    return (ORDERING_KEYS as readonly string[]).includes(key) ? raw : DEFAULT_ORDERING;
}

export function useWorkspaceParams() {
    const [sp, setSp] = useSearchParams();
    const params: WorkspaceParams = useMemo(() => {
        const size = Number(sp.get("page_size"));
        const page = Number(sp.get("page"));
        return {
            page: Number.isInteger(page) && page > 0 ? page : 1,
            page_size: PAGE_SIZES.includes(size) ? size : 25,
            ordering: sanitizeOrdering(sp.get("ordering")),
            search: sp.get("search") ?? "",
            bill_of_entry_number: sp.get("bill_of_entry_number") ?? "",
            invoice_no: sp.get("invoice_no") ?? "",
            license_number: sp.get("license_number") ?? "",
            date_from: sp.get("date_from") ?? "",
            date_to: sp.get("date_to") ?? "",
            reconciliation_status: sp.get("reconciliation_status") ?? "",
        };
    }, [sp]);

    /** Patch URL state. Any non-page change resets to page 1. */
    const update = useCallback((patch: Partial<Record<keyof WorkspaceParams | "boe", string | number | null>>) => {
        setSp((prev) => {
            const next = new URLSearchParams(prev);
            Object.entries(patch).forEach(([k, v]) => {
                if (v === null || v === "" || v === undefined) next.delete(k);
                else next.set(k, String(v));
            });
            if (!("page" in patch) && !("boe" in patch)) next.delete("page");
            return next;
        }, { replace: true });
    }, [setSp]);

    const selectedId = Number(sp.get("boe")) || null;
    const setSelected = useCallback((id: number | null) => {
        setSp((prev) => {
            const next = new URLSearchParams(prev);
            if (id) next.set("boe", String(id)); else next.delete("boe");
            return next;
        });
    }, [setSp]);

    return { params, update, selectedId, setSelected };
}

/** Text filters are typed locally and pushed to the URL once, 350ms after the last keystroke. */
export function useDebouncedFilter(urlValue: string, commit: (v: string) => void) {
    const [local, setLocal] = useState(urlValue);
    const debounced = useDebounce(local, 350);
    useEffect(() => { setLocal(urlValue); }, [urlValue]);
    useEffect(() => { if (debounced !== urlValue) commit(debounced); }, [debounced]); // eslint-disable-line react-hooks/exhaustive-deps
    return [local, setLocal] as const;
}

export function useBoeList(params: WorkspaceParams) {
    const normalized = useMemo(() => normalizeParams(params), [params]);
    return useQuery({
        queryKey: boeWorkspaceKeys.list(normalized),
        queryFn: ({ signal }) => fetchWorkspaceList(normalized, signal),
        placeholderData: keepPreviousData,
        staleTime: 30_000,
        refetchOnWindowFocus: false,
    });
}

export function useBoeDetail(id: number | null) {
    return useQuery({
        queryKey: boeWorkspaceKeys.detail(id ?? 0),
        queryFn: ({ signal }) => fetchBoeDetail(id as number, signal),
        enabled: id !== null,
        staleTime: 30_000,
        refetchOnWindowFocus: false,
    });
}

export function useWorkspaceRoles() {
    const { hasRole, hasAnyRole, isSuperAdmin } = useContext(AuthContext) as unknown as {
        hasRole: (r: string) => boolean; hasAnyRole: (r: string[]) => boolean; isSuperAdmin?: () => boolean;
    };
    const su = typeof isSuperAdmin === "function" && isSuperAdmin();
    return {
        canManage: su || hasRole("BOE_MANAGER"),
        canEditInvoiceNo: su || hasAnyRole(["BOE_MANAGER", "ACCOUNT_ACCESS"]),
        canTransfer: su || hasAnyRole(["BOE_MANAGER", "BOE_VIEWER", "TL_GENERATE"]),
        canReconcile: su || hasAnyRole(["BOE_MANAGER", "TRADE_MANAGER", "ACCOUNT_ACCESS"]),
    };
}
