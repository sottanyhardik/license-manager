import { useState, useEffect, useMemo, useRef, useId } from "react";
import { toast } from "sonner";
import AsyncCreatableSelect from "react-select/async-creatable";
import AsyncSelect from "react-select/async";
import {
    Plus, X, FileText, FileArchive, Loader2,
} from "lucide-react";

import api from "../api/axios";
import { formatDashboardDate } from "@/utils/dashboardDate";
import { formatCifUsd } from "@/features/licenses/licenceFormat";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

/**
 * Reusable Transfer Letter Form — used by Allotment, BOE and Trade pages.
 */
export default function TransferLetterForm({
    instanceId,
    instanceType,
    instanceIdentifier,
    items,
    disabled = false,
    onSuccess,
    onError,
    embedded = false,
    onSelectionCountChange,
}: {
    instanceId?: string | number;
    instanceType?: string;
    instanceIdentifier?: string;
    items?: Record<string, any>[];
    disabled?: boolean;
    onSuccess?: (msg: string) => void;
    onError?: (msg: string) => void;
    embedded?: boolean;
    onSelectionCountChange?: (count: number) => void;
}) {
    const [parties, setParties] = useState([
        { id: 1, company: null, addressLine1: "", addressLine2: "", template: null },
    ]);
    const formId = useId();
    const nextPartyId = useRef(2);
    const submitting = useRef(false);
    const previousItems = useRef(items ?? []);
    const [licenseEdits, setLicenseEdits] = useState<Record<string, any>>({});
    const [generating, setGenerating] = useState(null);
    const [selectedItems, setSelectedItems] = useState(items?.map((item) => item.id) || []);
    const [defaultTemplate, setDefaultTemplate] = useState(null);

    useEffect(() => {
        const previous = previousItems.current;
        const next = items ?? [];
        previousItems.current = next;
        setSelectedItems((selected) => {
            const selectedIds = new Set(selected);
            const deselectedLicences = new Set(previous.filter((item) => !selectedIds.has(item.id))
                .map((item) => String(item.license_number || "-")));
            return next.filter((item) => !deselectedLicences.has(String(item.license_number || "-")))
                .map((item) => item.id);
        });
    }, [items]);

    // Default the Template dropdown to "GE" (Global Exim) for every recipient,
    // while still letting the user pick a different template.
    useEffect(() => {
        (async () => {
            try {
                const { data } = await api.get(`masters/transfer-letters/?search=GE`);
                const list = data.results || data || [];
                const match = list.find((tl) => (tl.name || "").trim().toLowerCase() === "ge");
                if (!match) return;
                const opt = { value: match.id, label: match.name };
                setDefaultTemplate(opt);
                setParties((prev) => prev.map((p) => (p.template ? p : { ...p, template: opt })));
            } catch { /* no default template available — leave manual selection */ }
        })();
    }, []);

    const groupedItems = useMemo(() => {
        const groups: Record<string, { license_number: string; purchase_status: any; item_ids: any[]; total_cif: number }> = {};
        (items || []).forEach((item) => {
            const key = String(item.license_number || "-");
            if (!groups[key]) {
                groups[key] = { license_number: key, purchase_status: item.purchase_status, item_ids: [], total_cif: 0 };
            }
            groups[key].item_ids.push(item.id);
            groups[key].total_cif += parseFloat(String(item.cif_fc || 0));
        });
        return Object.values(groups);
    }, [items]);

    const loadCompanyOptions = async (inputValue) => {
        try {
            const { data } = await api.get("masters/companies/", { params: { search: inputValue } });
            return (data.results || data || []).map((c) => ({ value: c.id, label: c.name, ...c }));
        } catch { return []; }
    };

    const loadTransferLetterOptions = async (inputValue) => {
        try {
            const { data } = await api.get("masters/transfer-letters/", { params: { search: inputValue || "" } });
            return (data.results || data || []).map((tl) => ({ value: tl.id, label: tl.name }));
        } catch { return []; }
    };

    const addParty = () => {
        const id = nextPartyId.current++;
        setParties((prev) => [...prev, { id, company: null, addressLine1: "", addressLine2: "", template: defaultTemplate }]);
    };
    const removeParty = (id) => setParties((prev) => prev.filter((p) => p.id !== id));
    const updateParty = (id, updates) => setParties((prev) => prev.map((p) => (p.id === id ? { ...p, ...updates } : p)));

    const handlePartyCompanyChange = async (id, selectedCompany, actionMeta) => {
        if (!selectedCompany) {
            updateParty(id, { company: null, addressLine1: "", addressLine2: "" });
            return;
        }
        const current = parties.find((party) => party.id === id);
        updateParty(id, { company: selectedCompany });
        if (actionMeta.action === "create-option") return;
        try {
            const { data } = await api.get(`masters/companies/${selectedCompany.value}/`);
            setParties((previous) => previous.map((party) => party.id !== id || party.company !== selectedCompany ? party : {
                ...party,
                addressLine1: party.addressLine1 === current?.addressLine1 ? data.address_line_1 || "" : party.addressLine1,
                addressLine2: party.addressLine2 === current?.addressLine2 ? data.address_line_2 || "" : party.addressLine2,
            }));
        } catch {
            toast.error("Failed to fetch company details");
        }
    };

    const handleLicenseEdit = (licenseNumber, value) =>
        setLicenseEdits((prev) => ({ ...prev, [licenseNumber]: value }));

    const isGroupSelected = (licenseNumber) => {
        const group = groupedItems.find((g) => g.license_number === licenseNumber);
        return group?.item_ids.every((id) => selectedItems.includes(id)) ?? false;
    };

    const toggleGroup = (licenseNumber) => {
        const group = groupedItems.find((g) => g.license_number === licenseNumber);
        if (!group) return;
        if (isGroupSelected(licenseNumber)) {
            setSelectedItems((prev) => prev.filter((id) => !group.item_ids.includes(id)));
        } else {
            setSelectedItems((prev) => [...new Set([...prev, ...group.item_ids])]);
        }
    };

    const validParties = parties.filter((p) => (p.company?.label || "").trim() && p.template);
    const selectedGroups = groupedItems.filter((group) => isGroupSelected(group.license_number));
    const selectedCount = selectedGroups.length;
    const cifFor = (group: (typeof groupedItems)[number]) => String(licenseEdits[group.license_number] ?? group.total_cif.toFixed(2));
    const isValidCif = (value: string) => value.trim() !== "" && Number.isFinite(Number(value)) && Number(value) >= 0;
    const invalidCif = selectedGroups.some((group) => !isValidCif(cifFor(group)));
    const totalCif = selectedGroups.reduce((total, group) => total + Number(cifFor(group)), 0);

    useEffect(() => { onSelectionCountChange?.(selectedCount); }, [onSelectionCountChange, selectedCount]);

    const recipientErrors = new Map<number, string>();
    const recipientKeys = new Set<string>();
    for (const party of parties) {
        const name = (party.company?.label || "").trim();
        if (!name) {
            if (party.addressLine1.trim() || party.addressLine2.trim()) recipientErrors.set(party.id, "Enter a company name.");
            continue;
        }
        if (!party.template) {
            recipientErrors.set(party.id, "Select a template.");
            continue;
        }
        const key = JSON.stringify([name, party.addressLine1, party.addressLine2, String(party.template.value)]
            .map((value) => value.trim().toLowerCase()));
        if (recipientKeys.has(key)) recipientErrors.set(party.id, "This recipient and template are already listed.");
        recipientKeys.add(key);
    }

    const validationMessage = recipientErrors.size > 0 ? "Resolve the highlighted recipient details."
        : validParties.length === 0 ? "Add a recipient and select a template."
        : selectedCount === 0 ? "Select at least one licence."
        : invalidCif ? "Enter a non-negative CIF value for each selected licence."
        : "";
    const genDisabled = generating !== null || disabled || Boolean(validationMessage);

    const handleGenerate = async (includeLicenseCopy = true, format = "zip") => {
        if (genDisabled || submitting.current) return;
        submitting.current = true;
        if (format === "pdf") setGenerating("pdf");
        else setGenerating(includeLicenseCopy ? "with_copy" : "without_copy");

        const filteredCifEdits: Record<string, any> = {};
        groupedItems.forEach((group) => {
            const editedTotal = licenseEdits[group.license_number];
            if (editedTotal !== undefined) {
                const activeIds = group.item_ids.filter((id) => selectedItems.includes(id));
                activeIds.forEach((id, idx) => { filteredCifEdits[id] = idx === 0 ? editedTotal : "0"; });
            }
        });

        const requestData = {
            parties: validParties.map((p) => ({
                company_name: (p.company?.label || "").trim(),
                address_line1: p.addressLine1.trim(),
                address_line2: p.addressLine2.trim(),
                template_id: p.template?.value || p.template,
            })),
            cif_edits: filteredCifEdits,
            include_license_copy: format === "pdf" ? true : includeLicenseCopy,
            selected_items: selectedItems,
            include_todays_date: true,
            format,
        };

        try {
            const endpoint = instanceType === "allotment"
                ? `/allotment-actions/${instanceId}/generate-transfer-letter/`
                : instanceType === "trade"
                ? `/trades/${instanceId}/generate-transfer-letter/`
                : `/bill-of-entries/${instanceId}/generate-transfer-letter/`;

            const response = await api.post(endpoint, requestData, { responseType: "blob" });
            const identifier = instanceIdentifier || instanceId;
            const url = window.URL.createObjectURL(new Blob([response.data]));
            const link = document.createElement("a");
            link.href = url;
            link.setAttribute("download", format === "pdf"
                ? `TransferLetter_${instanceType}_${identifier}.pdf`
                : `TransferLetter_${instanceType}_${identifier}_${includeLicenseCopy ? "WithCopy" : "WithoutCopy"}.zip`);
            document.body.appendChild(link);
            link.click();
            link.remove();
            window.URL.revokeObjectURL(url);

            onSuccess?.(format === "pdf"
                ? `Transfer letter PDF generated`
                : validParties.length > 1
                ? `Transfer letters for ${validParties.length} parties generated`
                : `Transfer letter ${includeLicenseCopy ? "with" : "without"} license copy generated`);
        } catch (err) {
            onError?.(err.response?.data?.error || "Failed to generate transfer letter");
        } finally {
            submitting.current = false;
            setGenerating(null);
        }
    };

    const psColors: Record<string, { bg: string; color: string }> = {
        GE: { bg: "#DBEAFE", color: "#1E3A8A" },
        MI: { bg: "#D1FAE5", color: "var(--tb-success-text)" },
        CO: { bg: "#EDE9FE", color: "#5B21B6" },
        PP: { bg: "#FED7AA", color: "#7C2D12" },
        SM: { bg: "#FCE7F3", color: "#831843" },
        GO: { bg: "#E2E8F0", color: "#1E293B" },
    };
    const getPsStyle = (s: string) => psColors[s] || { bg: "var(--tb-sunken)", color: "var(--tb-text-secondary)" };

    return (
        <div className="space-y-3 px-3 py-3">
            {!embedded && <h2 className="text-sm font-semibold">Generate Transfer Letter</h2>}
            <p className="text-xs text-muted-foreground">
                Document date <span className="ml-1 font-medium text-foreground">{formatDashboardDate(new Date(), { timeZone: "Asia/Kolkata" })}</span>
            </p>
            <div className="grid min-w-0 gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
                <section aria-label="Recipient management" className="min-w-0 space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                        <h3 className="text-sm font-semibold">Recipients</h3>
                        <Button type="button" variant="outline" size="sm" onClick={addParty} disabled={disabled || generating !== null}>
                            <Plus className="size-3.5" />Add Party
                        </Button>
                    </div>
                    {parties.map((party, index) => {
                        const prefix = `${formId}-${party.id}`;
                        const error = recipientErrors.get(party.id);
                        return (
                            <fieldset key={party.id} disabled={disabled || generating !== null} className="min-w-0 rounded-md border border-border/70 px-2.5 pb-2.5">
                                <legend className="px-1 text-xs font-medium text-muted-foreground">Recipient {index + 1}</legend>
                                <div className="grid gap-2 sm:grid-cols-2">
                                    <div className="min-w-0">
                                        <label htmlFor={`${prefix}-company`} className="text-xs font-medium">Company Name</label>
                                        <AsyncCreatableSelect
                                            inputId={`${prefix}-company`}
                                            value={party.company}
                                            onChange={(value, action) => handlePartyCompanyChange(party.id, value, action)}
                                            loadOptions={loadCompanyOptions}
                                            cacheOptions
                                            placeholder="Search or enter company"
                                            isClearable
                                            formatCreateLabel={(value) => `Use custom company "${value}"`}
                                            isDisabled={disabled || generating !== null}
                                            classNamePrefix="react-select"
                                            className="text-xs"
                                        />
                                        {party.company && <span className="text-xs text-muted-foreground">{party.company.__isNew__ ? "Custom company" : "Saved company"}</span>}
                                    </div>
                                    <div className="min-w-0">
                                        <label htmlFor={`${prefix}-template`} className="text-xs font-medium">Template</label>
                                        <AsyncSelect
                                            inputId={`${prefix}-template`}
                                            value={party.template}
                                            onChange={(value) => updateParty(party.id, { template: value })}
                                            loadOptions={loadTransferLetterOptions}
                                            defaultOptions cacheOptions
                                            placeholder="Select template"
                                            isClearable isDisabled={disabled || generating !== null}
                                            classNamePrefix="react-select"
                                            className="text-xs"
                                        />
                                    </div>
                                    <div>
                                        <label htmlFor={`${prefix}-address-1`} className="text-xs font-medium">Address Line 1</label>
                                        <Input id={`${prefix}-address-1`} className="h-8 text-xs" value={party.addressLine1}
                                            onChange={(event) => updateParty(party.id, { addressLine1: event.target.value })} />
                                    </div>
                                    <div>
                                        <label htmlFor={`${prefix}-address-2`} className="text-xs font-medium">Address Line 2</label>
                                        <Input id={`${prefix}-address-2`} className="h-8 text-xs" value={party.addressLine2}
                                            onChange={(event) => updateParty(party.id, { addressLine2: event.target.value })} />
                                    </div>
                                </div>
                                {(error || parties.length > 1) && (
                                    <div className="mt-1 flex flex-wrap items-center justify-between gap-2">
                                        {error && <p role="alert" className="text-xs text-destructive">{error}</p>}
                                        {parties.length > 1 && <Button type="button" variant="ghost" size="sm" className="ml-auto h-7" aria-label={`Remove recipient ${index + 1}`} onClick={() => removeParty(party.id)}><X className="size-3.5" />Remove</Button>}
                                    </div>
                                )}
                            </fieldset>
                        );
                    })}
                </section>
                <section aria-label="Items for Transfer Letter" className="min-w-0 space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                        <h3 className="text-sm font-semibold">Items for Transfer Letter</h3>
                        <span className="text-xs text-muted-foreground" aria-live="polite">{selectedCount} of {groupedItems.length} selected</span>
                    </div>
                    {groupedItems.length ? (
                        <div className="max-h-96 overflow-auto rounded-md border border-border">
                            <table className="w-full min-w-[25rem] text-xs">
                                <thead className="sticky top-0 z-10 border-b bg-muted text-left text-muted-foreground">
                                    <tr>
                                        <th scope="col" className="px-2 py-2">Serial No.</th>
                                        <th scope="col" className="px-2 py-2">Licence Number</th>
                                        <th scope="col" className="px-2 py-2">Purchase Status</th>
                                        <th scope="col" className="px-2 py-2 text-right">Total CIF FC</th>
                                        <th scope="col" className="px-2 py-2 text-center">Select</th>
                                    </tr>
                                </thead>
                                <tbody className="divide-y divide-border/50">
                                    {groupedItems.map((group, index) => {
                                        const selected = isGroupSelected(group.license_number);
                                        const displayCif = cifFor(group);
                                        const invalid = selected && !isValidCif(displayCif);
                                        const psStyle = getPsStyle(group.purchase_status);
                                        return (
                                            <tr key={group.license_number} className={selected ? "" : "text-muted-foreground"}>
                                                <td className="px-2 py-1.5 tabular-nums">{index + 1}</td>
                                                <td className="px-2 py-1.5 font-mono font-semibold">{group.license_number}</td>
                                                <td className="px-2 py-1.5">
                                                    <span className="rounded px-1.5 py-0.5 font-semibold" style={{ background: psStyle.bg, color: psStyle.color }}>{group.purchase_status || "N/A"}</span>
                                                </td>
                                                <td className="px-2 py-1.5">
                                                    <Input type="number" min="0" step="0.01" value={displayCif}
                                                        className="ml-auto h-8 w-28 text-right text-xs tabular-nums"
                                                        aria-label={`Letter CIF for ${group.license_number}`} aria-invalid={invalid}
                                                        disabled={disabled || generating !== null || !selected}
                                                        onChange={(event) => handleLicenseEdit(group.license_number, event.target.value)} />
                                                </td>
                                                <td className="px-2 py-1.5 text-center">
                                                    <input type="checkbox" checked={selected} aria-label={`Select ${group.license_number}`}
                                                        className="size-4 align-middle accent-primary"
                                                        onChange={() => toggleGroup(group.license_number)} disabled={disabled || generating !== null} />
                                                </td>
                                            </tr>
                                        );
                                    })}
                                </tbody>
                                <tfoot className="border-t bg-muted/40 font-semibold">
                                    <tr><th scope="row" colSpan={3} className="px-2 py-2 text-right">Selected CIF FC</th>
                                        <td className="px-2 py-2 text-right tabular-nums">{invalidCif ? "—" : formatCifUsd(totalCif)}</td><td /></tr>
                                </tfoot>
                            </table>
                        </div>
                    ) : <p className="text-xs text-muted-foreground">No licences are available for this letter.</p>}
                </section>
            </div>
            <div className="flex flex-wrap items-end justify-between gap-2 border-t border-border pt-3">
                <div className="space-y-1 text-xs text-muted-foreground">
                    <p>{selectedCount} selected · {validParties.length} {validParties.length === 1 ? "recipient" : "recipients"} · {invalidCif ? "CIF unavailable" : formatCifUsd(totalCif)}</p>
                    {validationMessage && <p role="status">{validationMessage}</p>}
                </div>
                <div className="flex flex-wrap items-center gap-2">
                    <Button type="button" variant="outline" size="sm" onClick={() => handleGenerate(false, "zip")} disabled={genDisabled}>
                        {generating === "without_copy" ? <Loader2 className="size-3.5 animate-spin" /> : <FileArchive className="size-3.5" />}
                        {generating === "without_copy" ? "Generating…" : "ZIP Without Copy"}
                    </Button>
                    <Button type="button" variant="outline" size="sm" onClick={() => handleGenerate(true, "zip")} disabled={genDisabled}>
                        {generating === "with_copy" ? <Loader2 className="size-3.5 animate-spin" /> : <FileArchive className="size-3.5" />}
                        {generating === "with_copy" ? "Generating…" : "ZIP With Copy"}
                    </Button>
                    <Button type="button" size="sm" onClick={() => handleGenerate(true, "pdf")} disabled={genDisabled}>
                        {generating === "pdf" ? <Loader2 className="size-3.5 animate-spin" /> : <FileText className="size-3.5" />}
                        {generating === "pdf" ? "Generating…" : "Generate Transfer Letter PDF"}
                    </Button>
                </div>
            </div>
        </div>
    );
}
