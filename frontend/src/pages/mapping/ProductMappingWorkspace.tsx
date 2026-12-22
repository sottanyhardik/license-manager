import { useContext, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { skipToken, useQuery, useQueryClient } from "@tanstack/react-query";
import api from "@/api/axios";
import DataPagination from "@/components/DataPagination";
import DebouncedAsyncSelect from "@/components/DebouncedAsyncSelect";
import { EmptyState, SearchInput } from "@/components/shared";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Switch } from "@/components/ui/switch";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { WorkspaceTitle, WorkspaceToolbar } from "@/components/workspace/WorkspaceToolbar";
import { AuthContext } from "@/context/AuthContext";

const approvalsPath = "item-pivot/matching/item-name-mapping/import/approvals/";
const queryPrefix = "product-mapping-workspace";
const tabs = [
    ["import", "Licence Import Item"],
    ["operational", "BOE & Allotment"],
] as const;
type Tab = typeof tabs[number][0];
type SourceKind = "boe" | "allotment";
type SourceCounts = Record<SourceKind, number>;
type Counts = SourceCounts & { import: number };
type ItemName = { id: number; name: string };
type ImportIdentity = {
    key: string; source_id: number; source_revision: number; description: string; hsn: string; sions: string[];
    licences: string[]; occurrences: number; approved_occurrences?: number; mixed: boolean; version: number; pending: boolean; reapproval: boolean;
    reapproval_sources?: { id: number; revision: number }[];
};
type Candidate = ImportIdentity & { similarity: number; approved: boolean; items?: ItemName[] };
type MappingRow = ImportIdentity & { items: ItemName[]; related: Candidate[] };
type ProductIdentity = { item_id: number | null; description: string; hsn: string };
type OperationalRow = {
    kind: SourceKind; id: number; document_id: number;
    number: string | null; product_name: string | null; planning_item: ItemName | null; identity: ProductIdentity | null;
    status: "NEEDS_MAPPING" | "CONFLICT" | "PENDING" | "CONFIRMED";
};
type OperationalDocument = {kind: SourceKind; document_id: number; product_name: string};
type GroupConflict = { kind: SourceKind; id: number; number: string | null; planning_item: ItemName };
type GroupReview = {
    eligible: SourceCounts; excluded: SourceCounts; already_confirmed: SourceCounts; conflicts: GroupConflict[];
    matches?: Record<SourceKind, { id: number; number: string | null }[]>;
};
type BulkResult = Omit<GroupReview, "eligible"> & {
    affected_ids: Record<SourceKind, number[]>; updated: SourceCounts; removed_pending: SourceCounts;
};
type MappingPage = {
    rows: (MappingRow | OperationalRow)[]; total: number; can_apply: boolean; counts: Counts;
};
type SaveResult = {
    conflicts: number; overridden: number; applied: number; counts: Counts; confirmed_keys: string[];
    unchanged: number; decisions_changed: number; reapproved_ids: number[]; pending_records: number;
};
type OnConfirmed = (counts: Counts, message: string, resolved: string[], reconcile: boolean, warning: boolean) => Promise<void>;

const importHeadings = ["ORIGINAL ITEM DESCRIPTION", "HSN", "SION", "SELECT ITEM NAME"];
const operationalHeadings = ["SOURCE TYPE", "REFERENCE NUMBER",
    "PRODUCT NAME / ITEM NAME", "PLANNING ITEM NAME"];
const sourceLabels: Record<SourceKind, string> = { boe: "BOE", allotment: "ALLOTMENT" };
const totalCount = (counts: SourceCounts) => counts.boe + counts.allotment;
const sourceKey = ({ kind, id }: { kind: SourceKind; id: number }) => `${kind}:${id}`;
const statusLabels: Record<OperationalRow["status"], string> = {
    NEEDS_MAPPING: "Mapping required",
    CONFLICT: "Mapping conflict",
    PENDING: "Pending confirmation",
    CONFIRMED: "Confirmed",
};

function errorDetail(failure: unknown, fallback: string) {
    const detail = (failure as { response?: { data?: { detail?: unknown } } }).response?.data?.detail;
    return typeof detail === "string" ? detail : fallback;
}

function itemNames(items: ItemName[]) {
    return items.length ? (
        <div className="flex flex-wrap gap-1">
            {items.map(({ id, name }) => <Badge key={id} variant="secondary">{name}</Badge>)}
        </div>
    ) : "—";
}

function LicenceReferences({ licences }: { licences: string[] }) {
    if (!licences.length) return null;
    if (licences.length <= 3) return <div>{licences.join(", ")}</div>;
    return (
        <details>
            <summary className="cursor-pointer">{licences.length} licence references</summary>
            <div>{licences.join(", ")}</div>
        </details>
    );
}

function identityPayload(row: ImportIdentity) {
    return {
        source_id: row.source_id,
        source_revision: row.source_revision,
        description: row.description,
        hsn_code: row.hsn,
        expected_version: row.version,
        ...(row.reapproval_sources?.length ? { reapproval_sources: row.reapproval_sources } : {}),
    };
}

function MappingRowEditor({ row, canApply, onConfirmed }: {
    row: MappingRow; canApply: boolean; onConfirmed: OnConfirmed;
}) {
    const { user } = useContext(AuthContext);
    const [initialItems] = useState(() => row.reapproval || row.items.length !== 1 ? [] : row.items);
    const [draft, setDraft] = useState<number[]>(() => initialItems.map(({ id }) => id));
    const [included, setIncluded] = useState<string[]>([]);
    const [saving, setSaving] = useState(false);
    const [error, setError] = useState("");
    const locked = useRef(false);
    const candidates = row.related;
    const hasDescription = !!row.description.trim();
    const isEligible = (candidate: Candidate) => candidate.pending && (!candidate.approved || candidate.reapproval)
        && !candidate.mixed && candidate.hsn === row.hsn;
    const selectedCandidates = candidates.filter((candidate) => included.includes(candidate.key) && isEligible(candidate));

    async function confirm() {
        if (!canApply || locked.current || !draft.length || !hasDescription) return;
        locked.current = true;
        setSaving(true);
        setError("");
        try {
            const { data } = await api.post<SaveResult>(`${approvalsPath}save/`, {
                workspace: true,
                ...identityPayload(row),
                item_ids: draft,
                ...(selectedCandidates.length ? { candidates: selectedCandidates.map(identityPayload) } : {}),
            });
            const unresolved = data.conflicts + data.overridden;
            const complete = data.confirmed_keys.length === selectedCandidates.length + 1;
            let message = data.applied > 0 ? `Mapping confirmed. ${data.applied} import items updated.`
                : "No import item links were updated.";
            if (!data.applied && complete && data.unchanged) {
                message = (!data.decisions_changed && !data.reapproved_ids.length
                    ? `${data.unchanged} import items were already approved.`
                    : `Approval recorded for ${data.unchanged} import items with existing links.`);
            }
            if (data.pending_records) message += ` Still pending ${data.pending_records}.`;
            if (unresolved) message += ` Pending conflicts ${data.conflicts} · Overrides ${data.overridden}.`;
            await onConfirmed(data.counts, message, data.confirmed_keys, !complete, !complete || Boolean(unresolved));
        } catch (failure) {
            setError(errorDetail(failure, "Could not confirm the mapping. Try again."));
        } finally {
            locked.current = false;
            setSaving(false);
        }
    }

    return (
        <tr>
            <td className="whitespace-normal break-words">
                <div>{row.description || "Original description missing"}</div>
                <div className="text-xs text-muted-foreground">
                    {row.occurrences} pending{Boolean(row.approved_occurrences) && ` · ${row.approved_occurrences} approved`}
                    <LicenceReferences licences={row.licences} />
                </div>
                {row.mixed && <Badge variant="outline">Mapping conflict</Badge>}
                {row.reapproval && <Badge variant="outline">Source changed · reapproval required</Badge>}
                {candidates.length > 0 && (
                    <details className="mt-2 text-xs">
                        <summary className="cursor-pointer font-medium">Similar descriptions ({candidates.length})</summary>
                        <ul className="mt-2 space-y-2">
                            {candidates.map((candidate) => {
                                const selected = included.includes(candidate.key);
                                const differentHsn = candidate.hsn !== row.hsn;
                                return (
                                    <li key={candidate.key} className="rounded border p-2">
                                        <div>{candidate.description}</div>
                                        <div className="text-muted-foreground">
                                            {candidate.similarity}% similar · HSN {candidate.hsn || "—"} · SION {candidate.sions.join(", ") || "—"}
                                            {" · "}{candidate.occurrences} pending{Boolean(candidate.approved_occurrences) && ` · ${candidate.approved_occurrences} approved`}
                                            <LicenceReferences licences={candidate.licences} />
                                        </div>
                                        {candidate.items?.length ? (
                                            <div>{candidate.approved ? "Approved Item Name" : "Suggested Item Name"} {itemNames(candidate.items)}</div>
                                        ) : null}
                                        <div>
                                            {candidate.mixed ? "Mapping conflict" : candidate.reapproval ? "Reapproval required"
                                                : candidate.approved ? "Approved" : "Pending approval"}
                                            {differentHsn && " · Different HSN"}
                                        </div>
                                        {canApply && isEligible(candidate) && (
                                            <label className="flex items-center gap-2">
                                                <input type="checkbox" checked={selected}
                                                    disabled={saving || (!selected && selectedCandidates.length >= 10)}
                                                    onChange={(event) => setIncluded((keys) => event.target.checked
                                                        ? [...keys, candidate.key] : keys.filter((key) => key !== candidate.key))} />
                                                Include in confirmation<span className="sr-only"> for {candidate.description}</span>
                                            </label>
                                        )}
                                    </li>
                                );
                            })}
                        </ul>
                    </details>
                )}
            </td>
            <td className="break-words">{row.hsn || "—"}</td>
            <td className="break-words">{row.sions.join(", ") || "—"}</td>
            <td>
                {canApply ? (
                    <div className="flex items-start gap-2">
                        <div className="min-w-0 flex-1">
                            <DebouncedAsyncSelect
                                endpoint="masters/item-names/?is_active=true" portalMenu
                                isMulti closeMenuOnSelect={false} value={initialItems} isDisabled={saving || !hasDescription} searchCacheScope={user?.id}
                                ariaLabel={`Select Item Names for ${row.description} (${row.hsn || "no HSN"})`}
                                placeholder="Search Item Names…"
                                onChange={(value: unknown) => {
                                    setDraft(Array.isArray(value) ? value.map(Number) : []);
                                    setError("");
                                }}
                            />
                        </div>
                        <Button type="button" size="sm" variant="outline" disabled={saving || !draft.length || !hasDescription}
                                onClick={() => void confirm()}>
                            {saving ? "Confirming…" : "CONFIRM"}
                        </Button>
                    </div>
                ) : itemNames(row.items)}
                {error && <p role="alert" className="mt-1 text-xs text-destructive">{error}</p>}
            </td>
        </tr>
    );
}

function OperationalRowEditor({ row, canApply, onConfirmed, operationPending, beginConfirmation, endConfirmation, selected, toggleSelection }: {
    row: OperationalRow; canApply: boolean; onConfirmed: (result: BulkResult) => void;
    selected: boolean; toggleSelection: (row: OperationalRow) => void;
    operationPending: boolean; beginConfirmation: () => boolean; endConfirmation: () => void;
}) {
    const { user } = useContext(AuthContext);
    const [draft, setDraft] = useState(row.planning_item);
    const [reviewId, setReviewId] = useState<number | null>(null);
    const [correction, setCorrection] = useState(false);
    const [saving, setSaving] = useState(false);
    const [error, setError] = useState("");
    const review = useQuery({
        queryKey: [queryPrefix, user?.id, "group-review", row.kind, row.id, row.product_name, reviewId],
        enabled: reviewId !== null,
        queryFn: async ({ signal }) => (await api.get<GroupReview>(`${approvalsPath}confirm-product/`, {
            signal, params: { kind: row.kind, row_id: row.id, planning_item_id: reviewId },
        })).data,
    });
    const canEdit = canApply && row.identity !== null;
    const changedExisting = row.planning_item && draft && row.planning_item.id !== draft.id;
    const reference = row.number || String(row.id);

    async function confirm() {
        if (!canEdit || !draft || !review.data || (!totalCount(review.data.eligible) && !correction) || !beginConfirmation()) return;
        setSaving(true);
        setError("");
        try {
            const { data } = await api.post<BulkResult>(`${approvalsPath}confirm-product/`, {
                bulk: true, kind: row.kind, row_id: row.id, document_id: row.document_id,
                identity: row.identity, planning_item_id: draft.id,
                expected_planning_item_id: row.planning_item?.id ?? null,
                ...(correction ? { correction: true } : {}),
            });
            setReviewId(null);
            onConfirmed(data);
        } catch (failure) {
            setError(errorDetail(failure, "Could not update Planning Item Names. Try again."));
        } finally {
            endConfirmation();
            setSaving(false);
        }
    }

    return (
        <tr>
            {canApply && <td><input type="checkbox" aria-label={`Select ${sourceLabels[row.kind]} ${reference}`}
                                    checked={selected} disabled={!canEdit || operationPending}
                                    onChange={() => toggleSelection(row)} /></td>}
            <td>{sourceLabels[row.kind]}</td>
            <td>{reference}</td>
            <td className="whitespace-normal break-words">
                <div>{row.product_name || "—"}</div>
                <Badge variant="outline">{statusLabels[row.status]}</Badge>
            </td>
            <td className="min-w-[230px]">
                {canEdit ? <>
                    {row.planning_item && row.planning_item.id !== draft?.id && <div className="mb-1 flex flex-wrap items-center gap-2 text-sm">
                        Current Planning Item Name <Badge variant="secondary">{row.planning_item.name}</Badge>
                    </div>}
                    <DebouncedAsyncSelect
                        endpoint="masters/item-names/?is_active=true" value={draft} isDisabled={saving}
                        ariaLabel={`Planning Item Name for ${sourceLabels[row.kind]} ${reference}`}
                        placeholder="Select Planning Item Name…" portalMenu searchCacheScope={user?.id}
                        className="[&_.react-select__single-value]:w-fit [&_.react-select__single-value]:rounded-md [&_.react-select__single-value]:bg-muted [&_.react-select__single-value]:px-2"
                        onChange={(_, option: { data: ItemName } | null) => {
                            setDraft(option?.data ?? null);
                            setReviewId(null);
                            setCorrection(false);
                            setError("");
                        }}
                    />
                    <div className="mt-2 flex flex-wrap items-center gap-2">
                        <Button type="button" size="sm" variant="outline" disabled={!draft || saving} onClick={() => {
                            if (reviewId === draft?.id) void review.refetch();
                            else setReviewId(draft?.id ?? null);
                        }}>Review matching records</Button>
                        {draft && <Button type="button" size="sm" variant="ghost" disabled={saving} onClick={() => {
                            setDraft(null);
                            setReviewId(null);
                            setCorrection(false);
                            setError("");
                        }}>Clear selection</Button>}
                    </div>
                    {reviewId !== null && review.isFetching && <p role="status">Reviewing matching records…</p>}
                    {reviewId !== null && review.isError && <p role="alert">{errorDetail(review.error, "Could not review matching records.")}</p>}
                    {reviewId !== null && review.data && !review.isFetching && !review.isError && (
                        <div className="mt-2 space-y-2 text-sm">
                            <p>Eligible · BOE {review.data.eligible.boe} · Allotment {review.data.eligible.allotment} · Total {totalCount(review.data.eligible)}</p>
                            {totalCount(review.data.already_confirmed) > 0 &&
                                <p>Already confirmed · BOE {review.data.already_confirmed.boe} · Allotment {review.data.already_confirmed.allotment}</p>}
                            {totalCount(review.data.excluded) > 0 &&
                                <p>Excluded · BOE {review.data.excluded.boe} · Allotment {review.data.excluded.allotment}</p>}
                            <MatchingReferences matches={review.data.matches} />
                            <ConflictList conflicts={review.data.conflicts} />
                            {changedExisting && <label className="flex items-start gap-2">
                                <input type="checkbox" checked={correction} disabled={saving} onChange={(event) => setCorrection(event.target.checked)} />
                                Correct this record’s Planning Item Name from {row.planning_item.name}
                            </label>}
                            {correction && <p>{row.kind === "boe" ? "This BOE will be corrected and eligible linked allotments will be updated." : "Only this document will be corrected."}</p>}
                            <Button type="button" size="sm" disabled={operationPending || (!totalCount(review.data.eligible) && !correction)}
                                onClick={() => void confirm()}>
                                {saving ? "Confirming…" : correction ? "CONFIRM CORRECTION" : "CONFIRM & UPDATE ALL"}
                            </Button>
                        </div>
                    )}
                </> : itemNames(row.planning_item ? [row.planning_item] : [])}
                {!row.identity && <p className="text-xs text-muted-foreground">Add a Product Name or Item Name to the source document.</p>}
                {error && <p role="alert" className="text-xs text-destructive">{error}</p>}
            </td>
        </tr>
    );
}

function MatchingReferences({ matches }: { matches?: GroupReview["matches"] }) {
    if (!matches || !matches.boe.length && !matches.allotment.length) return null;
    return (
        <div>
            <p>Matching references (up to five per source)</p>
            <ul className="list-inside list-disc">
                {(["boe", "allotment"] as const).flatMap((kind) => matches[kind].map((match) =>
                    <li key={sourceKey({ kind, id: match.id })}>{sourceLabels[kind]} {match.number || match.id}</li>
                ))}
            </ul>
        </div>
    );
}

function ConflictList({ conflicts }: { conflicts: GroupConflict[] }) {
    const [visibleCount, setVisibleCount] = useState(25);
    if (!conflicts.length) return null;
    return <details>
        <summary className="cursor-pointer">{conflicts.length} conflicting {conflicts.length === 1 ? "record" : "records"}</summary>
        <ul className="list-inside list-disc">
            {conflicts.slice(0, visibleCount).map((conflict) => <li key={sourceKey(conflict)}>
                {sourceLabels[conflict.kind]} {conflict.number || conflict.id} · {conflict.planning_item.name}
            </li>)}
        </ul>
        {conflicts.length > visibleCount && <Button type="button" size="sm" variant="link"
            onClick={() => setVisibleCount((count) => count + 25)}>Show more conflicts</Button>}
    </details>;
}

function OperationalBulkEditor({ documents, clear, onConfirmed, operationPending, beginConfirmation, endConfirmation }: {
    documents: OperationalDocument[]; clear: () => void; onConfirmed: (result: BulkResult) => void;
    operationPending: boolean; beginConfirmation: () => boolean; endConfirmation: () => void;
}) {
    const { user } = useContext(AuthContext);
    const [draft, setDraft] = useState<ItemName | null>(null);
    const [review, setReview] = useState<{ documents: OperationalDocument[]; itemId: number; data: GroupReview } | null>(null);
    const [reviewing, setReviewing] = useState(false);
    const [error, setError] = useState("");
    const currentReview = review?.documents === documents && review.itemId === draft?.id ? review.data : null;

    async function reviewDocuments() {
        if (!draft || reviewing || operationPending) return;
        setReview(null);
        setError("");
        setReviewing(true);
        try {
            const { data } = await api.post<GroupReview>(`${approvalsPath}confirm-product/`, {
                bulk: true, documents, planning_item_id: draft.id, preview: true,
            });
            setReview({ documents, itemId: draft.id, data });
        } catch (failure) {
            setError(errorDetail(failure, "Could not review selected documents."));
        } finally {
            setReviewing(false);
        }
    }

    async function confirmDocuments() {
        if (!draft || !currentReview || !totalCount(currentReview.eligible) || !beginConfirmation()) return;
        setError("");
        try {
            const { data } = await api.post<BulkResult>(`${approvalsPath}confirm-product/`, {
                bulk: true, documents, planning_item_id: draft.id,
            });
            setReview(null);
            onConfirmed(data);
        } catch (failure) {
            setError(errorDetail(failure, "Could not update Planning Item Names. Try again."));
        } finally {
            endConfirmation();
        }
    }

    return (
        <section aria-label="Bulk Planning Item mapping" className="my-3 space-y-2 rounded-lg border border-border p-3 text-sm">
            <div className="flex items-center gap-2">
                <p>{documents.length.toLocaleString()} documents selected</p>
                <Button type="button" size="sm" variant="ghost" disabled={operationPending} onClick={clear}>Clear selected documents</Button>
            </div>
            <p>Eligible linked allotments are included when updating BOEs.</p>
            <div className="flex flex-wrap items-start gap-2">
                <div className="min-w-[230px]">
                    <DebouncedAsyncSelect endpoint="masters/item-names/?is_active=true" value={draft}
                        ariaLabel="Bulk Planning Item Name" placeholder="Select Planning Item Name…" portalMenu searchCacheScope={user?.id}
                        isDisabled={reviewing || operationPending}
                        onChange={(_, option: { data: ItemName } | null) => {
                            setDraft(option?.data ?? null);
                            setReview(null);
                            setError("");
                        }} />
                </div>
                <Button type="button" size="sm" variant="outline" disabled={!draft || reviewing || operationPending}
                        onClick={() => void reviewDocuments()}>Review selected documents</Button>
            </div>
            {reviewing && <p role="status">Reviewing selected documents…</p>}
            {error && <p role="alert">{error}</p>}
            {currentReview && (
                <div className="space-y-2">
                    <p>Eligible · BOE {currentReview.eligible.boe} · Allotment {currentReview.eligible.allotment} · Total {totalCount(currentReview.eligible)}</p>
                    {totalCount(currentReview.excluded) > 0 && <p>Excluded · {totalCount(currentReview.excluded)}</p>}
                    <MatchingReferences matches={currentReview.matches} />
                    <ConflictList conflicts={currentReview.conflicts} />
                    <Button type="button" size="sm" disabled={operationPending || !totalCount(currentReview.eligible)}
                            onClick={() => void confirmDocuments()}>Confirm bulk update</Button>
                </div>
            )}
        </section>
    );
}

function MappingQueue({ tab, active }: { tab: Tab; active: boolean }) {
    const { user } = useContext(AuthContext);
    const queryClient = useQueryClient();
    const [hsn, setHsn] = useState("");
    const [searchParams] = useSearchParams();
    const [search, setSearch] = useState(() => (searchParams.get("q") ?? "").slice(0, 200));
    const [sion, setSion] = useState(() => (searchParams.get("sion") ?? "").trim().slice(0, 20));
    const [activeOnly, setActiveOnly] = useState(true); // always starts on: only licences that have not expired
    const [page, setPage] = useState(1);
    const [pageSize, setPageSize] = useState(25);
    const [feedback, setFeedback] = useState("");
    const [feedbackWarning, setFeedbackWarning] = useState(false);
    const [groupConflicts, setGroupConflicts] = useState<GroupConflict[]>([]);
    const [selectedDocuments, setSelectedDocuments] = useState<OperationalDocument[]>([]);
    const [selectingMatches, setSelectingMatches] = useState(false);
    const selectionRequest = useRef<AbortController | null>(null);
    const [operationPending, setOperationPending] = useState(false);
    const operationalLock = useRef(false);
    const scope = [queryPrefix, user?.id] as const;
    const queryKey = [...scope, tab, "pending", search, hsn, sion, activeOnly, page, pageSize] as const;
    const result = useQuery({
        queryKey,
        enabled: active,
        queryFn: async ({ signal }) => {
            const { data } = await api.get<MappingPage>(approvalsPath, {
                signal, params: { view: "workspace", tab, q: search, ...(hsn ? { hsn } : {}), ...(tab === "import" && sion ? { sion } : {}), ...(tab === "import" && activeOnly ? { active_only: true } : {}),
                    ...(tab === "operational" ? { state: "pending" } : { unified: true }), offset: (page - 1) * pageSize, limit: pageSize },
            });
            if (!signal.aborted) queryClient.setQueryData([...scope, "counts"], data.counts);
            return data;
        },
        refetchOnWindowFocus: false,
    });
    const total = result.data?.total ?? 0;
    const pages = Math.max(page, Math.ceil(total / pageSize));
    const canSelect = tab === "operational" && !!result.data?.can_apply;
    const headings = tab === "import" ? importHeadings : operationalHeadings;
    const pageDocuments = canSelect ? (result.data?.rows as OperationalRow[]).filter((row) => row.identity) : [];
    const selectedKeys = new Set(selectedDocuments.map((row) => sourceKey({ kind: row.kind, id: row.document_id })));
    const pageSelected = pageDocuments.length > 0 && pageDocuments.every((row) => selectedKeys.has(sourceKey(row)));

    async function selectMatchingDocuments() {
        if (selectionRequest.current || operationPending) return;
        const request = new AbortController();
        selectionRequest.current = request;
        setSelectingMatches(true);
        try {
            const { data } = await api.get<{ documents: OperationalDocument[] }>(approvalsPath, {
                params: { view: "workspace", tab: "operational", q: search, select_matching: true },
                signal: request.signal,
            });
            if (!request.signal.aborted) {
                setSelectedDocuments(data.documents);
                if (!data.documents.length) {
                    setFeedback("No pending documents with a product name match this search.");
                    setFeedbackWarning(false);
                }
            }
        } catch (failure) {
            if (!request.signal.aborted) {
                setFeedback(errorDetail(failure, "Could not select matching documents. Try again."));
                setFeedbackWarning(true);
            }
        } finally {
            if (selectionRequest.current === request) {
                selectionRequest.current = null;
                setSelectingMatches(false);
            }
        }
    }

    function toggleDocuments(rows: OperationalRow[], checked: boolean) {
        const rowKeys = new Set(rows.map(sourceKey));
        setSelectedDocuments((current) => {
            if (!checked) return current.filter((row) => !rowKeys.has(sourceKey({ kind: row.kind, id: row.document_id })));
            const existing = new Set(current.map((row) => sourceKey({ kind: row.kind, id: row.document_id })));
            const added = rows.flatMap((row) => !existing.has(sourceKey(row)) && row.product_name ? [{
                kind: row.kind, document_id: row.document_id, product_name: row.product_name,
            }] : []);
            return [...current, ...added];
        });
    }
    const label = tab === "import" ? "Product mappings" : "BOE & Allotment product mapping";

    async function confirmed(counts: Counts, message: string, resolved: string[], reconcile: boolean, warning: boolean) {
        setFeedbackWarning(warning);
        setFeedback(message);
        queryClient.setQueryData<Counts>([...scope, "counts"], (current) => ({ ...current, import: counts.import }));
        if (resolved.length) {
            await queryClient.cancelQueries({ queryKey: [...scope, tab], predicate: (query) => query.state.data !== undefined });
            const keys = new Set(resolved);
            queryClient.setQueriesData<MappingPage>({ queryKey: [...scope, tab] }, (cached) => {
                if (!cached) return cached;
                const rows = cached.rows.filter((row) => !("key" in row) || !keys.has(row.key)).map((row) =>
                    "related" in row ? { ...row, related: row.related.filter((candidate) => !keys.has(candidate.key)) } : row);
                const removed = cached.rows.length - rows.length;
                return { ...cached, rows, total: cached.total - removed };
            });
        }
        void queryClient.invalidateQueries({ queryKey: [...scope, tab], refetchType: "none" });
        void queryClient.invalidateQueries({ queryKey: [...scope, "operational"], refetchType: "none" });
        if (reconcile) await queryClient.refetchQueries({ queryKey, exact: true, type: "active" });
    }

    function beginOperationalConfirmation() {
        if (operationalLock.current) return false;
        operationalLock.current = true;
        setOperationPending(true);
        return true;
    }

    function endOperationalConfirmation() {
        operationalLock.current = false;
        setOperationPending(false);
    }

    function operationalConfirmed(batch: BulkResult) {
        const removed = totalCount(batch.removed_pending);
        const affected = new Set([
            ...batch.affected_ids.boe.map((id) => sourceKey({ kind: "boe", id })),
            ...batch.affected_ids.allotment.map((id) => sourceKey({ kind: "allotment", id })),
        ]);
        const conflicts = new Set(batch.conflicts.map(sourceKey));
        queryClient.setQueryData<Counts>([...scope, "counts"], (counts) => counts && ({
            ...counts, boe: Math.max(0, counts.boe - batch.removed_pending.boe),
            allotment: Math.max(0, counts.allotment - batch.removed_pending.allotment),
        }));
        // Protect populated cache pages from in-flight refetches while allowing
        // a newly opened search or page to finish its initial load.
        void queryClient.cancelQueries({ queryKey: [...scope, tab], predicate: (query) => query.state.data !== undefined });
        for (const [key, cached] of queryClient.getQueriesData<MappingPage>({ queryKey: [...scope, tab, "pending"] })) {
            if (!cached) continue;
            const rows = (cached.rows as OperationalRow[]).filter((row) => !affected.has(sourceKey(row))).map((row) =>
                conflicts.has(sourceKey(row)) ? { ...row, status: "CONFLICT" as const } : row);
            const removedFromTotal = key[4] || key[5] ? cached.rows.length - rows.length : removed;
            queryClient.setQueryData(key, { ...cached, rows, total: Math.max(0, cached.total - removedFromTotal) });
        }
        setSelectedDocuments((current) => current.filter((row) => !affected.has(sourceKey({ kind: row.kind, id: row.document_id }))));
        void queryClient.invalidateQueries({ queryKey: [...scope, tab], refetchType: "none" });
        void queryClient.invalidateQueries({ queryKey: [...scope, "group-review"], refetchType: "none" });
        setGroupConflicts(batch.conflicts);
        setFeedback(`Planning Item Names updated · BOE ${batch.updated.boe} · Allotment ${batch.updated.allotment} · Total ${totalCount(batch.updated)}`
            + (totalCount(batch.excluded) ? ` · Excluded ${totalCount(batch.excluded)}` : "")
            + (totalCount(batch.already_confirmed) ? ` · Already confirmed ${totalCount(batch.already_confirmed)}` : ""));
    }

    return (
        <div className="min-w-0">
            <WorkspaceToolbar
                search={<SearchInput label={tab === "import" ? "Search descriptions, HSN or licence" : "Search product names or references"}
                                     value={search} onChange={(value) => { selectionRequest.current?.abort(); setSearch(value); setPage(1); }}
                                     placeholder={tab === "import" ? "Search description, HSN or licence" : "Search product name or reference"} />}
                actions={canSelect && total > 0 && (
                    <Button type="button" size="sm" variant="outline"
                            disabled={selectingMatches || operationPending || result.isFetching}
                            onClick={() => void selectMatchingDocuments()}>
                        {selectingMatches ? "Selecting documents…" : "Select all matching documents"}
                    </Button>
                )}
                activeFilterCount={(hsn ? 1 : 0) + (sion ? 1 : 0)}
                filters={tab === "import" && <>
                    <SearchInput label="Exact HSN code" placeholder="Exact HSN code"
                                 value={hsn} onChange={(value) => { setHsn(value.trim().slice(0, 20)); setPage(1); }} />
                    <SearchInput label="Norm (SION)" placeholder="Norm (SION), e.g. A3627"
                                 value={sion} onChange={(value) => { setSion(value.trim().slice(0, 20)); setPage(1); }} />
                </>}
            />
            {tab === "import" && (
                <label className="my-2 flex items-center gap-2 text-sm">
                    <Switch checked={activeOnly} onCheckedChange={(on) => { setActiveOnly(on); setPage(1); }} aria-label="Active licences only" />
                    Active licences only <span className="text-muted-foreground">(not expired)</span>
                </label>
            )}
            {feedback && <p role={feedbackWarning ? "alert" : "status"} className="my-2 text-sm">{feedback}</p>}
            <ConflictList conflicts={groupConflicts} />
            {canSelect && selectedDocuments.length > 0 && (
                <OperationalBulkEditor documents={selectedDocuments} clear={() => setSelectedDocuments([])} onConfirmed={operationalConfirmed}
                    operationPending={operationPending || selectingMatches} beginConfirmation={beginOperationalConfirmation} endConfirmation={endOperationalConfirmation} />
            )}
            {result.isPending ? <p role="status" className="p-4 text-sm text-muted-foreground">Loading pending records…</p> :
                result.isError && !result.data ? (
                    <div role="alert" className="flex items-center gap-3 rounded-lg border border-border bg-card p-4 text-sm">
                        Could not load pending records.
                        <Button type="button" size="sm" variant="outline" onClick={() => void result.refetch()}>Retry</Button>
                    </div>
                ) : (
                    <>
                        {result.isRefetchError && (
                            <div role="alert" className="p-2 text-sm">
                                Could not update pending records.
                                <Button type="button" size="sm" variant="outline" onClick={() => void result.refetch()}>Retry</Button>
                            </div>
                        )}
                        <div role="region" aria-label={`Scrollable ${label.toLowerCase()}`} tabIndex={0}
                             className="app-data-table max-h-[70vh] overflow-auto rounded-lg border border-border/70 bg-card">
                            <table aria-label={label} className={`table table-hover w-full text-sm ${tab === "import" ? "min-w-[780px] table-fixed" : "min-w-[1100px]"}`}>
                                {tab === "import" && <colgroup><col className="w-[40%]" /><col className="w-[12%]" /><col className="w-[12%]" /><col className="w-[36%]" /></colgroup>}
                                <thead className="sticky top-0 z-10"><tr>
                                    {canSelect && <th scope="col"><input type="checkbox" aria-label="Select documents on this page"
                                        checked={pageSelected} disabled={operationPending || selectingMatches || !pageDocuments.length}
                                        onChange={(event) => toggleDocuments(pageDocuments, event.target.checked)} /></th>}
                                    {headings.map((heading) => <th scope="col" key={heading}>{heading}</th>)}
                                </tr></thead>
                                <tbody>
                                    {!result.data?.rows.length && <tr><td colSpan={headings.length + Number(canSelect)}><EmptyState size="page" title="No pending records found" /></td></tr>}
                                    {tab === "import"
                                        ? (result.data?.rows as MappingRow[] | undefined)?.map((row) => (
                                            <MappingRowEditor key={`${row.key}:${row.source_id}:${row.source_revision}`} row={row} canApply={!!result.data?.can_apply} onConfirmed={confirmed} />
                                        ))
                                        : (result.data?.rows as OperationalRow[] | undefined)?.map((row) => (
                                            <OperationalRowEditor key={`${sourceKey(row)}:${row.product_name}:${row.planning_item?.id}`} row={row} canApply={!!result.data?.can_apply}
                                                onConfirmed={operationalConfirmed} operationPending={operationPending || selectingMatches}
                                                selected={selectedKeys.has(sourceKey(row))}
                                                toggleSelection={(document) => toggleDocuments([document], !selectedKeys.has(sourceKey(document)))}
                                                beginConfirmation={beginOperationalConfirmation} endConfirmation={endOperationalConfirmation} />
                                        ))}
                                </tbody>
                            </table>
                        </div>
                        <DataPagination currentPage={page} totalPages={pages} pageSize={pageSize} totalItems={total}
                                        hasNext={page < pages} hasPrevious={page > 1} onPageChange={setPage}
                                        onPageSizeChange={(size) => { setPageSize(size); setPage(1); }} />
                    </>
                )}
        </div>
    );
}

export default function ProductMappingWorkspace() {
    const { user } = useContext(AuthContext);
    const [params] = useSearchParams();
    const [tab, setTab] = useState<Tab>(params.get("tab") === "operational" ? "operational" : "import");
    const counts = useQuery<Counts>({ queryKey: [queryPrefix, user?.id, "counts"], queryFn: skipToken });
    return (
        <div className="min-w-0 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
                <WorkspaceTitle title="Product Mapping" />
                <Button asChild variant="outline" size="sm"><Link to="/mapping/bulk">Bulk Product Mapping</Link></Button>
            </div>
            <Tabs value={tab} onValueChange={(value) => setTab(value as Tab)}>
                <div className="mb-3 overflow-x-auto">
                    <TabsList aria-label="Mapping sources">
                        {tabs.map(([id, label]) => (
                            <TabsTrigger key={id} value={id}>
                                {label}{counts.data && ` (${(id === "import" ? counts.data.import : totalCount(counts.data)).toLocaleString()})`}
                            </TabsTrigger>
                        ))}
                    </TabsList>
                </div>
                {tab === "operational" && counts.data && <p className="mb-2 text-sm text-muted-foreground">
                    Pending · BOE {counts.data.boe.toLocaleString()} · Allotment {counts.data.allotment.toLocaleString()}
                </p>}
                {tabs.map(([id]) => (
                    <TabsContent key={id} value={id} forceMount hidden={id !== tab}>
                        <MappingQueue tab={id} active={id === tab} />
                    </TabsContent>
                ))}
            </Tabs>
        </div>
    );
}
