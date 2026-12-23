import { useContext, useRef, useSyncExternalStore } from "react";

import api from "@/api/axios";
import DebouncedAsyncSelect from "@/components/DebouncedAsyncSelect";
import { AuthContext } from "@/context/AuthContext";
import { useAutoSaveSelection } from "@/hooks/useAutoSaveSelection";

import { applySaved, savedLineItems, subscribeSavedLineItems, type ItemName } from "./lineItemNamesStore";

export default function LineItemNamesSelect({ licenseId, licenseNumber, importItemId, serial, initial, onSaved }: {
    licenseId: number; licenseNumber: string; importItemId: number; serial?: number | null; initial: ItemName[]; onSaved?: () => void;
}) {
    const { user } = useContext(AuthContext);
    const persisted = useSyncExternalStore(subscribeSavedLineItems, () => savedLineItems.get(importItemId) ?? initial);
    const allowChapter = useRef(false);  // set by "Add exception": accept an HSN outside the item's usual chapters, once
    const lastTry = useRef<ItemName[] | null>(null);
    const selection = useAutoSaveSelection(persisted, async (next: ItemName[], previous: ItemName[]) => {
        const itemIds = next.map(({ id }) => id);
        if (itemIds.length === previous.length && previous.every(({ id }) => itemIds.includes(id))) return previous;
        const { data } = await api.post(`licenses/${licenseId}/import-item-names/save/?return=changes`, {
            extend_sion: true,
            allow_multiple: true,
            allow_new_hsn_chapter: allowChapter.current,
            changes: [{ import_item_id: importItemId, item_ids: itemIds, expected_item_ids: previous.map(({ id }) => id), scope: "global" }],
        }).catch((failure: { response?: { data?: { detail?: unknown } } }) => {
            const detail = failure.response?.data?.detail;
            throw new Error(typeof detail === "string" ? detail : "Item Names could not be saved. Try again.");
        });
        const result = data.propagation?.find((entry: { import_item_id: number }) => entry.import_item_id === importItemId) as {
            applied_ids: number[]; approval: { items?: ItemName[]; item?: ItemName | null }; conflict_details?: { import_item_id: number; reason: string }[];
        } | undefined;
        if (!result || !Array.isArray(result.applied_ids) || !result.approval) throw new Error("The server did not confirm the affected rows.");
        if (!result.applied_ids.includes(importItemId)) {
            throw new Error(result.conflict_details?.find((entry) => entry.import_item_id === importItemId)?.reason ?? "The server did not apply the change to this line.");
        }
        const confirmed = result.approval.items ?? (result.approval.item ? [result.approval.item] : []);
        applySaved(result.applied_ids, confirmed);  // all similar lines, in every licence, now carry these names
        onSaved?.();
        return confirmed;
    });
    return (
        <div className="min-w-[14rem]">
            <DebouncedAsyncSelect
                endpoint="masters/item-names/?is_active=true"
                value={selection.value}
                onChange={(_ids: number[], options: { value: number; label: string }[]) => {
                    const unique = new Map(options.map(({ value, label }) => [value, { id: value, name: label }]));
                    lastTry.current = [...unique.values()];
                    void selection.change(lastTry.current);
                }}
                ariaLabel={`Item Names for ${licenseNumber}, serial ${serial ?? importItemId}`}
                placeholder="Search Item Names…"
                isMulti isClearable={false} closeMenuOnSelect={false} portalMenu debounceDelay={200} searchCacheScope={user?.id}
            />
            <div className="mt-0.5 flex justify-between text-[10px] text-muted-foreground">
                <span role="status">{selection.status || "Saves for all similar lines"}</span>
            </div>
            {selection.error && <p role="alert" className="mt-0.5 text-[10px] text-destructive">{selection.error}</p>}
            {selection.error.includes("outside the chapters used by") && lastTry.current && (
                <button type="button" className="mt-0.5 text-[10px] text-primary underline"
                    onClick={() => { allowChapter.current = true; void selection.change(lastTry.current!).finally(() => { allowChapter.current = false; }); }}>
                    Add exception (allow this HSN chapter)
                </button>
            )}
        </div>
    );
}
