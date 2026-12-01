import { ruleRequestError } from "./ruleRequestError";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import api from "@/api/axios";
import { buildItemReportProductsPath } from "../reportPaths";
import type { ReportFilterValues } from "./reportQueryString";
import type { ProductReport } from "./productTypes";

/** Loads the product-wise (Item Name × SION) report whenever the debounced filters change. */
export function useItemReportProducts(debouncedFilters: ReportFilterValues, enabled: boolean) {
    const [data, setData] = useState<ProductReport | null>(null);
    const [requestedAt, setRequestedAt] = useState(0);
    const loadedKey = useRef<string | null>(null);
    const [error, setError] = useState(false);
    const [ruleError, setRuleError] = useState("");
    const [loading, setLoading] = useState(false);

    const path = `${buildItemReportProductsPath({ ...debouncedFilters, format: "json" })}&include_items=1`;

    useEffect(() => {
        if (!enabled) return;
        const key = path;
        if (loadedKey.current === key) {
            setLoading(false);
            return;
        }
        const request = new AbortController();
        const startedAt = performance.now();
        setLoading(true);
        setError(false);
        setRuleError("");
        api.get(path, { signal: request.signal })
            .then((response) => {
                if (request.signal.aborted) return;
                loadedKey.current = key;
                setRequestedAt(startedAt);
                setData(response.data as ProductReport);
            })
            .catch((failure: unknown) => {
                if (request.signal.aborted) return;
                setRuleError(ruleRequestError(failure));
                loadedKey.current = null;
                setError(true);
                setData(null);
                toast.error("Failed to load product report. Please try again.");
            })
            .finally(() => { if (!request.signal.aborted) setLoading(false); });
        return () => request.abort();
    }, [path, enabled]);

    return { data: loadedKey.current === path ? data : null, requestedAt, loading, error, ruleError };
}
