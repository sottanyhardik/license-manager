/**
 * Verification Queue (master loop P5b) — the matcher's suggestions for ONE SION, with confidence, evidence and conflicts.
 *
 * Owner spec 2026-11-19 stays intact: a suggestion is never an approval and is never pre-selected. Every approval sends the
 * explicit Item Name id the reviewer chose with "Use suggestion", and the server re-validates it (SION / HSN / entitlement /
 * overrides). Bulk approval is offered only for HIGH-band (95+), conflict-free, single-product rows — the band policy comes
 * from the server. Choosing a different Item Name is done in the Mapping workspace.
 */
import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { toast } from "sonner";

import api from "@/api/axios";
import PageHeader from "@/components/PageHeader";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { ConfirmDialog, EmptyState, InlineError, LoadingState, StatusBadge, type Tone } from "@/components/shared";
import { getErrorMessage } from "@/utils/errorUtils";

import { invalidateMappingQueries } from "./invalidate";

type Candidate = { item_id: number; name: string; score: number; reasons: string[] };
type Suggestion = {
    source_key: string; description: string; hsn_code: string; sion: string | null; import_item_ids: number[]; license_numbers: string[];
    band: string; action: string; confidence: number; suggestion: { item_id: number; name: string } | null; explanation: string;
    conflicts: string[]; candidates: Candidate[]; segments?: unknown[]; history?: { id: number; decision: string; item: string | null; by: string | null; on: string }[];
};
type BandPolicy = { bulk_min: number; review_min: number; bands: { band: string; min: number; max: number }[] };
type Listing = { can_approve: boolean; summary: Record<string, number>; band_policy: BandPolicy; suggestions: Suggestion[] };

const FILTERS = [
    { id: "needs", label: "Needs verification", bands: ["HIGH", "STRONG", "REVIEW"] },
    { id: "high", label: "High confidence", bands: ["HIGH"] },
    { id: "unmapped", label: "Unmapped", bands: ["UNMATCHED", "UNCLASSIFIED"] },
    { id: "conflict", label: "Conflicts", bands: ["CONFLICT"] },
    { id: "approved", label: "Approved", bands: ["APPROVED"] },
    { id: "all", label: "All", bands: [] as string[] },
] as const;

const BAND_TONE: Record<string, Tone> = { HIGH: "success", STRONG: "info", REVIEW: "warning", CONFLICT: "danger", APPROVED: "primary", UNMATCHED: "neutral", UNCLASSIFIED: "neutral" };

/** Rows that may be approved in bulk: HIGH band, no conflict, one product only (the server refuses multi-product bulk). */
const bulkEligible = (s: Suggestion) => s.band === "HIGH" && !!s.suggestion && s.conflicts.length === 0 && !(s.segments && s.segments.length > 1);
const canUse = (s: Suggestion) => !!s.suggestion && s.conflicts.length === 0 && ["HIGH", "STRONG", "REVIEW"].includes(s.band);

type Pending = { keys: string[]; decision: "APPROVED" | "REJECTED"; label: string };

export default function VerificationQueue() {
    const qc = useQueryClient();
    const [sionInput, setSionInput] = useState("");
    const [sion, setSion] = useState("");
    const [status, setStatus] = useState("active");
    const [filter, setFilter] = useState<(typeof FILTERS)[number]["id"]>("needs");
    const [selected, setSelected] = useState<Set<string>>(new Set());
    const [open, setOpen] = useState<string | null>(null);
    const [pending, setPending] = useState<Pending | null>(null);

    const filters = useMemo(() => ({ sion_norm: sion, license_status: status, min_balance: -1000000000 }), [sion, status]);
    const listing = useQuery({
        queryKey: ["verification-queue", filters],
        enabled: !!sion,
        staleTime: 60_000,
        queryFn: async ({ signal }) => (await api.get<Listing>("item-pivot/matching/", { params: filters, signal })).data,
    });
    const data = listing.data;
    const byKey = useMemo(() => new Map((data?.suggestions ?? []).map((s) => [s.source_key, s])), [data]);
    const active = FILTERS.find((f) => f.id === filter)!;
    const rows = useMemo(() => (data?.suggestions ?? []).filter((s) => active.bands.length === 0 || active.bands.includes(s.band as never)), [data, active]);
    const countFor = (bands: readonly string[]) => (data ? (bands.length ? bands.reduce((n, b) => n + (data.summary[b] ?? 0), 0) : data.suggestions.length) : 0);

    const decide = useMutation({
        mutationFn: async (p: Pending) => {
            const body: Record<string, unknown> = { source_keys: p.keys, decision: p.decision, filters };
            // A suggestion is never an approval: send the explicit Item Name id the reviewer chose for every key.
            if (p.decision === "APPROVED") body.item_ids = Object.fromEntries(p.keys.map((k) => [k, byKey.get(k)!.suggestion!.item_id]));
            return (await api.post("item-pivot/matching/decide/", body)).data;
        },
        onSuccess: (_d, p) => {
            toast.success(p.decision === "APPROVED" ? `Approved ${p.keys.length} mapping(s)` : `Rejected ${p.keys.length} suggestion(s)`);
            setSelected(new Set());
            invalidateMappingQueries(qc);
            void qc.invalidateQueries({ queryKey: ["verification-queue"] });
        },
        onError: (e) => toast.error(getErrorMessage(e) as string),
    });

    const eligibleKeys = rows.filter(bulkEligible).map((s) => s.source_key);
    const toggle = (key: string, on: boolean) => setSelected((cur) => { const next = new Set(cur); if (on) next.add(key); else next.delete(key); return next; });
    const chosen = [...selected].filter((k) => byKey.get(k) && bulkEligible(byKey.get(k)!));

    return (
        <>
            <PageHeader title="Verification queue" description="Matcher suggestions for one SION with their confidence and evidence. A suggestion is never applied until you choose “Use suggestion”; the server re-validates every approval." />
            <div className="space-y-3">
                <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); setSelected(new Set()); setSion(sionInput.trim().toUpperCase()); }}>
                    <label className="text-xs">SION norm
                        <Input className="mt-1 w-32" value={sionInput} onChange={(e) => setSionInput(e.target.value)} placeholder="e.g. E5" aria-label="SION norm" />
                    </label>
                    <label className="text-xs">Licences
                        <select className="mt-1 block h-9 rounded-md border border-input bg-background px-2 text-sm" value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Licence status">
                            <option value="active">Active</option><option value="all">All</option>
                        </select>
                    </label>
                    <Button type="submit" size="sm" disabled={!sionInput.trim()}>Load suggestions</Button>
                </form>

                {!sion && <EmptyState title="Choose a SION to load its suggestions" description="Suggestions are computed from the live pivot, so one SION at a time keeps this fast." />}
                {sion && listing.isLoading && <LoadingState variant="spinner" label={`Matching ${sion}…`} />}
                {listing.isError && <InlineError error={listing.error} onRetry={() => void listing.refetch()} title="Could not load suggestions" />}

                {data && (
                    <>
                        <p className="text-xs text-muted-foreground">
                            Bands: {data.band_policy.bands.map((b) => `${b.band} ${b.min}–${b.max}`).join(" · ")}. Bulk approval is limited to {data.band_policy.bulk_min}+ with no conflicts.
                            {!data.can_approve && " You can review but not approve (License Manager role required)."}
                        </p>
                        <div role="group" aria-label="Queue filter" className="flex flex-wrap gap-1.5">
                            {FILTERS.map((f) => (
                                <Button key={f.id} type="button" size="sm" variant={filter === f.id ? "default" : "outline"} aria-pressed={filter === f.id} onClick={() => setFilter(f.id)}>
                                    {f.label} ({countFor(f.bands)})
                                </Button>
                            ))}
                        </div>
                        {data.can_approve && eligibleKeys.length > 0 && (
                            <div className="flex flex-wrap items-center gap-2 text-sm">
                                <Button type="button" size="sm" variant="outline" onClick={() => setSelected(new Set(eligibleKeys))}>Select all bulk-eligible ({eligibleKeys.length})</Button>
                                <Button type="button" size="sm" disabled={chosen.length === 0 || decide.isPending}
                                    onClick={() => setPending({ keys: chosen, decision: "APPROVED", label: `${chosen.length} high-confidence mapping(s)` })}>
                                    Approve selected ({chosen.length})
                                </Button>
                            </div>
                        )}
                        {rows.length === 0 ? <EmptyState title="Nothing in this view" description="Try another filter." /> : (
                            <ul className="divide-y divide-border/60 rounded-lg border border-border/70 bg-card">
                                {rows.map((s) => (
                                    <li key={s.source_key} className="p-3 text-sm">
                                        <div className="flex flex-wrap items-start gap-3">
                                            {data.can_approve && bulkEligible(s) ? (
                                                <Checkbox checked={selected.has(s.source_key)} onCheckedChange={(v) => toggle(s.source_key, v === true)} aria-label={`Select ${s.description}`} />
                                            ) : <span className="size-4" aria-hidden="true" />}
                                            <div className="min-w-0 flex-1">
                                                <div className="font-medium break-words">{s.description}</div>
                                                <div className="text-xs text-muted-foreground">HSN {s.hsn_code || "—"} · {s.sion ?? "no SION"} · {s.import_item_ids.length} record(s) · {s.license_numbers.length} licence(s)</div>
                                                <div className="mt-1 flex flex-wrap items-center gap-2">
                                                    <StatusBadge tone={BAND_TONE[s.band] ?? "neutral"} label={`${s.band} · ${s.confidence}%`} />
                                                    {s.suggestion ? <span>Suggested: <strong>{s.suggestion.name}</strong></span> : <span className="text-muted-foreground">No suggestion</span>}
                                                </div>
                                                {s.conflicts.length > 0 && <ul className="mt-1 list-disc pl-5 text-xs text-destructive">{s.conflicts.map((c) => <li key={c}>{c}</li>)}</ul>}
                                            </div>
                                            <div className="flex flex-wrap items-center gap-1.5">
                                                <Button type="button" size="sm" variant="ghost" aria-expanded={open === s.source_key} onClick={() => setOpen(open === s.source_key ? null : s.source_key)}>
                                                    {open === s.source_key ? "Hide evidence" : "Evidence"}
                                                </Button>
                                                {data.can_approve && canUse(s) && (
                                                    <Button type="button" size="sm" disabled={decide.isPending}
                                                        onClick={() => setPending({ keys: [s.source_key], decision: "APPROVED", label: `“${s.description}” → ${s.suggestion!.name}` })}>Use suggestion</Button>
                                                )}
                                                {data.can_approve && canUse(s) && (
                                                    <Button type="button" size="sm" variant="outline" disabled={decide.isPending}
                                                        onClick={() => setPending({ keys: [s.source_key], decision: "REJECTED", label: `the suggestion for “${s.description}”` })}>Reject</Button>
                                                )}
                                                <Button asChild size="sm" variant="ghost"><Link to="/mapping">Map manually</Link></Button>
                                            </div>
                                        </div>
                                        {open === s.source_key && (
                                            <div className="mt-2 rounded-md bg-muted/40 p-3 text-xs" role="region" aria-label={`Evidence for ${s.description}`}>
                                                <p>{s.explanation || "No explanation recorded."}</p>
                                                {s.candidates.length > 0 && (
                                                    <table className="mt-2 w-full"><thead><tr className="text-left text-muted-foreground"><th>Candidate</th><th>Score</th><th>Why</th></tr></thead>
                                                        <tbody>{s.candidates.map((c) => <tr key={c.item_id} className="border-t border-border/50 align-top"><td className="pr-3 font-medium">{c.name}</td><td className="pr-3 tabular-nums">{c.score}%</td><td>{c.reasons.join(" · ")}</td></tr>)}</tbody></table>
                                                )}
                                                {s.history && s.history.length > 0 && (
                                                    <p className="mt-2">History: {s.history.map((h) => `${h.decision}${h.item ? ` ${h.item}` : ""}${h.by ? ` by ${h.by}` : ""}`).join("; ")}</p>
                                                )}
                                            </div>
                                        )}
                                    </li>
                                ))}
                            </ul>
                        )}
                    </>
                )}
            </div>
            <ConfirmDialog open={!!pending} onOpenChange={(o) => { if (!o) setPending(null); }}
                title={pending?.decision === "APPROVED" ? "Approve mapping" : "Reject suggestion"}
                description={pending ? `${pending.decision === "APPROVED" ? "Approve" : "Reject"} ${pending.label}. This is recorded in the mapping history and queues a re-plan of affected licences.` : undefined}
                confirmLabel={pending?.decision === "APPROVED" ? "Approve" : "Reject"}
                onConfirm={async () => { if (pending) await decide.mutateAsync(pending).catch(() => undefined); }} />
        </>
    );
}
