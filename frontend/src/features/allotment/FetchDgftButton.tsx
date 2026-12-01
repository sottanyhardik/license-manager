import { useEffect, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";

import api from "@/api/axios";
import { Button } from "@/components/ui/button";

type RefreshProgress = {
    state: "queued" | "running" | "completed" | "failed";
    total?: number;
    matching_allotments?: number;
    duplicates_skipped?: number;
    updated?: number;
    failed?: number;
    unchanged?: number;
    current_licence?: string;
    error?: string;
};

const progressEndpoint = "allotments/fetch-dgft/";

export function FetchDgftButton({ scope, allotmentId, onFinished }: {
    allotmentId?: number;
    scope?: Record<string, string | number>;
    onFinished: () => void;
}) {
    const endpoint = allotmentId == null ? progressEndpoint : `allotments/${allotmentId}/fetch-dgft/`;
    const [token, setToken] = useState<string>();
    const refresh = useMutation({
        mutationFn: async () => (
            await api.post<RefreshProgress & { token?: string; detail?: string }>(endpoint, undefined, { params: scope })
        ).data,
        onSuccess: (data) => {
            if (data.token) setToken(data.token);
            else if (data.detail) toast.info(data.detail);
        },
        onError: (error) => {
            const detail = (error as { response?: { data?: { detail?: string } } }).response?.data?.detail;
            toast.error(detail || "Could not start the DGFT refresh.");
        },
    });
    const status = useQuery({
        queryKey: ["allotments", "dgft-refresh", token],
        queryFn: async ({ signal }) => (
            await api.get<RefreshProgress>(progressEndpoint, { params: { token }, signal })
        ).data,
        enabled: !!token,
        refetchInterval: 3000,
    });

    useEffect(() => {
        if (!token) return;
        const result = status.data;
        if (status.isError) {
            setToken(undefined);
            toast.error("Could not check DGFT refresh progress.");
        } else if (result?.state === "failed" || result?.state === "completed") {
            setToken(undefined);
            onFinished();
            if (result.error || result.state === "failed") {
                toast.error(result.error || "The DGFT refresh failed.");
            } else {
                const message = `DGFT refresh finished. ${result.updated} fetched, ${result.failed} failed.`;
                const description = allotmentId == null
                    ? `${result.matching_allotments} matching allotments, ${result.total} unique DFIAs, ${result.duplicates_skipped} duplicates skipped.`
                    : `${result.total} unique linked DFIAs, ${result.unchanged ?? 0} already up to date, ${result.duplicates_skipped} duplicate links skipped.`;
                if (result.failed) toast.warning(message, { description });
                else toast.success(message, { description });
            }
        }
    }, [allotmentId, onFinished, status.data, status.isError, token]);

    const busy = refresh.isPending || !!token;
    const progress = { ...refresh.data, ...status.data };
    const progressLabel = progress.total == null ? undefined
        : `${progress.matching_allotments} matching allotments, ${progress.total} unique DFIAs, ${progress.updated ?? 0} fetched, ${progress.failed ?? 0} failed, ${progress.duplicates_skipped} duplicates skipped`;
    const detailProgress = progress.total == null ? undefined
        : `${progress.total} unique linked DFIAs from ${progress.total + (progress.duplicates_skipped ?? 0)} item links, ${progress.updated ?? 0} fetched, ${progress.failed ?? 0} failed, ${progress.unchanged ?? 0} already up to date.`;
    const label = progress?.state === "running"
        ? `Fetching ${(progress.updated ?? 0) + (progress.failed ?? 0)}/${progress.total}`
        : "Fetching from DGFT…";
    return (
        <div className="flex flex-col items-start gap-1">
            <Button variant="outline" size="sm" disabled={busy} onClick={() => refresh.mutate()}>
                {busy && <Loader2 className="size-3.5 animate-spin" aria-hidden="true" />}
                {busy ? label : "Fetch from DGFT"}
            </Button>
            {busy && progressLabel && (
                <span role="status" className="max-w-64 text-xs text-muted-foreground">
                    {allotmentId == null ? progressLabel : detailProgress}
                    {allotmentId != null && progress.current_licence && ` Processing ${progress.current_licence}.`}
                </span>
            )}
        </div>
    );
}
