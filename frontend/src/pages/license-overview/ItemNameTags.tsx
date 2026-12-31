import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import AsyncSelect from "react-select/async";
import { Check, Loader2, Pencil, Plus, X } from "lucide-react";
import { toast } from "sonner";
import api from "@/api/axios";
import { normalizeItemOptions } from "@/components/licenseBalanceHelpers";
import { updateCachedItem, type LicenseDetailItem } from "./useLicenseDetail";

type Tag = { id: number; name: string };
type Option = { value: number; label: string };

interface Props {
    licenseId: string | number;
    item: LicenseDetailItem;
    /** Limits the picker to item names of the licence's norm class. */
    normClass?: string | null;
    canEdit: boolean;
}

const selectStyles = {
    control: (base: object) => ({ ...base, minHeight: 32, fontSize: 14, minWidth: 220 }),
    menuPortal: (base: object) => ({ ...base, zIndex: 9999 }),
    menu: (base: object) => ({ ...base, minWidth: 260, width: "max-content" }),
    option: (base: object) => ({ ...base, whiteSpace: "nowrap" as const }),
};

const errorText = (e: any, fallback: string) => e?.response?.data?.detail || e?.response?.data?.error || fallback;

/**
 * The item-name tags on one licence import item. Remove and Add write straight away
 * (optimistic, reverted on failure); the pencil edits the whole set and saves it once.
 * Every write is `PATCH license-items/<id>/ { items: [ids] }`.
 */
export default function ItemNameTags({ licenseId, item, normClass, canEdit }: Props) {
    const qc = useQueryClient();
    const tags: Tag[] = item.items_detail ?? [];
    const [adding, setAdding] = useState(false);
    const [editingAll, setEditingAll] = useState<Option[] | null>(null);
    const [busy, setBusy] = useState(false);

    const loadOptions = async (inputValue: string) => {
        try {
            const { data } = await api.get("masters/item-names/", {
                params: { search: inputValue, page_size: 50, ...(normClass ? { norm_class: normClass } : {}) },
            });
            return normalizeItemOptions(data);
        } catch {
            return [];
        }
    };

    const persist = async (next: Tag[]) => {
        const ids = next.map((t) => t.id);
        const previous = { items: item.items, items_detail: item.items_detail };
        updateCachedItem(qc, licenseId, item.id, { items: ids, items_detail: next });
        setBusy(true);
        try {
            await api.patch(`license-items/${item.id}/`, { items: ids });
            return true;
        } catch (e) {
            updateCachedItem(qc, licenseId, item.id, previous);
            toast.error(errorText(e, "Failed to update items"));
            return false;
        } finally {
            setBusy(false);
        }
    };

    const remove = (tagId: number) => persist(tags.filter((t) => t.id !== tagId));

    const add = (option: Option | null) => {
        setAdding(false);
        if (!option || tags.some((t) => t.id === option.value)) return;
        void persist([...tags, { id: option.value, name: option.label }]);
    };

    const saveAll = async () => {
        if (!editingAll) return;
        if (await persist(editingAll.map((o) => ({ id: o.value, name: o.label })))) {
            toast.success("Items updated successfully");
            setEditingAll(null);
        }
    };

    if (editingAll) {
        return (
            <div className="flex items-center gap-1">
                <AsyncSelect
                    isMulti
                    cacheOptions
                    defaultOptions
                    aria-label="Item names"
                    value={editingAll}
                    loadOptions={loadOptions}
                    onChange={(v) => setEditingAll([...(v as Option[])])}
                    placeholder="Select items…"
                    className="min-w-72 grow"
                    menuPortalTarget={document.body}
                    menuPosition="fixed"
                    styles={selectStyles}
                />
                <button type="button" title="Save item names" aria-label="Save item names" disabled={busy} onClick={saveAll} className="flex size-8 cursor-pointer items-center justify-center rounded bg-success text-white disabled:opacity-50">
                    <Check className="size-4" aria-hidden="true" />
                </button>
                <button type="button" title="Cancel" aria-label="Cancel editing item names" disabled={busy} onClick={() => setEditingAll(null)} className="flex size-8 cursor-pointer items-center justify-center rounded border border-border bg-card">
                    <X className="size-4" aria-hidden="true" />
                </button>
            </div>
        );
    }

    return (
        <div className="flex min-w-56 flex-wrap items-center gap-1">
            {tags.map((t) => (
                <span key={t.id} className="inline-flex items-center gap-1 rounded bg-muted px-1.5 py-0.5 text-xs">
                    {t.name}
                    {canEdit && (
                        <button type="button" title={`Remove ${t.name}`} aria-label={`Remove ${t.name}`} disabled={busy} onClick={() => remove(t.id)} className="cursor-pointer hover:text-destructive disabled:opacity-50">
                            <X className="size-3" aria-hidden="true" />
                        </button>
                    )}
                </span>
            ))}
            {tags.length === 0 && !adding && <span className="text-muted-foreground">—</span>}
            {canEdit && (adding ? (
                <div className="min-w-56">
                    <AsyncSelect
                        autoFocus
                        cacheOptions
                        defaultOptions
                        aria-label="Add item name"
                        loadOptions={loadOptions}
                        onChange={(o) => add(o as Option | null)}
                        onBlur={() => setAdding(false)}
                        placeholder="Add item…"
                        menuPortalTarget={document.body}
                        menuPosition="fixed"
                        styles={selectStyles}
                    />
                </div>
            ) : (
                <>
                    <button type="button" title="Add item" aria-label="Add item name" disabled={busy} onClick={() => setAdding(true)} className="inline-flex cursor-pointer items-center gap-0.5 rounded border border-primary/40 px-1.5 py-0.5 text-xs text-primary disabled:opacity-50">
                        <Plus className="size-3" aria-hidden="true" />Add
                    </button>
                    <button type="button" title="Edit all item names" aria-label="Edit all item names" onClick={() => setEditingAll(tags.map((t) => ({ value: t.id, label: t.name })))} className="cursor-pointer text-muted-foreground hover:text-foreground">
                        <Pencil className="size-3.5" aria-hidden="true" />
                    </button>
                </>
            ))}
            {busy && <Loader2 className="size-3.5 animate-spin text-muted-foreground" aria-hidden="true" />}
        </div>
    );
}
