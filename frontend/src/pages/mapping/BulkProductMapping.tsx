import { useContext, useEffect, useRef, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import api from "@/api/axios";
import DataPagination from "@/components/DataPagination";
import DebouncedAsyncSelect from "@/components/DebouncedAsyncSelect";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { WorkspaceTitle } from "@/components/workspace/WorkspaceToolbar";
import { AuthContext } from "@/context/AuthContext";

const base = "item-pivot/matching/item-name-mapping/import/rule-bulk/";
const operators = {
    contains: "Contains",
    not_contains: "Does not contain",
    equals: "Equals",
    starts_with: "Starts with",
    ends_with: "Ends with",
} as const;
const labels = {
    PENDING: "Pending",
    APPROVED: "Approved",
    CONFLICT: "Mapping conflict",
    OVERRIDE: "Protected override",
    REAPPROVAL: "Reapproval required",
    CLEARED: "Approved clear",
} as const;
const headings = ["SR NO", "LICENCE NUMBER", "ORIGINAL PRODUCT DESCRIPTION", "HSN CODE", "SION", "EXISTING ITEM NAME", "MAPPING STATUS"];
type Condition = { operator: keyof typeof operators; value: string };
const hsnOperators = { equals: "Equals", starts_with: "Starts with", not_starts_with: "Does not start with" } as const;
type HsnOperator = keyof typeof hsnOperators;
type Rule = { logic: "and" | "or"; conditions: Condition[]; hsns: string[]; norms?: string[]; hsn_operator?: HsnOperator };
type Item = { id: number; name: string };
type Row = {
    id: number; serial_number: number | null; licence_number: string; description: string;
    hsn: string; sions: string[]; items: Item[]; approved_items?: Item[]; status: keyof typeof labels; duplicate_count: number;
};
type Page = { snapshot: string; total: number; rows: Row[]; offset: number; limit: number; can_apply: boolean };
type Match = { snapshot: string; total: number; limit: number; canApply: boolean; rule: Rule };
type Selection = { mode: "selected" | "all"; ids: Set<number>; excluded: Set<number> };
type ApplyRequest = {
    snapshot: string; mode: Selection["mode"]; ids: number[]; excluded_ids: number[];
    item_ids: number[]; request_id: string;
};
type Issue = { id: number; reason: string };
type Receipt = {
    status: "QUEUED" | "PROCESSING" | "COMPLETED" | "FAILED"; request_id: string;
    updated_ids: number[]; approved_ids: number[]; unchanged_ids: number[];
    excluded: Issue[]; failed: Issue[]; item: Item; items?: Item[]; hidden_ids?: number[]; batch_count?: number; completed_batches?: number; error?: string;
};

const emptySelection = (): Selection => ({ mode: "selected", ids: new Set(), excluded: new Set() });
const count = (value: number) => value.toLocaleString();
const active = (status?: Receipt["status"]) => status === "QUEUED" || status === "PROCESSING";
const isSelected = (selection: Selection, id: number) =>
    selection.mode === "all" ? !selection.excluded.has(id) : selection.ids.has(id);

function errorMessage(error: unknown, fallback: string) {
    const detail = (error as { response?: { data?: { detail?: unknown } } }).response?.data?.detail;
    return typeof detail === "string" ? detail : fallback;
}

function Summary({ rule }: { rule: Rule }) {
    const conditions = rule.conditions.map(({ operator, value }) => `${operators[operator]} “${value}”`);
    const description = conditions.length ? `Description (${conditions.join(` ${rule.logic.toUpperCase()} `)})` : "";
    const hsn = rule.hsns.length ? `HSN ${hsnOperators[rule.hsn_operator ?? "equals"].toLowerCase()} (${rule.hsns.join(" OR ")})` : "";
    const norms = rule.norms?.length ? `SION (${rule.norms.join(" OR ")})` : "";
    return <>{[description, hsn, norms].filter(Boolean).join(" AND ") || "Add a description condition, HSN code, or SION norm."}</>;
}

function Issues({ title, items }: { title: string; items: Issue[] }) {
    if (!items.length) return null;
    return (
        <details className="text-sm">
            <summary className="cursor-pointer">{title} ({count(items.length)})</summary>
            <ul className="mt-1 list-inside list-disc">
                {items.slice(0, 25).map((issue) => <li key={issue.id}>Import item #{issue.id} · {issue.reason}</li>)}
            </ul>
            {items.length > 25 && <p>Showing the first 25 records.</p>}
        </details>
    );
}

export default function BulkProductMapping() {
    const { user } = useContext(AuthContext);
    const queryClient = useQueryClient();
    const nextCondition = useRef(1);
    const [conditions, setConditions] = useState<(Condition & { id: number })[]>([{ id: 0, operator: "contains", value: "" }]);
    const [logic, setLogic] = useState<Rule["logic"]>("and");
    const [hsnInput, setHsnInput] = useState("");
    const [hsnOperator, setHsnOperator] = useState<HsnOperator>("equals");
    const hsnPrefix = hsnOperator !== "equals";
    const [hsns, setHsns] = useState<string[]>([]);
    const [norms, setNorms] = useState<{ id: number; norm_class: string }[]>([]);
    const [ruleError, setRuleError] = useState("");
    const [hiddenIds, setHiddenIds] = useState<Set<number>>(new Set());
    const [match, setMatch] = useState<Match | null>(null);
    const [page, setPage] = useState(1);
    const [selection, setSelection] = useState(emptySelection);
    const [items, setItems] = useState<Item[]>([]);
    const [requestId, setRequestId] = useState<string | null>(null);
    const applyLock = useRef(false);
    const retryRequest = useRef<ApplyRequest | null>(null);
    const reconciled = useRef<string | null>(null);
    const draftRule = { logic, conditions: conditions.flatMap(({ operator, value }) => {
        const normalized = value.trim().replace(/\s+/g, " ");
        return normalized ? [{ operator, value: normalized }] : [];
    }), hsns, ...(norms.length ? { norms: norms.map((norm) => norm.norm_class) } : {}), ...(hsnPrefix ? { hsn_operator: hsnOperator } : {}) };

    const search = useMutation({
        mutationFn: async (rule: Rule) => (await api.post<Page>(`${base}search/`, rule)).data,
        onSuccess: (data, rule) => {
            queryClient.setQueryData(["rule-mapping", user?.id, data.snapshot, 0], data);
            setHiddenIds(new Set());
            setMatch({ snapshot: data.snapshot, total: data.total, limit: data.limit, canApply: data.can_apply, rule });
            setPage(1);
            setSelection(emptySelection());
            setRequestId(null);
            retryRequest.current = null;
            apply.reset();
        },
    });
    const offset = match ? (page - 1) * match.limit : 0;
    const pageData = useQuery({
        queryKey: ["rule-mapping", user?.id, match?.snapshot, offset],
        enabled: !!match,
        staleTime: Infinity,
        queryFn: async ({ signal }) => (await api.get<Page>(`${base}search/`, {
            params: { snapshot: match?.snapshot, offset }, signal,
        })).data,
    });
    const apply = useMutation({
        mutationFn: async (body: ApplyRequest) => (await api.post<Receipt>(`${base}apply/`, body)).data,
        onSuccess: (data, body) => {
            queryClient.setQueryData(["rule-mapping-receipt", user?.id, body.request_id], data);
            setRequestId(body.request_id);
            retryRequest.current = null;
        },
        onSettled: () => { applyLock.current = false; },
    });
    const receipt = useQuery({
        queryKey: ["rule-mapping-receipt", user?.id, requestId],
        enabled: !!requestId,
        queryFn: async ({ signal }) => (await api.get<Receipt>(`${base}apply/`, {
            params: { request_id: requestId }, signal,
        })).data,
        refetchInterval: (query) => active(query.state.data?.status) ? 1500 : false,
        staleTime: Infinity,
        retry: false,
    });
    const outcome = receipt.data;
    useEffect(() => {
        if (!match || !outcome || active(outcome.status) || reconciled.current === outcome.request_id) return;
        reconciled.current = outcome.request_id;
        const approved = new Set(outcome.hidden_ids ?? outcome.approved_ids);
        if (!approved.size) return;
        setHiddenIds((previous) => new Set([...previous, ...approved]));
        setSelection((current) => ({
            ...current,
            ids: new Set([...current.ids].filter((id) => !approved.has(id))),
            excluded: new Set([...current.excluded].filter((id) => !approved.has(id))),
        }));
        queryClient.setQueriesData<Page>({ queryKey: ["rule-mapping", user?.id, match.snapshot] }, (data) => data && ({
            ...data,
            rows: data.rows.filter((row) => !approved.has(row.id)),
        }));
        void queryClient.invalidateQueries({ queryKey: ["product-mapping-workspace", user?.id], refetchType: "none" });
    }, [match, outcome, queryClient, user?.id]);

    function addHsn() {
        const entered = hsnInput.split(/[\s,;]+/).filter(Boolean);
        const combined = [...new Set([...hsns, ...entered])];
        const pattern = hsnPrefix ? /^[0-9]{1,8}$/ : /^(?:[0-9]{4}|[0-9]{6}|[0-9]{8})$/;
        if (combined.some((code) => !pattern.test(code))) {
            setRuleError(hsnPrefix ? "Each HSN prefix must contain 1 to 8 digits." : "Each HSN code must contain 4, 6, or 8 digits.");
            return null;
        }
        if (combined.length > 100) {
            setRuleError("Add up to 100 HSN codes.");
            return null;
        }
        setHsns(combined);
        setHsnInput("");
        setRuleError("");
        return combined;
    }

    function find(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (busy || search.isPending) return;
        const codes = addHsn();
        if (!codes) return;
        if (!codes.length && !draftRule.conditions.length && !norms.length) {
            setRuleError("Add a description condition, HSN code, or SION norm.");
            return;
        }
        search.mutate({ ...draftRule, hsns: codes });
    }

    function toggle(ids: number[], checked: boolean) {
        setSelection((current) => {
            const selected = new Set(current.ids);
            const excluded = new Set(current.excluded);
            for (const id of ids) {
                if (checked) {
                    excluded.delete(id);
                    if (current.mode === "selected") selected.add(id);
                } else {
                    selected.delete(id);
                    excluded.add(id);
                }
            }
            return { mode: current.mode, ids: selected, excluded };
        });
        retryRequest.current = null;
    }

    function confirm() {
        if (!match || !items.length || !selectedCount || !canApply || busy || search.isPending || applyLock.current) return;
        applyLock.current = true;
        const request = retryRequest.current ?? {
            snapshot: match.snapshot, mode: selection.mode,
            ids: [...selection.ids], excluded_ids: [...selection.excluded],
            item_ids: items.map((item) => item.id), request_id: crypto.randomUUID(),
        };
        retryRequest.current = request;
        apply.mutate(request);
    }

    const rows = (pageData.data?.rows ?? []).filter((row) => row.status !== "APPROVED" && !hiddenIds.has(row.id));
    const visibleTotal = Math.max(0, (match?.total ?? 0) - hiddenIds.size);
    const canApply = !!match?.canApply;
    const busy = apply.isPending || active(outcome?.status);
    const selectedCount = selection.mode === "all" ? visibleTotal - [...selection.excluded].filter((id) => !hiddenIds.has(id)).length : selection.ids.size;
    const allOnPageSelected = rows.length > 0 && rows.every((row) => isSelected(selection, row.id));
    const issues = new Map([...(outcome?.excluded ?? []), ...(outcome?.failed ?? [])].map(({ id, reason }) => [id, reason]));

    return (
        <div className="min-w-0 space-y-4">
            <WorkspaceTitle title="Bulk Product Mapping" breadcrumbs={[{ label: "Product Mapping", to: "/mapping" }]} />
            <form onSubmit={find} className="space-y-4 rounded-lg border border-border bg-card p-4">
                <fieldset className="space-y-2">
                    <legend className="mb-1 font-medium">Product description</legend>
                    <label className="flex flex-wrap items-center gap-2 text-sm">
                        Match description conditions
                        <select className="h-9 rounded-md border bg-background px-2" value={logic}
                                onChange={(event) => setLogic(event.target.value as Rule["logic"])}>
                            <option value="and">All (AND)</option>
                            <option value="or">Any (OR)</option>
                        </select>
                    </label>
                    {conditions.map((condition, index) => (
                        <div className="flex flex-wrap items-center gap-2" key={condition.id}>
                            <select className="h-9 rounded-md border bg-background px-2 text-sm"
                                    aria-label={`Description operator ${index + 1}`} value={condition.operator}
                                    onChange={(event) => {
                                        const operator = event.target.value as Condition["operator"];
                                        setConditions((current) => current.map((entry) => entry.id === condition.id ? { ...entry, operator } : entry));
                                    }}>
                                {Object.entries(operators).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                            </select>
                            <Input className="min-w-40 flex-1" aria-label={`Description condition ${index + 1}`} maxLength={200}
                                   value={condition.value} placeholder="Enter description text"
                                   onChange={(event) => {
                                       const value = event.target.value;
                                       setConditions((current) => current.map((entry) => entry.id === condition.id ? { ...entry, value } : entry));
                                   }} />
                            <Button type="button" variant="ghost" size="sm" aria-label={`Remove description condition ${index + 1}`}
                                    onClick={() => setConditions((current) => current.filter((entry) => entry.id !== condition.id))}>
                                Remove
                            </Button>
                        </div>
                    ))}
                    <Button type="button" size="sm" variant="outline" disabled={conditions.length >= 20} onClick={() => {
                        const id = nextCondition.current++;
                        setConditions((current) => [...current, { id, operator: "contains", value: "" }]);
                    }}>Add description condition</Button>
                </fieldset>
                <fieldset className="space-y-2">
                    <legend className="mb-1 font-medium">{hsnOperator === "not_starts_with" ? "HSN prefixes to exclude" : "HSN codes (OR)"}</legend>
                    <label className="mb-2 flex items-center gap-2 text-sm">
                        HSN match
                        <select className="rounded-md border bg-background px-2 py-1" value={hsnOperator}
                                onChange={(event) => { setHsnOperator(event.target.value as HsnOperator); setRuleError(""); }}>
                            {Object.entries(hsnOperators).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                        </select>
                    </label>
                    <div className="flex items-start gap-2">
                        <textarea id="bulk-hsns" aria-label="HSN codes" aria-describedby="bulk-hsn-help" rows={2} maxLength={1600}
                                  className="min-w-0 flex-1 resize-y rounded-md border bg-background px-3 py-2 text-sm"
                                  placeholder="Paste HSN codes" value={hsnInput}
                                  onChange={(event) => setHsnInput(event.target.value)} />
                        <Button type="button" variant="outline" onClick={() => addHsn()}>Add HSN codes</Button>
                    </div>
                    <p id="bulk-hsn-help" className="text-xs text-muted-foreground">Separate {hsnPrefix ? "1- to 8-digit prefixes" : "4-, 6-, or 8-digit codes"} with spaces, commas, or line breaks.</p>
                    {hsns.length > 0 && <ul aria-label="Selected HSN codes" className="flex flex-wrap gap-2">
                        {hsns.map((code) => (
                            <li key={code}>
                                <Badge variant="secondary">
                                    {code}
                                    <button type="button" className="ml-1 rounded px-1" aria-label={`Remove HSN ${code}`}
                                            onClick={() => setHsns((current) => current.filter((entry) => entry !== code))}>×</button>
                                </Badge>
                            </li>
                        ))}
                    </ul>}
                </fieldset>
                <fieldset className="space-y-2">
                    <legend className="mb-1 font-medium">SION norms (OR)</legend>
                    <DebouncedAsyncSelect endpoint="masters/sion-classes/?is_active=true" value={norms}
                                          isMulti loadOnMount paginateSearch portalMenu labelField="norm_class"
                                          searchParam="norm_class" searchCacheScope={user?.id}
                                          ariaLabel="SION norms" placeholder="Select active SION norms…"
                                          onChange={(_, options: { data: { id: number; norm_class: string } }[]) => {
                                              setNorms(options.map(({ data }) => data));
                                              setRuleError("");
                                          }} />
                </fieldset>
                <p className="text-sm"><strong>Search rule</strong> · <Summary rule={draftRule} /></p>
                {ruleError && <p role="alert" className="text-sm text-destructive">{ruleError}</p>}
                {search.isError && <p role="alert" className="text-sm text-destructive">{errorMessage(search.error, "Could not find matching items.")}</p>}
                <Button type="submit" disabled={busy || search.isPending}>{search.isPending ? "Finding matching items…" : "Find matching items"}</Button>
            </form>
            {match && (
                <section aria-label="Matching items" className="space-y-3">
                    <div>
                        <h2 className="font-medium">{count(visibleTotal)} matching records</h2>
                        <p className="text-sm text-muted-foreground"><Summary rule={match.rule} /></p>
                    </div>
                    {visibleTotal > 0 && (
                        <div className="space-y-3">
                            <div className="flex flex-wrap items-center gap-2">
                                <Button type="button" size="sm" variant="outline" disabled={busy || search.isPending}
                                        onClick={() => { setSelection({ ...emptySelection(), mode: "all" }); retryRequest.current = null; }}>
                                    Select all {count(visibleTotal)} matching records
                                </Button>
                                <Button type="button" size="sm" variant="ghost" disabled={busy || search.isPending}
                                        onClick={() => { setSelection(emptySelection()); retryRequest.current = null; }}>
                                    Clear selection
                                </Button>
                                <span className="text-sm" aria-live="polite">{count(selectedCount)} selected</span>
                            </div>
                            {canApply && (
                                <div className="space-y-2">
                                    <div className="flex flex-wrap items-start gap-2">
                                        <div className="min-w-60 flex-1">
                                            <DebouncedAsyncSelect endpoint="masters/item-names/?is_active=true" value={items} isMulti portalMenu paginateSearch searchParam="name"
                                                                  ariaLabel="Item Name" searchCacheScope={user?.id}
                                                                  isDisabled={busy || search.isPending} placeholder="Search Item Names…"
                                                                  onChange={(_, options: { data: Item }[]) => { setItems(options.map(({ data }) => data)); retryRequest.current = null; }} />
                                        </div>
                                        <Button type="button" onClick={confirm} disabled={!items.length || !selectedCount || busy || search.isPending}>
                                            {busy ? "Applying mapping…" : "Confirm & apply to selected records"}
                                        </Button>
                                    </div>
                                    <p className="text-sm text-muted-foreground">
                                        All selected Item Names apply to each selected exact description and HSN group across licences. Deselect a record to skip its entire exact-match group.
                                    </p>
                                </div>
                            )}
                        </div>
                    )}
                    {apply.isError && <p role="alert" className="text-sm text-destructive">
                        {errorMessage(apply.error, "The confirmation response could not be received. Retry to check the same request.")}
                    </p>}
                    {active(outcome?.status) && <p role="status" className="text-sm">{outcome?.status === "QUEUED" ? "Approval queued…" : "Approval processing…"}
                        {outcome?.status === "PROCESSING" && outcome.batch_count ? ` ${outcome.completed_batches ?? 0} of ${outcome.batch_count} batches complete.` : ""}</p>}
                    {receipt.isError && active(outcome?.status) && <div role="alert" className="flex items-center gap-2 text-sm">
                        Could not check approval status.
                        <Button type="button" variant="outline" size="sm" onClick={() => void receipt.refetch()}>Retry status check</Button>
                    </div>}
                    {outcome?.status === "FAILED" && <p role="alert" className="text-sm text-destructive">
                        {outcome.error || "The approval failed."}
                    </p>}
                    {(outcome?.status === "COMPLETED" || (outcome?.status === "FAILED" && !!outcome.completed_batches)) && (
                        <div className="space-y-1 rounded-md border p-3">
                            <p role="status" className="text-sm">
                                {count(outcome.updated_ids.length)} updated · {count(outcome.unchanged_ids.length)} approved with existing links
                                {" · "}{count(outcome.excluded.length)} excluded · {count(outcome.failed.length)} failed
                            </p>
                            <Issues title="Excluded records" items={outcome.excluded} />
                            <Issues title="Failed records" items={outcome.failed} />
                        </div>
                    )}
                    {pageData.isError && <div role="alert" className="flex flex-wrap items-center gap-2 text-sm">
                        {errorMessage(pageData.error, "Could not load the matching records.")}
                        <Button type="button" size="sm" variant="outline" onClick={() => void pageData.refetch()}>Retry page</Button>
                    </div>}
                    {pageData.isPending && <p role="status" className="text-sm">Loading matching items…</p>}
                    <div role="region" aria-label="Scrollable matching items" tabIndex={0} className="app-data-table max-h-[65vh] overflow-auto rounded-lg border border-border/70 bg-card">
                        <table className="table table-hover min-w-[940px] w-full text-sm" aria-label="Matching import items">
                            <thead className="sticky top-0 z-10">
                                <tr>
                                    <th scope="col"><input type="checkbox" aria-label="Select all records on this page" checked={allOnPageSelected}
                                                           disabled={!rows.length || busy || search.isPending}
                                                           onChange={(event) => toggle(rows.map(({ id }) => id), event.target.checked)} /></th>
                                    {headings.map((name) => <th scope="col" key={name}>{name}</th>)}
                                </tr>
                            </thead>
                            <tbody>
                                {!visibleTotal && <tr><td colSpan={8}>No import items match this rule.</td></tr>}
                                {visibleTotal > 0 && pageData.isSuccess && !rows.length && <tr><td colSpan={8}>No remaining items on this page.</td></tr>}
                                {rows.map((row) => (
                                    <tr key={row.id}>
                                        <td><input type="checkbox" aria-label={`Select import item ${row.id}`} checked={isSelected(selection, row.id)}
                                                   disabled={busy || search.isPending} onChange={(event) => toggle([row.id], event.target.checked)} /></td>
                                        <td>{row.serial_number ?? "—"}</td>
                                        <td>{row.licence_number || "—"}</td>
                                        <td className="whitespace-normal break-words">
                                            {row.description}
                                            {row.duplicate_count > 1 && <div className="text-xs text-muted-foreground">
                                                {count(row.duplicate_count)} exact description + HSN records
                                            </div>}
                                        </td>
                                        <td>{row.hsn || "—"}</td>
                                        <td>{row.sions.join(", ") || "—"}</td>
                                        <td>{row.items.length ? (
                                            <div className="flex flex-wrap gap-1">{row.items.map((name) => <Badge key={name.id} variant="secondary">{name.name}</Badge>)}</div>
                                        ) : "—"}</td>
                                        <td>
                                            <Badge variant="outline">{labels[row.status]}</Badge>
                                            {!!row.approved_items?.length && (row.approved_items.length !== row.items.length
                                                || row.approved_items.some((approved) => !row.items.some((current) => current.id === approved.id))) && (
                                                <p className="mt-1 text-xs">Approved mapping · {row.approved_items.map((approved) => approved.name).join(", ")}</p>
                                            )}
                                            {items.length > 0 && (row.status === "CLEARED" || (!!row.approved_items?.length
                                                && (row.approved_items.length !== items.length || row.approved_items.some((approved) => !items.some((item) => item.id === approved.id))))) && (
                                                <p className="mt-1 text-xs text-destructive">Conflicts with selected Item Name</p>
                                            )}
                                            {issues.has(row.id) && <p className="mt-1 text-xs text-destructive">{issues.get(row.id)}</p>}
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                    {visibleTotal > 0 && <DataPagination currentPage={page} totalPages={Math.ceil(match.total / match.limit)}
                                                       pageSize={match.limit} totalItems={hiddenIds.size ? undefined : visibleTotal} showPageSize={false}
                                                       hasNext={page < Math.ceil(match.total / match.limit)} hasPrevious={page > 1}
                                                       onPageChange={setPage} onPageSizeChange={() => {}} />}
                </section>
            )}
        </div>
    );
}
