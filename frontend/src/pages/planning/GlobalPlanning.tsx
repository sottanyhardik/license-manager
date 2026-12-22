import { useState } from "react";
import { Link } from "react-router-dom";
import { Loader2, Zap } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import type { GlobalPlanJob, GlobalPlanOperation } from "@/api/planningRuleApi";
import type { GlobalPlanningState } from "./useGlobalPlanning";

const COPY: Record<GlobalPlanOperation, { label: string; title: string; message: string }> = {
    PLAN_ALL: {
        label: "Plan All", title: "Plan All licences?",
        message: "Plan All will evaluate all eligible registered licences across every SION norm, including expired licences and licences with zero remaining CIF balance. Continue?",
    },
    PLAN_ACTIVE: {
        label: "Plan Active", title: "Plan Active licences?",
        message: "Plan Active will evaluate all eligible registered licences expiring today or later across every SION norm, including licences with zero remaining CIF balance. Continue?",
    },
};
/** Exactly two global planning actions, each behind a confirmation dialog. */
export function GlobalPlanButtons({ planning, canPlan, sionId, sionLabel }: { planning: GlobalPlanningState; canPlan: boolean; sionId?: number | null; sionLabel?: string }) {
    const [confirm, setConfirm] = useState<GlobalPlanOperation | null>(null);
    if (!canPlan) return null;
    const busyOp = planning.starting ?? (planning.job?.is_active ? planning.job.operation : null);
    const button = (operation: GlobalPlanOperation) => (
        <Button size="sm" disabled={planning.running} onClick={() => setConfirm(operation)} aria-label={COPY[operation].label}>
            {busyOp === operation ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Zap className="size-4" aria-hidden />}
            {busyOp === operation ? (planning.starting ? "Starting…" : "Running…") : COPY[operation].label}
        </Button>
    );
    return <>
        {button("PLAN_ALL")}
        {button("PLAN_ACTIVE")}
        {confirm && <ConfirmDialog
            show title={COPY[confirm].title} severity="warning"
            message={sionId ? COPY[confirm].message.replace("across every SION norm", `for SION norm ${sionLabel ?? sionId} only`) : COPY[confirm].message} confirmText={COPY[confirm].label}
            onConfirm={() => { const operation = confirm; setConfirm(null); void planning.start(operation, sionId); }}
            onCancel={() => setConfirm(null)} />}
    </>;
}

const STATUS_LABEL: Record<GlobalPlanJob["status"], string> = {
    pending: "Starting", running: "Running", succeeded: "Completed", completed_with_errors: "Completed with errors",
    failed: "Failed", interrupted: "Interrupted",
};
const fmt = (value: string | null) => (value ? new Date(value).toLocaleString() : "—");

/** Live progress from the backend job record (never simulated). */
export function GlobalPlanProgress({ planning }: { planning: GlobalPlanningState }) {
    const { job, error } = planning;
    if (!job && !error) return null;
    const metrics: Array<[string, number]> = job ? [
        ["Total", job.total], ["Processed", job.processed], ["Successful", job.successful], ["Zero balance", job.zero_balance],
        ["Skipped", job.skipped], ["Failed", job.failed], ["Pending", job.pending],
    ] : [];
    return (
        <section aria-label="Global planning progress" className="rounded-lg border bg-card p-3 text-sm">
            {error && <p role="alert" className="text-destructive">{error}</p>}
            {job && <>
                <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
                    <strong>{job.operation === "PLAN_ALL" ? "Plan All" : "Plan Active"}</strong>
                    <span className="text-muted-foreground">Job #{job.job_id}</span>
                    <span data-testid="global-plan-status">{STATUS_LABEL[job.status]}</span>
                    <span className="text-muted-foreground">Started {fmt(job.started_at ?? job.created_on)}</span>
                    {job.completed_at && <span className="text-muted-foreground">Completed {fmt(job.completed_at)}</span>}
                </div>
                <div className="mt-2 h-2 overflow-hidden rounded bg-muted">
                    <div role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={job.progress_percent}
                        aria-label="Planning progress" className="h-full bg-primary transition-all" style={{ width: `${job.progress_percent}%` }} />
                </div>
                <p className="mt-1 text-xs text-muted-foreground">{job.progress_percent}% complete</p>
                <dl className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7">
                    {metrics.map(([label, value]) => <div key={label}><dt className="text-xs text-muted-foreground">{label}</dt><dd className="font-semibold tabular-nums">{value.toLocaleString()}</dd></div>)}
                </dl>
                {job.criteria?.verification && (
                    <dl aria-label="Saved plan verification" className="mt-2 grid grid-cols-2 gap-2 border-t pt-2 sm:grid-cols-4">
                        {([["Licences with saved plan", "licences_with_saved_plan"], ["Saved plan lines", "saved_plan_lines"],
                            ["No plan lines (no match / no CIF)", "licences_no_plan_lines"], ["Not persisted", "persistence_failures"]] as const).map(([label, key]) => (
                            <div key={key}><dt className="text-xs text-muted-foreground">{label}</dt><dd className="font-semibold tabular-nums">{job.criteria!.verification![key].toLocaleString()}</dd></div>))}
                    </dl>
                )}
                {job.criteria?.phase && (
                    <p className="mt-2 text-xs text-muted-foreground" aria-label="Execution phase">
                        Phase 1 Mapping: {job.criteria.phase === "MAPPING" ? `running${job.criteria.mapping_progress ? ` (${job.criteria.mapping_progress.done}/${job.criteria.mapping_progress.total} licences)` : ""}` : job.criteria.phase === "MAPPING_VERIFICATION" ? "verifying" : "complete"}
                        {" · "}Phase 2 Planning: {job.criteria.phase === "PLANNING" ? "running" : job.criteria.phase === "DONE" ? "complete" : "waiting for all licences to be mapped"}
                    </p>
                )}
                {job.criteria?.mapping && (
                    <dl aria-label="Automatic product mapping" className="mt-2 grid grid-cols-2 gap-2 border-t pt-2 sm:grid-cols-4 lg:grid-cols-8">
                        {([["Licences mapped", "licences_mapped"], ["Import items evaluated", "evaluated"], ["Matched a rule", "matched"], ["Newly mapped", "mapped"], ["Already mapped", "already_mapped"],
                            ["Overridden by rule", "overridden"], ["Conflicts (left as is)", "conflicts"], ["Kept (human decision)", "manual_kept"], ["Errors", "errors"], ["Mappings verified", "mappings_persisted"], ["Licences failed mapping", "mapping_failed_licences"], ["Unmatched", "unmatched"], ["Split/group rules", "multi_target"]] as const).map(([label, key]) => (
                            <div key={key}><dt className="text-xs text-muted-foreground">{label}</dt><dd className="font-semibold tabular-nums">{(() => {
                                const n = (job.criteria!.mapping![key] ?? 0).toLocaleString();
                                return (key === "conflicts" || key === "unmatched") && n !== "0"
                                    ? <Link to={`/mapping${job.criteria!.sion ? `?sion=${encodeURIComponent(job.criteria!.sion)}` : ""}`} className="text-primary underline" title={key === "unmatched" ? "Open the pending (unmatched) items in Product Mapping" : "Open in mapping"}>{n}</Link> : n;
                            })()}</dd></div>))}
                    </dl>
                )}
                {job.error_summary.length > 0 && (
                    <details className="mt-2"><summary className="cursor-pointer text-destructive">{job.error_summary.length} error(s)</summary>
                        <ul className="mt-1 list-disc pl-5 text-xs">{job.error_summary.slice(0, 20).map((e, i) => <li key={i}>{e.license_number ? `${e.license_number}: ` : ""}{e.error || e.reason}</li>)}</ul>
                    </details>
                )}
            </>}
        </section>
    );
}
