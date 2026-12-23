import { useEffect, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { toast } from "sonner";

import api from "@/api/axios";

type Progress = { state: "queued" | "running" | "completed" | "failed"; total?: number; updated?: number; failed?: number; error?: string };

/** Background DGFT owner + transfer-status refresh; `endpoint` picks the licence set (BOE licences, or the filtered Licences list). */
export function useBoeDgftRefresh(onFinished: () => void, endpoint = "bill-of-entries/fetch-dgft-ownership/") {
    const [token, setToken] = useState<string>();
    const start = useMutation({
        mutationFn: async () => (await api.post<{ token?: string; detail?: string }>(endpoint)).data,
        onSuccess: (d) => (d.token ? setToken(d.token) : toast.info(d.detail ?? "Nothing to fetch.")),
        onError: (e) => toast.error((e as { response?: { data?: { detail?: string } } }).response?.data?.detail || "Could not start the DGFT refresh."),
    });
    const status = useQuery({
        queryKey: ["dgft-refresh", endpoint, token],
        queryFn: async ({ signal }) => (await api.get<Progress>(endpoint, { params: { token }, signal })).data,
        enabled: !!token,
        refetchInterval: 3000,
    });
    useEffect(() => {
        const r = status.data;
        if (!token) return;
        if (status.isError) { setToken(undefined); toast.error("Could not check DGFT refresh progress."); return; }
        if (r?.state !== "completed" && r?.state !== "failed") return;
        setToken(undefined);
        onFinished();
        if (r.state === "failed") toast.error(r.error || "The DGFT refresh failed.");
        else (r.failed ? toast.warning : toast.success)(`DGFT refresh finished. ${r.updated} fetched, ${r.failed} failed.`);
    }, [status.data, status.isError, token, onFinished]);

    const busy = start.isPending || !!token;
    const r = status.data;
    const label = r?.state === "running" ? `Fetching DGFT ${(r.updated ?? 0) + (r.failed ?? 0)}/${r.total}…` : "Fetching DGFT…";
    return { busy, label, start: () => start.mutate() };
}
