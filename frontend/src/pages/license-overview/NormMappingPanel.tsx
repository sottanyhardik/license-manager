import {useEffect, useState} from "react";
import {toast} from "sonner";
import {useQueryClient} from "@tanstack/react-query";
import api from "@/api/axios";
import {Button} from "@/components/ui/button";
import {licenseDetailKey} from "./useLicenseDetail";

type Parent = {id: number; item_name_id: number; name: string; children: {id: number; name: string}[]};
type Source = {
    id: number;
    serial_number: number;
    description: string;
    hsn: string;
    existing_item_ids: number[];
    existing_item_names?: string[];
    confirmed_norm_parent_id: number | null;
    suggested_parent_id: number | null;
    revision: number;
    status: string;
    reason: string;
};
type MappingWorkspace = {
    norms: {id: number; norm_class: string; description: string | null}[];
    norm_id: number | null;
    parents: Parent[];
    rows: Source[];
};
const optionsClass = "rounded-md border bg-background px-2 py-1 text-sm";

export default function NormMappingPanel({
    licenseId, canWrite,
}: {licenseId: string | number; canWrite: boolean}) {
    const queryClient = useQueryClient();
    const [show, setShow] = useState(false);
    const [workspace, setWorkspace] = useState<MappingWorkspace | null>(null);
    const [selectedNorm, setSelectedNorm] = useState<number | null>(null);
    const [picked, setPicked] = useState<Record<number, number | null>>({});
    const [loading, setLoading] = useState(false);
    const [saving, setSaving] = useState(false);
    const [licenceOnly, setLicenceOnly] = useState(false);
    const [history, setHistory] = useState<{id: number; rows: {
        action: string; created_on: string; user__username: string | null;
        detail: {previous_norm_parent_id: number | null; norm_parent_id: number | null};
    }[]} | null>(null);
    const [historyLoading, setHistoryLoading] = useState(false);
    const [error, setError] = useState("");
    const endpoint = `licenses/${licenseId}/norm-item-mapping/`;

    useEffect(() => {
        if (!show) return;
        const controller = new AbortController();
        setLoading(true);
        setError("");
        api.get(endpoint, {
            params: selectedNorm ? {norm: selectedNorm} : undefined,
            signal: controller.signal,
        }).then(({data}) => {
            if (controller.signal.aborted) return;
            setWorkspace(data);
            setPicked({});
        }).catch(error => {
            if (!controller.signal.aborted) setError(error.response?.data?.detail || "Could not load norm mappings.");
        }).finally(() => {
            if (!controller.signal.aborted) setLoading(false);
        });
        return () => controller.abort();
    }, [endpoint, selectedNorm, show]);

    const count = Object.keys(picked).length;
    // A confirmed row moved to another parent changes the shared mapping unless "this licence only" is ticked.
    const editsShared = !licenceOnly && !!workspace?.rows.some(row => row.id in picked && picked[row.id] !== null
        && row.confirmed_norm_parent_id !== null && picked[row.id] !== row.confirmed_norm_parent_id);
    async function confirm() {
        if (!workspace?.norm_id || saving || !count) return;
        const changes = workspace.rows.filter(row => row.id in picked).map(row => ({
            id: row.id, parent_id: picked[row.id], revision: row.revision,
            ...(licenceOnly ? {licence_only: true} : {}),
        }));
        setSaving(true);
        setError("");
        try {
            const {data} = await api.post(endpoint, {norm: workspace.norm_id, changes});
            setWorkspace(data);
            setPicked({});
            await queryClient.invalidateQueries({queryKey: licenseDetailKey(licenseId), exact: true});
            const edited = data.edited as {records: number; licences: number; skipped: number} | undefined;
            toast.success(edited?.records
                ? `Norm mappings saved. ${edited.records} other record(s) on ${edited.licences} licence(s) updated${edited.skipped ? `, ${edited.skipped} kept (own override)` : ""}.`
                : "Norm mappings saved");
        } catch (err) {
            const failure = err as {response?: {data?: {detail?: string}}};
            setError(failure.response?.data?.detail || "Could not save norm mappings.");
        } finally {
            setSaving(false);
        }
    }

    async function openHistory(sourceId: number) {
        setHistoryLoading(true);
        setHistory(null);
        try {
            const {data} = await api.get(`${endpoint}${sourceId}/history/`);
            setHistory({id: sourceId, rows: data.events});
        } catch {
            setError("Could not load norm mapping history.");
        } finally {
            setHistoryLoading(false);
        }
    }

    return <section className="mb-4 rounded-md border bg-card p-3" aria-label="SION and product mapping">
        <Button variant="outline" size="sm" aria-expanded={show} onClick={() => setShow(value => !value)}>
            SION and product mapping
        </Button>
        {show && <div className="mt-3 space-y-3">
            {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
            {loading && <p role="status" className="text-sm">Loading norm mappings…</p>}
            {!loading && workspace && <>
                <label className="flex flex-wrap items-center gap-2 text-sm font-medium">
                    Applicable SION
                    <select className={optionsClass} value={workspace.norm_id ?? ""} disabled={saving}
                        onChange={event => setSelectedNorm(event.target.value ? Number(event.target.value) : null)}>
                        {!workspace.norm_id && <option value="">Select SION</option>}
                        {workspace.norms.map(norm => <option key={norm.id} value={norm.id}>
                            {norm.norm_class}{norm.description && ` · ${norm.description}`}
                        </option>)}
                    </select>
                </label>
                {workspace.norm_id && !workspace.parents.length && <p className="text-sm">No parent Item Names are configured for this SION.</p>}
                {workspace.parents.length > 0 && <>
                    <div className="overflow-x-auto">
                        <table className="w-full text-left text-sm">
                            <thead><tr>{["Licence Import Item", "HSN", "Existing mapping", "Parent and available products", "Status"].map(label =>
                                <th scope="col" className="p-2" key={label}>{label}</th>)}</tr></thead>
                            <tbody>{workspace.rows.map(row => {
                                const base = workspace.parents.some(parent => parent.id === row.confirmed_norm_parent_id)
                                    ? row.confirmed_norm_parent_id : row.suggested_parent_id;
                                const value = row.id in picked ? picked[row.id] : base;
                                const parent = workspace.parents.find(parent => parent.id === value);
                                return <tr key={row.id} className="border-t align-top">
                                    <th scope="row" className="max-w-sm p-2 font-medium">{row.serial_number} · {row.description || "No description"}</th>
                                    <td className="p-2">{row.hsn || "—"}</td>
                                    <td className="p-2">{row.existing_item_names?.join(", ") || (row.existing_item_ids.length ? row.existing_item_ids.join(", ") : "Unmapped")}</td>
                                    <td className="p-2">
                                        <select aria-label={`Parent for import item ${row.serial_number}`} className={optionsClass}
                                            disabled={!canWrite || saving} value={value ?? ""}
                                            onChange={event => setPicked(previous => ({
                                                ...previous, [row.id]: event.target.value ? Number(event.target.value) : null,
                                            }))}>
                                            <option value="">{row.confirmed_norm_parent_id ? "Clear confirmation" : "Select parent"}</option>
                                            {workspace.parents.map(option => <option key={option.id} value={option.id}>{option.name}</option>)}
                                        </select>
                                        {parent && <div className="mt-1 max-w-xs text-xs text-muted-foreground">
                                            {parent.children.length ? parent.children.map(child => child.name).join(", ") : "Standalone"}
                                        </div>}
                                    </td>
                                    <td className="p-2">
                                        <div className="capitalize">{row.status}</div>
                                        <div className="text-xs text-muted-foreground">{row.reason}</div>
                                        <Button size="sm" variant="ghost" disabled={historyLoading}
                                            onClick={() => void openHistory(row.id)}>Mapping history</Button>
                                        {canWrite && parent && !(row.id in picked) && base !== row.confirmed_norm_parent_id &&
                                            <Button size="sm" variant="ghost" disabled={saving}
                                                onClick={() => setPicked(previous => ({...previous, [row.id]: parent.id}))}>Select suggestion</Button>}
                                    </td>
                                </tr>;
                            })}</tbody>
                        </table>
                    </div>
                    {history && <section className="rounded border p-3 text-sm" aria-label="Mapping history">
                        <h4 className="font-medium">Mapping history · Import item {workspace.rows.find(row => row.id === history.id)?.serial_number}</h4>
                        {history.rows.length ? <ul className="mt-1 space-y-1">
                            {history.rows.map((event, index) => <li key={index}>
                                {event.created_on.slice(0, 10)} · {event.action.replace("norm_import_mapping_", "").replace(/_/g, " ")}
                                {" · "}{event.detail.previous_norm_parent_id ?? "Unmapped"} → {event.detail.norm_parent_id ?? "Unmapped"}
                                {event.user__username && ` · ${event.user__username}`}
                            </li>)}
                        </ul> : <p>No confirmed norm decisions for this import item.</p>}
                    </section>}
                    {editsShared && <p role="status" className="text-sm text-amber-700 dark:text-amber-400">
                        Changing a confirmed mapping updates every matching record (same description and HSN) on this SION. Tick "Apply to these import items only" to keep other licences as they are.
                    </p>}
                    {count > 250 && <p role="alert" className="text-sm text-destructive">Select up to 250 import items per confirmation.</p>}
                    {canWrite && <label className="flex items-center gap-2 text-sm">
                        <input type="checkbox" checked={licenceOnly} disabled={saving}
                            onChange={event => setLicenceOnly(event.target.checked)} />
                        Apply to these import items only
                    </label>}
                    {canWrite && <Button size="sm" disabled={!count || saving || count > 250} onClick={() => void confirm()}>
                        {saving ? "Saving…" : `Confirm selected mappings${count ? ` (${count})` : ""}`}
                    </Button>}
                </>}
            </>}
        </div>}
    </section>;
}
