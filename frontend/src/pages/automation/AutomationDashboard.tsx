/**
 * Automation dashboard (master loop P5a) — read-only status of background automation jobs plus the mapping queues that
 * still need a human. Jobs come from `automation/dashboard/`; mapping counts reuse the existing workspace counts endpoint.
 * Nothing here approves or changes data; browser / worker health is shown as unavailable until a browser worker exists.
 */
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import api from "@/api/axios";
import PageHeader from "@/components/PageHeader";
import { Button } from "@/components/ui/button";
import { EmptyState, InlineError, LoadingState, StatusBadge, type Tone } from "@/components/shared";
import { openAuthedFile } from "@/utils/documentDownload";
import { toast } from "sonner";

type Totals = Record<string, number>;
type ByType = { job_type: string; total: number; pending: number; running: number; needs_human: number; failed: number; dead: number; succeeded: number; last_success_at: string | null };
type HumanJob = { id: number; job_type: string; key: string; reason: string; prompt: string; waiting_since: string };
type Failure = { id: number; job_type: string; key: string; status: string; attempts: number; max_attempts: number; last_error: string; updated_on: string };
type PipelineRow = { license_id: number; license_number: string; unmapped: number; blank_description: number; needs_verification: boolean; discrepancies: number; by_cause: Record<string, number>; finished_at: string | null };
type Pipeline = { licences_checked: number; needs_verification: number; with_discrepancies: number; by_cause: Record<string, number>; exceptions: PipelineRow[] };
type Dashboard = { generated_at: string; totals: Totals; by_type: ByType[]; needs_human: HumanJob[]; recent_failures: Failure[]; last_success_at: string | null; pipeline: Pipeline };
type Counts = Record<"import" | "boe" | "allotment", { records: number; descriptions: number }>;

const when = (iso: string | null) => (iso ? new Date(iso).toLocaleString() : "—");

function Tile({ label, value, tone }: { label: string; value: number; tone?: Tone }) {
    return (
        <div className="rounded-lg border border-border/70 bg-card px-4 py-3">
            <div className="text-xs text-muted-foreground">{label}</div>
            <div className="mt-1 flex items-center gap-2 text-2xl font-semibold tabular-nums">
                {value.toLocaleString()}
                {tone && value > 0 && <StatusBadge tone={tone} label="needs attention" />}
            </div>
        </div>
    );
}

export default function AutomationDashboard() {
    const jobs = useQuery({
        queryKey: ["automation-dashboard"],
        queryFn: async ({ signal }) => (await api.get<Dashboard>("automation/dashboard/", { signal })).data,
        staleTime: 30_000,
    });
    const counts = useQuery({
        queryKey: ["item-name-mapping-counts"],
        queryFn: async ({ signal }) => (await api.get<Counts>("item-pivot/matching/item-name-mapping/counts/", { signal })).data,
        staleTime: 30_000,
    });
    const d = jobs.data;
    const verification = counts.data ? counts.data.import.descriptions + counts.data.boe.descriptions + counts.data.allotment.descriptions : null;

    return (
        <>
            <PageHeader title="Automation" description="Background automation jobs and the work that still needs a person. Read-only: nothing on this page approves or changes data." />
            <div className="space-y-4">
                <div className="flex items-center justify-between gap-2">
                    <p className="text-xs text-muted-foreground">{d ? `Updated ${when(d.generated_at)} · last successful job ${when(d.last_success_at)}` : " "}</p>
                    <Button type="button" size="sm" variant="outline" onClick={() => { void jobs.refetch(); void counts.refetch(); }} disabled={jobs.isFetching}>Refresh</Button>
                </div>
                {jobs.isLoading && <LoadingState variant="spinner" label="Loading automation status…" />}
                {jobs.isError && <InlineError error={jobs.error} onRetry={() => void jobs.refetch()} title="Could not load automation status" />}
                {d && (
                    <>
                        <section aria-label="Job totals" className="grid grid-cols-2 gap-3 md:grid-cols-5">
                            <Tile label="Pending" value={d.totals.PENDING ?? 0} />
                            <Tile label="Running" value={d.totals.RUNNING ?? 0} />
                            <Tile label="Needs a person" value={d.totals.NEEDS_HUMAN ?? 0} tone="warning" />
                            <Tile label="Failed / dead-lettered" value={(d.totals.FAILED ?? 0) + (d.totals.DEAD ?? 0)} tone="danger" />
                            <Tile label="Succeeded" value={d.totals.SUCCEEDED ?? 0} />
                        </section>

                        <section aria-label="Verification required" className="rounded-lg border border-border/70 bg-card p-4">
                            <h2 className="text-sm font-semibold">Verification required</h2>
                            {counts.isError ? <p className="mt-1 text-sm text-muted-foreground">Mapping counts are unavailable.</p> : (
                                <p className="mt-1 text-sm">
                                    {verification === null ? "Loading mapping queues…" : <><strong>{verification.toLocaleString()}</strong> source descriptions are waiting for a mapping decision
                                        (licence import {counts.data!.import.descriptions.toLocaleString()} · BOE {counts.data!.boe.descriptions.toLocaleString()} · allotment {counts.data!.allotment.descriptions.toLocaleString()}). </>}
                                    <Link to="/mapping" className="underline underline-offset-2">Open mapping</Link>
                                </p>
                            )}
                        </section>

                        <section aria-label="Needs a person" className="rounded-lg border border-border/70 bg-card p-4">
                            <h2 className="text-sm font-semibold">Needs a person</h2>
                            {d.needs_human.length === 0 ? <EmptyState title="Nothing is waiting for a CAPTCHA, OTP or MFA step" /> : (
                                <ul className="mt-2 divide-y divide-border/60 text-sm">
                                    {d.needs_human.map((j) => (
                                        <li key={j.id} className="flex flex-wrap items-center gap-2 py-2">
                                            <StatusBadge tone="warning" label={j.reason} />
                                            <span className="font-medium">{j.job_type}</span><span className="text-muted-foreground">{j.key}</span>
                                            <span className="text-muted-foreground">— {j.prompt || "Action required"} (since {when(j.waiting_since)})</span>
                                        </li>
                                    ))}
                                </ul>
                            )}
                        </section>

                        <section aria-label="Jobs by type" className="rounded-lg border border-border/70 bg-card p-4">
                            <h2 className="text-sm font-semibold">Jobs by type</h2>
                            {d.by_type.length === 0 ? <EmptyState title="No automation jobs yet" description="Jobs appear here once portal fetch or document processing is scheduled." /> : (
                                <div className="mt-2 overflow-x-auto">
                                    <table className="w-full text-sm">
                                        <thead><tr className="text-left text-xs text-muted-foreground">
                                            <th className="py-1 pr-3">Type</th><th className="pr-3">Total</th><th className="pr-3">Pending</th><th className="pr-3">Running</th>
                                            <th className="pr-3">Needs person</th><th className="pr-3">Failed</th><th className="pr-3">Dead</th><th className="pr-3">Succeeded</th><th>Last success</th>
                                        </tr></thead>
                                        <tbody>
                                            {d.by_type.map((r) => (
                                                <tr key={r.job_type} className="border-t border-border/50 tabular-nums">
                                                    <td className="py-1 pr-3 font-medium">{r.job_type}</td><td className="pr-3">{r.total}</td><td className="pr-3">{r.pending}</td><td className="pr-3">{r.running}</td>
                                                    <td className="pr-3">{r.needs_human}</td><td className="pr-3">{r.failed}</td><td className="pr-3">{r.dead}</td><td className="pr-3">{r.succeeded}</td><td>{when(r.last_success_at)}</td>
                                                </tr>
                                            ))}
                                        </tbody>
                                    </table>
                                </div>
                            )}
                        </section>

                        <section aria-label="Licence pipeline results" className="rounded-lg border border-border/70 bg-card p-4">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                                <h2 className="text-sm font-semibold">Licence pipeline results</h2>
                                {d.pipeline.exceptions.length > 0 && (
                                    <Button type="button" size="sm" variant="outline"
                                        onClick={() => void openAuthedFile("automation/pipeline-report/", "licence-pipeline-exceptions.csv").catch(() => toast.error("Could not download the report"))}>
                                        Download exceptions (CSV)
                                    </Button>
                                )}
                            </div>
                            {d.pipeline.licences_checked === 0 ? <EmptyState title="No licence has been checked yet" description="Run the licence pipeline (manage.py run_licence_pipeline) to see results here." /> : (
                                <>
                                    <p className="mt-1 text-sm">
                                        <strong>{d.pipeline.licences_checked}</strong> licence(s) checked · <strong>{d.pipeline.needs_verification}</strong> with unmapped lines · <strong>{d.pipeline.with_discrepancies}</strong> with reconciliation discrepancies
                                        {Object.keys(d.pipeline.by_cause).length > 0 && <> ({Object.entries(d.pipeline.by_cause).map(([k, n]) => `${k}: ${n}`).join(", ")})</>}
                                    </p>
                                    {d.pipeline.exceptions.length === 0 ? <p className="mt-2 text-sm text-muted-foreground">No exceptions in the latest runs.</p> : (
                                        <table className="mt-2 w-full text-sm">
                                            <thead><tr className="text-left text-xs text-muted-foreground"><th className="py-1 pr-3">Licence</th><th className="pr-3">Unmapped</th><th className="pr-3">Blank desc.</th><th className="pr-3">Discrepancies</th><th>Checked</th></tr></thead>
                                            <tbody>
                                                {d.pipeline.exceptions.map((r) => (
                                                    <tr key={r.license_id} className="border-t border-border/50 tabular-nums">
                                                        <td className="py-1 pr-3 font-medium">{r.license_number}</td><td className="pr-3">{r.unmapped}</td><td className="pr-3">{r.blank_description}</td>
                                                        <td className="pr-3">{r.discrepancies}{Object.keys(r.by_cause).length > 0 && ` (${Object.keys(r.by_cause).join(", ")})`}</td><td>{when(r.finished_at)}</td>
                                                    </tr>
                                                ))}
                                            </tbody>
                                        </table>
                                    )}
                                </>
                            )}
                        </section>

                        <section aria-label="Recent failures" className="rounded-lg border border-border/70 bg-card p-4">
                            <h2 className="text-sm font-semibold">Recent failures</h2>
                            {d.recent_failures.length === 0 ? <EmptyState title="No failed or dead-lettered jobs" /> : (
                                <ul className="mt-2 divide-y divide-border/60 text-sm">
                                    {d.recent_failures.map((f) => (
                                        <li key={f.id} className="py-2">
                                            <div className="flex flex-wrap items-center gap-2">
                                                <StatusBadge tone="danger" label={f.status === "DEAD" ? "Dead-lettered" : "Failed"} />
                                                <span className="font-medium">{f.job_type}</span><span className="text-muted-foreground">{f.key}</span>
                                                <span className="text-muted-foreground">attempt {f.attempts}/{f.max_attempts} · {when(f.updated_on)}</span>
                                            </div>
                                            {f.last_error && <p className="mt-1 break-words text-xs text-muted-foreground">{f.last_error}</p>}
                                        </li>
                                    ))}
                                </ul>
                            )}
                        </section>

                        <p className="text-xs text-muted-foreground">Browser / worker health: not available yet — no browser worker is registered.</p>
                    </>
                )}
            </div>
        </>
    );
}
