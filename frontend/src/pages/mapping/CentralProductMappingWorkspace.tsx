import { useContext, useRef, useState } from "react";
import { skipToken, useQuery, useQueryClient } from "@tanstack/react-query";
import api from "@/api/axios";
import DataPagination from "@/components/DataPagination";
import DebouncedAsyncSelect from "@/components/DebouncedAsyncSelect";
import { EmptyState, SearchInput } from "@/components/shared";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { WorkspaceTitle, WorkspaceToolbar } from "@/components/workspace/WorkspaceToolbar";
import { AuthContext } from "@/context/AuthContext";

const approvalsPath = "item-pivot/matching/item-name-mapping/import/approvals/";
const queryPrefix = "product-mapping-workspace";
const tabs = [
    ["import", "Licence Import Item"],
    ["boe", "BOE"],
    ["allotment", "Allotment"],
] as const;
type Tab = typeof tabs[number][0];
type OperationalTab = Exclude<Tab, "import">;
type Counts = Record<Tab, number>;
type ItemName = { id: number; name: string };
type ImportIdentity = {
    key: string; source_id: number; source_revision: number; description: string; hsn: string; sions: string[];
    licences: string[]; occurrences: number; mixed: boolean; version: number; pending: boolean; reapproval: boolean;
    reapproval_sources?: { id: number; revision: number }[];
};
type Candidate = ImportIdentity & { similarity: number; approved: boolean; items?: ItemName[] };
type MappingRow = ImportIdentity & { items: ItemName[]; related: Candidate[]; suggested_items?: ItemName[] };
type OperationalRow = {
    id: number; document_id: number; import_item_id: number | null; source_revision: number | null;
    number: string; date: string | null; licence_number: string; serial_number: number | null;
    hsn: string; description: string; items: ItemName[]; status: "NEEDS_MAPPING" | "CONFLICT" | "PENDING" | "CONFIRMED";
    approval_id: number | null; approval_version: number | null;
    qty: number | string | null; cif_inr: number | string | null; cif_fc: number | string | null;
};
type MappingPage = {
    rows: (MappingRow | OperationalRow)[]; total: number; can_apply: boolean; counts: Counts;
};
type SaveResult = {
    conflicts: number; overridden: number; applied: number; counts: Counts; confirmed_keys: string[];
};
type ConfirmResult = { row: OperationalRow; counts: Counts };
type OnConfirmed = (counts: Counts, message: string, resolved: (string | number)[]) => Promise<void>;
const importHeadings = ["ORIGINAL ITEM DESCRIPTION", "HSN", "SION", "SELECT ITEM NAME"];
const operationalHeadings = {
    boe: ["BOE NUMBER", "BOE DATE", "LICENCE NUMBER", "SERIAL NUMBER", "HSN", "ORIGINAL ITEM DESCRIPTION",
        "APPROVED ITEM NAME", "MAPPING STATUS", "ACTION"],
    allotment: ["LICENCE NUMBER", "ALLOTMENT REFERENCE", "ALLOTMENT DATE", "HSN", "ORIGINAL ITEM DESCRIPTION",
        "APPROVED ITEM NAME", "QUANTITY", "CIF (INR)", "CIF (FC)", "MAPPING STATUS", "ACTION"],
};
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
    const [excluded, setExcluded] = useState<string[]>([]); // similar descriptions are included by default
    const [saving, setSaving] = useState(false);
    const [error, setError] = useState("");
    const locked = useRef(false);
    const candidates = row.related;
    const hasDescription = !!row.description.trim();
    const isEligible = (candidate: Candidate) => candidate.pending && (!candidate.approved || candidate.reapproval)
        && !candidate.mixed && candidate.hsn === row.hsn;
    const selectedCandidates = candidates.filter((candidate) => !excluded.includes(candidate.key) && isEligible(candidate)).slice(0, 10);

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
            await onConfirmed(data.counts, unresolved
                ? `Mapping confirmed. ${data.applied} updated, ${data.conflicts} conflicts, ${data.overridden} overrides.`
                : `Mapping confirmed. ${data.applied} import items updated.`, unresolved ? [] : data.confirmed_keys);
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
                    {row.occurrences} {row.occurrences === 1 ? "occurrence" : "occurrences"}
                    <LicenceReferences licences={row.licences} />
                </div>
                {row.mixed && <Badge variant="outline">Mapping conflict</Badge>}
                {row.reapproval && <Badge variant="outline">Source changed · reapproval required</Badge>}
                {candidates.length > 0 && (
                    <details className="mt-2 text-xs">
                        <summary className="cursor-pointer font-medium">Similar descriptions ({candidates.length})</summary>
                        <ul className="mt-2 space-y-2">
                            {candidates.map((candidate) => {
                                const selected = selectedCandidates.some((c) => c.key === candidate.key);
                                const differentHsn = candidate.hsn !== row.hsn;
                                return (
                                    <li key={candidate.key} className="rounded border p-2">
                                        <div>{candidate.description}</div>
                                        <div className="text-muted-foreground">
                                            {candidate.similarity}% similar · HSN {candidate.hsn || "—"} · SION {candidate.sions.join(", ") || "—"}
                                            {" · "}{candidate.occurrences} {candidate.occurrences === 1 ? "occurrence" : "occurrences"}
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
                                                    onChange={(event) => setExcluded((keys) => event.target.checked
                                                        ? keys.filter((key) => key !== candidate.key) : [...keys, candidate.key])} />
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
                                value={initialItems[0] ?? null} isDisabled={saving || !hasDescription} searchCacheScope={user?.id}
                                ariaLabel={`Select Item Names for ${row.description} (${row.hsn || "no HSN"})`}
                                placeholder="Search Item Names…"
                                onChange={(value: unknown) => {
                                    setDraft(value == null ? [] : [Number(value)]);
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
                {!!row.suggested_items?.length && <div className="mt-1 text-xs text-muted-foreground">
                    Suggested Item Name {itemNames(row.suggested_items)}
                </div>}
                {error && <p role="alert" className="mt-1 text-xs text-destructive">{error}</p>}
            </td>
        </tr>
    );
}

function OperationalRowEditor({ row, tab, canApply, onConfirmed, openImport }: {
    row: OperationalRow; tab: OperationalTab; canApply: boolean; onConfirmed: OnConfirmed; openImport: () => void;
}) {
    const [saving, setSaving] = useState(false);
    const [error, setError] = useState("");
    const locked = useRef(false);
    const needsMapping = row.status === "NEEDS_MAPPING" || row.status === "CONFLICT";

    async function confirm() {
        if (!canApply || locked.current || row.status !== "PENDING") return;
        locked.current = true;
        setSaving(true);
        setError("");
        try {
            const { data } = await api.post<ConfirmResult>(`${approvalsPath}confirm-product/`, {
                kind: tab, row_id: row.id, approval_id: row.approval_id, approval_version: row.approval_version,
                document_id: row.document_id, import_item_id: row.import_item_id, source_revision: row.source_revision,
            });
            await onConfirmed(data.counts, `Product identification confirmed for ${data.row.number || row.number}.`, [row.id]);
        } catch (failure) {
            setError(errorDetail(failure, "Could not confirm product identification. Try again."));
        } finally {
            locked.current = false;
            setSaving(false);
        }
    }

    return (
        <tr>
            {tab === "allotment" && <td>{row.licence_number || "—"}</td>}
            <td>{row.number || "—"}</td>
            <td>{row.date || "—"}</td>
            {tab === "boe" && <><td>{row.licence_number || "—"}</td><td>{row.serial_number ?? "—"}</td></>}
            <td>{row.hsn || "—"}</td>
            <td className="whitespace-normal break-words">{row.description || "—"}</td>
            <td>{itemNames(row.items)}</td>
            {tab === "allotment" && <><td>{row.qty ?? "—"}</td><td>{row.cif_inr ?? "—"}</td><td>{row.cif_fc ?? "—"}</td></>}
            <td><Badge variant="outline">{statusLabels[row.status]}</Badge></td>
            <td>
                {needsMapping && <Button type="button" size="sm" variant="link" onClick={openImport}>Review import mapping</Button>}
                {canApply && row.status === "PENDING" && (
                    <Button type="button" size="sm" variant="outline" disabled={saving} onClick={() => void confirm()}>
                        {saving ? "Confirming…" : "CONFIRM"}
                    </Button>
                )}
                {error && <p role="alert" className="text-xs text-destructive">{error}</p>}
            </td>
        </tr>
    );
}

function MappingQueue({ tab, active, openImport }: { tab: Tab; active: boolean; openImport: () => void }) {
    const { user } = useContext(AuthContext);
    const queryClient = useQueryClient();
    const [search, setSearch] = useState("");
    const [hsn, setHsn] = useState("");
    const [page, setPage] = useState(1);
    const [pageSize, setPageSize] = useState(25);
    const [feedback, setFeedback] = useState("");
    const scope = [queryPrefix, user?.id] as const;
    const queryKey = [...scope, tab, search, hsn, page, pageSize] as const;
    const result = useQuery({
        queryKey,
        enabled: active,
        queryFn: async ({ signal }) => {
            const { data } = await api.get<MappingPage>(approvalsPath, {
                signal, params: { view: "workspace", tab, q: search, ...(hsn ? { hsn } : {}), offset: (page - 1) * pageSize, limit: pageSize },
            });
            if (!signal.aborted) queryClient.setQueryData([...scope, "counts"], data.counts);
            return data;
        },
        refetchOnWindowFocus: false,
    });
    const total = result.data?.total ?? 0;
    const pages = Math.max(page, Math.ceil(total / pageSize));
    const headings = tab === "import" ? importHeadings : operationalHeadings[tab];
    const label = tab === "import" ? "Product mappings" : tab === "boe" ? "BOE product identification" : "Allotment product identification";

    async function confirmed(counts: Counts, message: string, resolved: (string | number)[]) {
        setFeedback(message);
        queryClient.setQueryData([...scope, "counts"], counts);
        if (resolved.length) {
            const keys = new Set(resolved);
            queryClient.setQueriesData<MappingPage>({ queryKey: [...scope, tab] }, (cached) => {
                if (!cached) return cached;
                const rows = cached.rows.filter((row) => !keys.has("key" in row ? row.key : row.id));
                const removed = cached.rows.length - rows.length;
                return removed ? { ...cached, rows, total: cached.total - removed } : cached;
            });
        }
        void queryClient.invalidateQueries({ queryKey: [...scope, tab], refetchType: "none" });
        if (tab === "import") {
            for (const relatedTab of ["boe", "allotment"]) {
                void queryClient.invalidateQueries({ queryKey: [...scope, relatedTab], refetchType: "none" });
            }
        }
        await queryClient.refetchQueries({ queryKey: [ ...scope, tab ], type: "active" });
    }

    return (
        <div className="min-w-0">
            <WorkspaceToolbar
                search={<SearchInput label={tab === "import" ? "Search descriptions, HSN or licence" : "Search product identification"}
                                     value={search} onChange={(value) => { setSearch(value.slice(0, 200)); setPage(1); }}
                                     placeholder={tab === "import" ? "Search description, HSN or licence" : "Search reference, description or HSN"} />}
                activeFilterCount={hsn ? 1 : 0}
                filters={<SearchInput label="Exact HSN code" placeholder="Exact HSN code"
                                      value={hsn} onChange={(value) => { setHsn(value.trim().slice(0, 20)); setPage(1); }} />}
            />
            {feedback && <p role="status" className="my-2 text-sm">{feedback}</p>}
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
                                <thead className="sticky top-0 z-10"><tr>{headings.map((heading) => <th scope="col" key={heading}>{heading}</th>)}</tr></thead>
                                <tbody>
                                    {!result.data?.rows.length && <tr><td colSpan={headings.length}><EmptyState size="page" title="No pending records found" /></td></tr>}
                                    {tab === "import"
                                        ? (result.data?.rows as MappingRow[] | undefined)?.map((row) => (
                                            <MappingRowEditor key={`${row.key}:${row.source_id}:${row.source_revision}`} row={row} canApply={!!result.data?.can_apply} onConfirmed={confirmed} />
                                        ))
                                        : (result.data?.rows as OperationalRow[] | undefined)?.map((row) => (
                                            <OperationalRowEditor key={row.id} row={row} tab={tab} canApply={!!result.data?.can_apply}
                                                onConfirmed={confirmed} openImport={openImport} />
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

export default function CentralProductMappingWorkspace() {
    const { user } = useContext(AuthContext);
    const [tab, setTab] = useState<Tab>("import");
    const counts = useQuery<Counts>({ queryKey: [queryPrefix, user?.id, "counts"], queryFn: skipToken });
    return (
        <div className="min-w-0 space-y-3">
            <WorkspaceTitle title="Product Mapping" />
            <Tabs value={tab} onValueChange={(value) => setTab(value as Tab)}>
                <div className="mb-3 overflow-x-auto">
                    <TabsList aria-label="Mapping sources">
                        {tabs.map(([id, label]) => (
                            <TabsTrigger key={id} value={id}>{label}{counts.data && ` (${counts.data[id].toLocaleString()})`}</TabsTrigger>
                        ))}
                    </TabsList>
                </div>
                {tabs.map(([id]) => (
                    <TabsContent key={id} value={id} forceMount hidden={id !== tab}>
                        <MappingQueue tab={id} active={id === tab} openImport={() => setTab("import")} />
                    </TabsContent>
                ))}
            </Tabs>
        </div>
    );
}
