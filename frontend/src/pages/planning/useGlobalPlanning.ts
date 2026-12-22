import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { fetchGlobalPlanStatus, startGlobalPlan, type GlobalPlanJob, type GlobalPlanOperation } from "@/api/planningRuleApi";

const POLL_MS = 3000;
const errorText = (e: unknown) => {
    const data = (e as { response?: { data?: { detail?: string; message?: string } } })?.response?.data;
    return data?.detail || data?.message || "Planning request failed";
};

/** Global planning state: starts runs and follows the backend job (also picks up a run started earlier / elsewhere). */
export function useGlobalPlanning() {
    const [job, setJob] = useState<GlobalPlanJob | null>(null);
    const [starting, setStarting] = useState<GlobalPlanOperation | null>(null);
    const [error, setError] = useState("");
    const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

    const refresh = useCallback(async (jobId?: number) => {
        try {
            const next = await fetchGlobalPlanStatus(jobId);
            setJob(next);
            return next;
        } catch (e) { setError(errorText(e)); return null; }
    }, []);

    useEffect(() => { void refresh(); }, [refresh]);
    useEffect(() => {
        if (!job?.is_active) return;
        timer.current = setTimeout(() => { void refresh(job.job_id); }, POLL_MS);
        return () => { if (timer.current) clearTimeout(timer.current); };
    }, [job, refresh]);

    const start = useCallback(async (operation: GlobalPlanOperation, sionId?: number | null) => {
        setStarting(operation); setError("");
        try {
            const started = await startGlobalPlan(operation, sionId);
            setJob(started);
            toast.success(started.message);
        } catch (e) {
            const message = errorText(e);
            setError(message); toast.error(message);
            await refresh();
        } finally { setStarting(null); }
    }, [refresh]);

    return { job, starting, error, start, running: !!job?.is_active || !!starting };
}

export type GlobalPlanningState = ReturnType<typeof useGlobalPlanning>;
