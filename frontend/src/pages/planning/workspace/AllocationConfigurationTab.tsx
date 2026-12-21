import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, GitBranch, Play, Plus, Save } from "lucide-react";
import { toast } from "sonner";
import { Link } from "react-router-dom";

import {
    commitAllocationRun,
    createAllocationConfiguration,
    createAllocationImportGroup,
    fetchAllocationConfigurations,
    fetchAllocationImportGroups,
    fetchCommittedPlanLines,
    publishAllocationConfiguration,
    simulateAllocationConfiguration,
    updateAllocationConfiguration,
    type AllocationConfigurationPayload,
    type AllocationSimulationResult,
    type AllocationTargetPayload,
    type CommittedPlanLine,
} from "@/api/allocationConfigurationApi";
import { fetchLicense } from "@/api/licenseApi";
import DebouncedAsyncSelect from "@/components/DebouncedAsyncSelect";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { LicenseReconciliationPanel } from "./LicenseReconciliationPanel";
import { AllocationTargetFields, ItemSelector, PriceBandFields, SourceSelector } from "./AllocationConfigurationFields";
import { groupOptions, importLineOptions, inputClass, labelClass, type ExportLine, type ImportLine } from "./allocationConfigurationOptions";

const panelClass = "rounded-lg border border-border/70 bg-card p-3";
const bases = {
    INITIAL_TOTAL_IMPORT_QUANTITY: "Initial total import quantity",
    INITIAL_ELIGIBLE_QUANTITY: "Initial eligible quantity",
    AVAILABLE_QUANTITY: "Available quantity",
    INITIAL_TOTAL_IMPORT_CIF: "Initial total import CIF",
    AVAILABLE_BALANCE_CIF: "Available balance CIF",
    CONFIGURED_VALUE_BASIS: "Configured value basis",
};
const shortfalls = {
    KEEP_UNALLOCATED: "Keep unallocated",
    MANUAL_REVIEW: "Manual review",
    CARRY_FORWARD_TO_NEXT_RULE: "Carry forward to next rule",
};

const emptyTarget = (index: number): AllocationTargetPayload => ({
    name: `Target ${index}`, priority: index, percentage: "0", is_active: true,
    target_item: null, target_group: null, config: {},
});

const emptyConfig = (license: number, sion: number, name: string): AllocationConfigurationPayload => ({
    license, sion, name, description: "", status: "DRAFT", allocation_method: "PERCENTAGE_SPLIT",
    percentage_basis: "INITIAL_TOTAL_IMPORT_QUANTITY", shortfall_behaviour: "KEEP_UNALLOCATED", config: {},
    targets: [{ ...emptyTarget(1), percentage: "50" }, { ...emptyTarget(2), percentage: "50" }],
    price_bands: [],
});

function errorsFromApi(value: unknown): string {
    if (typeof value === "string") return value;
    if (Array.isArray(value)) return value.map(errorsFromApi).filter(Boolean).join(" ");
    if (value && typeof value === "object") return Object.values(value).map(errorsFromApi).filter(Boolean).join(" ");
    return "";
}
function errorText(error: unknown, fallback: string) {
    return errorsFromApi((error as { response?: { data?: unknown } })?.response?.data) || fallback;
}
function validationMessage(draft: AllocationConfigurationPayload, sourceIds: number[]) {
    if (!draft.name.trim()) return "Enter a configuration name.";
    if (!sourceIds.length) return "Select source import items or a logical group with active members.";
    if (!draft.targets.some((target) => target.is_active)) return "Enable at least one target.";
    if (draft.targets.some((target) => !target.target_item)) return "Select a reporting Item Name mapping for each target.";
    const activeTargets = draft.targets.filter((target) => target.is_active);
    if (new Set(activeTargets.map((target) => target.target_item)).size !== activeTargets.length)
        return "Select distinct reporting Item Names for enabled targets.";
    if (draft.targets.some((target) => !target.name.trim() || !Number.isInteger(target.priority) || target.priority < 1))
        return "Each target requires a name and positive whole-number priority.";
    if (activeTargets.some((target) => !target.percentage?.trim() || !Number.isFinite(Number(target.percentage)) || Number(target.percentage) < 0))
        return "Each enabled target requires a non-negative percentage.";
    if (activeTargets.reduce((sum, target) => sum + Number(target.percentage), 0) > 100)
        return "Target percentages cannot exceed 100%.";
    if (draft.targets.some((target) => target.min_rate && target.max_rate && Number(target.min_rate) > Number(target.max_rate)))
        return "A target’s minimum rate cannot exceed its maximum rate.";
    if (draft.price_bands.some((band) => band.minimum && band.maximum && Number(band.minimum) >= Number(band.maximum)))
        return "A price band’s maximum must exceed its minimum.";
    return "";
}

type LicenceContext = {
    license_number: string;
    import_license?: ImportLine[];
    export_license?: ExportLine[];
};
type DesignerProps = {
    sionId: number | null;
    sionLabel: string;
    licenseId: number | null;
    canWrite: boolean;
    onLicenseChange: (id: number | null) => void;
};

export function AllocationConfigurationTab({ sionId, sionLabel, licenseId, canWrite, onLicenseChange }: DesignerProps) {
    const queryClient = useQueryClient();
    const [configs, setConfigs] = useState<AllocationConfigurationPayload[]>([]);
    const [draft, setDraft] = useState<AllocationConfigurationPayload | null>(null);
    const [dirty, setDirty] = useState(false);
    const [loading, setLoading] = useState(false);
    const [busy, setBusy] = useState<"save" | "simulate" | "publish" | "commit" | "group" | null>(null);
    const [result, setResult] = useState<AllocationSimulationResult | null>(null);
    const [runSourceId, setRunSourceId] = useState<number | null>(null);
    const [configuredValue, setConfiguredValue] = useState("");
    const [newGroup, setNewGroup] = useState<{ name: string; ids: number[] } | null>(null);

    const licence = useQuery({
        queryKey: ["allocation-licence", licenseId],
        queryFn: () => fetchLicense<LicenceContext>(licenseId!),
        enabled: Boolean(licenseId),
    });
    const groupQuery = useQuery({
        queryKey: ["allocation-groups", licenseId],
        queryFn: () => fetchAllocationImportGroups(licenseId!),
        enabled: Boolean(licenseId),
    });
    const plansQuery = useQuery({
        queryKey: ["allocation-plan-lines", licenseId],
        queryFn: () => fetchCommittedPlanLines(licenseId!),
        enabled: Boolean(licenseId && draft?.status === "PUBLISHED"),
    });
    const imports = licence.data?.import_license ?? [];
    const exports = licence.data?.export_license ?? [];
    const groups = (groupQuery.data ?? []).filter((group) => group.sion == null || group.sion === sionId);
    const selectedGroupId = Number(draft?.config?.source_group_id) || null;
    const selectedGroup = groups.find((group) => group.id === selectedGroupId);
    const publishedSourceIds = draft?.config?.published_source_import_item_ids;
    const savedSourceIds = draft?.config?.source_import_item_ids;
    const selectedIds = Array.isArray(savedSourceIds) ? savedSourceIds.map(Number) : [];
    const sourceIds = Array.isArray(publishedSourceIds) ? publishedSourceIds.map(Number)
        : selectedGroupId ? selectedGroup?.members.filter((member) => member.is_active).map((member) => member.import_item) ?? [] : selectedIds;
    const selectedSources = imports.filter((item) => sourceIds.includes(item.id));
    const runnableSources = sourceIds.length || dirty ? selectedSources : imports;
    const runSource = runnableSources.find((item) => item.id === runSourceId) ?? (runnableSources.length === 1 ? runnableSources[0] : undefined);
    const validation = draft ? validationMessage(draft, selectedSources.map((item) => item.id)) : "";
    const canEdit = canWrite && Boolean(draft && sionId && licenseId && draft.status === "DRAFT");

    useEffect(() => {
        if (!sionId || !licenseId) return;
        let active = true;
        setLoading(true);
        fetchAllocationConfigurations({ sion: sionId, license: licenseId })
            .then((rows) => {
                if (!active) return;
                setConfigs(rows);
                setDraft(rows[0] ?? null);
            })
            .catch(() => { if (active) toast.error("Unable to load allocation configurations"); })
            .finally(() => { if (active) setLoading(false); });
        return () => { active = false; };
    }, [sionId, licenseId]);

    const change = (patch: Partial<AllocationConfigurationPayload>) => {
        setDraft((current) => current ? { ...current, ...patch } : current);
        setDirty(true);
        setResult(null);
    };
    const changeSources = (group: number | null, ids: number[]) => {
        change({ config: { ...draft?.config, source_group_id: group, source_import_item_ids: ids } });
        setRunSourceId(null);
    };
    const selectDraft = (config: AllocationConfigurationPayload, isNew = false) => {
        setDraft(config);
        setDirty(isNew);
        setResult(null);
        setRunSourceId(null);
        setNewGroup(null);
        setConfiguredValue("");
    };
    const receiveSaved = (saved: AllocationConfigurationPayload) => {
        setDraft(saved);
        setDirty(false);
        setConfigs((rows) => [saved, ...rows.filter((row) => row.id !== saved.id)]);
    };
    const save = async () => {
        if (!draft || validation) return;
        setBusy("save");
        try {
            receiveSaved(draft.id ? await updateAllocationConfiguration(draft.id, draft) : await createAllocationConfiguration(draft));
            toast.success("Allocation configuration saved");
        } catch (error) {
            toast.error(errorText(error, "Unable to save allocation configuration"));
        } finally {
            setBusy(null);
        }
    };
    const createGroup = async () => {
        if (!newGroup?.name.trim() || !newGroup.ids.length || !licenseId || !sionId) return;
        setBusy("group");
        try {
            const group = await createAllocationImportGroup({
                name: newGroup.name.trim(), license: licenseId, sion: sionId, distribution_method: "PROPORTIONAL_TO_INITIAL_QUANTITY",
                members: newGroup.ids.map((import_item, index) => ({ import_item, priority: index + 1, is_active: true })),
            });
            queryClient.setQueryData<NonNullable<typeof groupQuery.data>>(["allocation-groups", licenseId], (rows) => [...(rows ?? []), group]);
            changeSources(group.id ?? null, []);
            setNewGroup(null);
            toast.success("Logical import group created");
        } catch (error) {
            toast.error(errorText(error, "Unable to create logical import group"));
        } finally {
            setBusy(null);
        }
    };
    const publish = async () => {
        if (!draft?.id || dirty || validation) return;
        setBusy("publish");
        try {
            receiveSaved(await publishAllocationConfiguration(draft.id));
            toast.success("Configuration published");
        } catch (error) {
            toast.error(errorText(error, "Unable to publish configuration"));
        } finally {
            setBusy(null);
        }
    };
    const execute = async (commit: boolean) => {
        if (!draft?.id || dirty || !runSource) return;
        setBusy(commit ? "commit" : "simulate");
        try {
            const configuredBasis = draft.percentage_basis === "CONFIGURED_VALUE_BASIS" ? configuredValue : undefined;
            const output = commit ? await commitAllocationRun(draft.id, runSource.id, configuredBasis) :
                await simulateAllocationConfiguration(draft.id, {
                    source_import_item: runSource.id,
                    configured_value_basis: configuredBasis,
                });
            setResult(output);
            if (commit) void Promise.all([
                queryClient.invalidateQueries({ queryKey: ["allocation-licence", licenseId] }),
                queryClient.invalidateQueries({ queryKey: ["allocation-plan-lines", licenseId] }),
            ]);
            toast.success(commit ? "Allocation run committed" : "Simulation updated");
        } catch (error) {
            toast.error(errorText(error, commit ? "Unable to commit allocation run" : "Simulation failed"));
        } finally {
            setBusy(null);
        }
    };
    const startNew = () => {
        if (licenseId && sionId) selectDraft(emptyConfig(licenseId, sionId, `${sionLabel} allocation configuration`), true);
    };
    const licenseLabel = (item: { license_number?: string; exporter_name?: string; license_date?: string }) =>
        [item.license_number, item.exporter_name, item.license_date].filter(Boolean).join(" · ");

    if (!sionId) return <p>Select a SION norm to configure allocations.</p>;
    const sourceOptions = importLineOptions(imports);
    const validRunSource = Boolean(runSource && (draft?.percentage_basis !== "CONFIGURED_VALUE_BASIS" || configuredValue));
    const totalPercentage = draft?.targets.filter((target) => target.is_active).reduce((sum, target) => sum + Number(target.percentage || 0), 0) ?? 0;
    return <div className="space-y-3" aria-label="Generic allocation designer">
        <section className={panelClass}>
            <h3 className="flex items-center gap-2 font-semibold"><GitBranch className="size-4" />Unified allocation designer</h3>
            <div className="mt-3 flex flex-wrap items-end gap-3">
                <div className="w-full max-w-md">
                    <span className={labelClass}>Licence</span>
                    <DebouncedAsyncSelect endpoint="licenses/" labelField="license_number" value={licenseId} onChange={(id: number | null) => onLicenseChange(id)}
                        formatLabel={licenseLabel} ariaLabel="Allocation licence" placeholder="Search licence number or exporter" portalMenu />
                </div>
                <Button size="sm" variant="outline" disabled={!canWrite || !licenseId || loading || !!busy} onClick={startNew}><Plus className="size-4" />New configuration</Button>
                <Button size="sm" disabled={!canEdit || !dirty || !!validation || !!busy} onClick={save}><Save className="size-4" />Save draft</Button>
                <Button size="sm" variant="outline" disabled={!canEdit || !draft?.id || dirty || !!validation || !!busy} onClick={publish}><CheckCircle2 className="size-4" />Publish</Button>
            </div>
            {(licence.isError || groupQuery.isError) && <p role="alert" className="mt-2 text-sm text-destructive">Unable to load licence items or logical groups.</p>}
            {canEdit && validation && <p role="status" className="mt-2 text-sm text-muted-foreground">{validation}</p>}
        </section>
        <LicenseReconciliationPanel licenseId={licenseId} />
        <div className="grid gap-3 lg:grid-cols-[240px_minmax(0,1fr)]">
            <section className={panelClass}>
                <h4 className="text-sm font-semibold">Configurations</h4>
                {loading ? <p className="mt-2 text-sm">Loading…</p> : configs.length ? <div className="mt-2 space-y-2">
                    {configs.map((config) => <button key={config.id} type="button" disabled={!!busy} onClick={() => selectDraft(config)}
                        aria-current={draft?.id === config.id ? "true" : undefined}
                        className={`w-full rounded-md border p-2 text-left text-sm ${draft?.id === config.id ? "border-primary bg-primary/5" : "border-border hover:bg-muted/40"}`}>
                        <span className="block font-medium">{config.name}</span>
                        <span className="mt-1 flex items-center gap-2"><Badge variant={config.status === "PUBLISHED" ? "default" : "secondary"}>{config.status}</Badge>v{config.version}</span>
                    </button>)}
                </div> : <p className="mt-2 text-sm text-muted-foreground">{licenseId ? "No allocation configurations for this licence and norm." : "Select a licence."}</p>}
            </section>
            {draft && <section className={`${panelClass} min-w-0 space-y-4`}>
                <div className="grid gap-3 md:grid-cols-2">
                    <label className={labelClass}>Configuration name<input className={inputClass} value={draft.name} disabled={!canEdit || !!busy} onChange={(event) => change({ name: event.target.value })} /></label>
                    <label className={labelClass}>Percentage basis<select className={inputClass} value={draft.percentage_basis} disabled={!canEdit || !!busy} onChange={(event) => change({ percentage_basis: event.target.value })}>
                        {Object.entries(bases).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
                    <label className={labelClass}>Shortfall<select className={inputClass} value={draft.shortfall_behaviour} disabled={!canEdit || !!busy} onChange={(event) => change({ shortfall_behaviour: event.target.value })}>
                        {!(draft.shortfall_behaviour in shortfalls) && <option value={draft.shortfall_behaviour} disabled>{draft.shortfall_behaviour}</option>}
                        {Object.entries(shortfalls).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
                </div>
                <section aria-label="Allocation sources" className="space-y-2 rounded-md border p-3">
                    <h4 className="font-semibold">Sources</h4>
                    <ItemSelector label="Source logical group" id={selectedGroupId} options={groupOptions(groups)} disabled={!canEdit || !!busy} onChange={(id) => changeSources(id, [])} />
                    {selectedGroupId ? <ul className="text-sm text-muted-foreground">{selectedSources.map((item) =>
                        <li key={item.id}>Sr. {item.serial_number} · {item.description}</li>)}</ul> :
                        <SourceSelector label="Source import items" options={sourceOptions} ids={selectedIds} disabled={!canEdit || !!busy} onChange={(ids) => changeSources(null, ids)} />}
                    {canEdit && !newGroup && <Button size="sm" variant="outline" disabled={!!busy} onClick={() => setNewGroup({ name: "", ids: selectedIds })}>New logical group</Button>}
                    {newGroup && <fieldset className="space-y-2 rounded border p-2">
                        <legend className="px-1 font-medium">New logical import group</legend>
                        <label className={labelClass}>Group name<input className={inputClass} value={newGroup.name} disabled={!!busy} onChange={(event) => setNewGroup({ ...newGroup, name: event.target.value })} /></label>
                        <SourceSelector label="Group members" options={sourceOptions} ids={newGroup.ids} disabled={!!busy}
                            onChange={(ids) => setNewGroup({ ...newGroup, ids })} />
                        <div className="flex gap-2"><Button size="sm" disabled={!!busy || !newGroup.name.trim() || !newGroup.ids.length} onClick={createGroup}>Create group</Button>
                            <Button size="sm" variant="ghost" disabled={!!busy} onClick={() => setNewGroup(null)}>Cancel group</Button></div>
                    </fieldset>}
                </section>
                <section aria-label="Allocation targets" className="space-y-2">
                    <div className="flex items-center gap-2"><h4 className="font-semibold">Targets</h4>
                        <Badge variant="secondary">{totalPercentage.toFixed(2)}%</Badge>
                        <Button size="sm" variant="ghost" disabled={!canEdit || !!busy} onClick={() => {
                            const priority = Math.max(0, ...draft.targets.map((target) => target.priority)) + 1;
                            change({ targets: [...draft.targets, emptyTarget(priority)] });
                        }}>Add target</Button>
                    </div>
                    {draft.targets.map((target, index) => <AllocationTargetFields key={index} target={target} index={index} sion={sionId}
                        imports={imports} exports={exports} groups={groups} disabled={!canEdit || !!busy}
                        onChange={(patch) => change({ targets: draft.targets.map((item, i) => i === index ? { ...item, ...patch } : item) })}
                        onRemove={() => change({ targets: draft.targets.filter((_, i) => i !== index) })} />)}
                </section>
                <section aria-label="Allocation price bands" className="space-y-2">
                    <div className="flex items-center gap-2"><h4 className="font-semibold">Price bands</h4>
                        <Button size="sm" variant="ghost" disabled={!canEdit || !!busy} onClick={() => {
                            const priority = Math.max(0, ...draft.price_bands.map((band) => band.priority)) + 1;
                            change({ price_bands: [...draft.price_bands, { name: `Band ${priority}`, priority, include_minimum: true, include_maximum: false }] });
                        }}>Add band</Button>
                    </div>
                    {draft.price_bands.map((band, index) => <PriceBandFields key={index} index={index} band={band} disabled={!canEdit || !!busy}
                        onChange={(patch) => change({ price_bands: draft.price_bands.map((item, i) => i === index ? { ...item, ...patch } : item) })}
                        onRemove={() => change({ price_bands: draft.price_bands.filter((_, i) => i !== index) })} />)}
                </section>
                <section aria-label="Allocation execution" className="space-y-2 rounded-md border p-3">
                    <h4 className="font-semibold">Simulation and commit</h4>
                    <ItemSelector label="Run source import item" id={runSource?.id} options={importLineOptions(runnableSources)} disabled={!!busy}
                        onChange={(id) => { setRunSourceId(id); setResult(null); }} />
                    {draft.percentage_basis === "CONFIGURED_VALUE_BASIS" && <label className={labelClass}>Configured value basis<input className={inputClass} value={configuredValue}
                        inputMode="decimal" disabled={!!busy} onChange={(event) => { setConfiguredValue(event.target.value); setResult(null); }} /></label>}
                    <div className="flex gap-2">
                        <Button size="sm" variant="outline" disabled={!draft.id || dirty || !validRunSource || !!busy} onClick={() => execute(false)}><Play className="size-4" />Simulate</Button>
                        <Button size="sm" disabled={!canWrite || draft.status !== "PUBLISHED" || !validRunSource || !!busy} onClick={() => execute(true)}>Commit allocation run</Button>
                    </div>
                </section>
            </section>}
        </div>
        {result && <section className={panelClass} aria-label="Allocation simulation result">
            <h4 className="font-semibold">{result.is_simulation ? "Simulation result" : `Committed allocation run ${result.run}`}</h4>
            {!result.is_simulation && <Link className="text-sm text-primary underline" to={`/licenses/${licenseId}/overview?tab=planning`}>View licence planning results</Link>}
            {!!result.warnings.length && <ul className="mt-2 rounded-md border p-2 text-sm">{result.warnings.map((warning) => <li key={warning}>{warning}</li>)}</ul>}
            <div className="mt-3 overflow-x-auto">
                <table className="w-full min-w-[580px] text-left text-sm">
                    <thead className="text-xs text-muted-foreground"><tr><th>Priority</th><th>Target</th><th>Quantity</th><th>CIF</th><th>Actual rate</th><th>Calculation</th></tr></thead>
                    <tbody>{result.details.map((detail, index) => <tr key={`${detail.target_id}-${index}`} className="border-t">
                        <td className="p-2">{detail.priority}</td><td>{String(detail.metadata.name ?? detail.target_id)}</td>
                        <td>{detail.quantity}</td><td>{detail.cif}</td><td>{detail.actual_rate}</td>
                        <td>
                            {String(detail.metadata.explanation ?? `${detail.quantity} × ${detail.actual_rate}`)}
                            {typeof detail.metadata.price_band_name === "string" && <div className="text-xs text-muted-foreground">
                                {detail.metadata.price_band_name} · Source rate {String(detail.metadata.observed_source_rate)}
                            </div>}
                        </td>
                    </tr>)}</tbody>
                </table>
            </div>
            <dl className="mt-3 grid gap-2 text-sm md:grid-cols-4">
                {Object.entries(result.reconciliation).map(([key, value]) => <div key={key}>
                    <dt className="text-xs capitalize text-muted-foreground">{key.replace(/_/g, " ")}</dt><dd className="font-medium">{value}</dd>
                </div>)}
            </dl>
        </section>}
        {draft?.status === "PUBLISHED" && <section className={panelClass} aria-label="Saved planning results">
            <h4 className="font-semibold">Saved planning results</h4>
            {plansQuery.isLoading ? <p className="text-sm">Loading plan lines…</p>
                : plansQuery.isError ? <p role="alert" className="text-sm text-destructive">Unable to load saved plan lines.</p>
                : <CommittedPlanLines rows={plansQuery.data?.filter((row) => row.allocation_provenance?.allocation_configuration_id === draft.id) ?? []} />}
        </section>}
    </div>;
}

function CommittedPlanLines({ rows }: { rows: CommittedPlanLine[] }) {
    if (!rows.length) return <p className="text-sm text-muted-foreground">Commit an allocation run to generate plan lines.</p>;
    const columns: [string, keyof CommittedPlanLine, number][] = [
        ["Planned quantity", "planned_quantity", 3], ["Planned CIF", "planned_cif_fc", 2],
        ["BOE quantity", "boe_used_quantity", 3], ["BOE CIF", "boe_used_cif", 2],
        ["Allotted quantity", "unlinked_allotment_quantity", 3], ["Allotted CIF", "unlinked_allotment_cif", 2],
        ["Remaining quantity", "effective_remaining_quantity", 3], ["Remaining CIF", "effective_remaining_cif", 2],
    ];
    return <div className="mt-2 overflow-x-auto">
        <table className="w-full min-w-[960px] text-sm">
            <thead className="text-muted-foreground"><tr>
                <th className="p-2 text-left">Source import item</th><th className="p-2 text-left">Reporting item</th>
                {columns.map(([label]) => <th key={label} className="p-2 text-right">{label}</th>)}
            </tr></thead>
            <tbody>{rows.map((row) => <tr key={row.id} className="border-t">
                <td className="p-2">Sr. {row.serial_number} · {row.item_description}</td>
                <td className="p-2">{row.item_name_label}</td>
                {columns.map(([label, key, digits]) => <td key={label} className="whitespace-nowrap p-2 text-right tabular-nums">
                    {row[key] != null ? Number(row[key]).toLocaleString("en-IN", { minimumFractionDigits: digits, maximumFractionDigits: digits }) : "—"}
                </td>)}
            </tr>)}</tbody>
        </table>
    </div>;
}
