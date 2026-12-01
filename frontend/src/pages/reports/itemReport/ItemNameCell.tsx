import { memo, useCallback, useContext, useSyncExternalStore } from "react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import DebouncedAsyncSelect from "@/components/DebouncedAsyncSelect";
import { AuthContext } from "@/context/AuthContext";
import { useAutoSaveSelection } from "@/hooks/useAutoSaveSelection";
import api from "@/api/axios";
import type { LicenceItemRow } from "./LicenceItemList";
import type { ItemName, ItemNameApproval, ItemNameUpdates } from "./itemNameUpdates";

export default memo(function ItemNameCell({ row, updates, requestedAt, editable }: {
    row: LicenceItemRow;
    updates: ItemNameUpdates;
    requestedAt: number;
    editable: boolean;
}) {
    const subscribe = useCallback((listener: () => void) => updates.subscribe(row.id, listener), [updates, row.id]);
    const snapshot = useCallback(() => updates.get(row.id, requestedAt) ?? row.item_names, [updates, row, requestedAt]);
    const names = useSyncExternalStore(subscribe, snapshot, snapshot);
    const { user } = useContext(AuthContext);

    const selection = useAutoSaveSelection(names, async (next: ItemName[], previous: ItemName[]) => {
        const itemIds = next.map(({ id }) => id);
        if (itemIds.length === previous.length && previous.every(({ id }) => itemIds.includes(id))) {
            return previous;
        }

        const { data } = await api.post(`licenses/${row.license_id}/import-item-names/save/?return=changes`, {
            extend_sion: true,
            allow_multiple: true,
            changes: [{ import_item_id: row.id, item_ids: itemIds, expected_item_ids: previous.map(({ id }) => id), scope: "global" }],
        }).catch((failure: { response?: { data?: { detail?: unknown } } }) => {
            const detail = failure.response?.data?.detail;
            throw new Error(typeof detail === "string" ? detail : "Item Name could not be saved. Try again.");
        });
        const result = data.propagation?.find((entry: { import_item_id: number }) => entry.import_item_id === row.id) as {
            applied_ids: number[];
            approval: ItemNameApproval;
            conflicts: number;
            conflict_details?: { import_item_id: number; reason: string }[];
            overridden: number;
            mapping_change?: number;
        } | undefined;
        if (!result || !Array.isArray(result.applied_ids) || !result.approval) {
            throw new Error("The server did not confirm the affected rows.");
        }
        const confirmed = result.approval.items ?? (result.approval.item ? [result.approval.item] : []);
        updates.apply(result.applied_ids, confirmed, result.mapping_change ?? data.mapping_change);
        if (result.conflicts || result.overridden) {
            toast.warning(`Updated ${result.applied_ids.length}. Skipped ${result.conflicts} conflicts and ${result.overridden} overrides.`);
        }
        if (!result.applied_ids.includes(row.id)) {
            const conflict = result.conflict_details?.find(entry => entry.import_item_id === row.id);
            throw new Error(conflict?.reason ?? "The server did not apply the change to this row.");
        }
        if (confirmed.length !== itemIds.length || confirmed.some(({ id }) => !itemIds.includes(id))) {
            throw new Error("The server returned a different selection.");
        }
        return confirmed;
    });

    const chips = names.length ? (
        <div className="flex min-w-0 flex-wrap gap-1">
            {names.map(({ id, name }) => <Badge key={id} variant="secondary" className="whitespace-normal break-words">{name}</Badge>)}
        </div>
    ) : <span className="text-muted-foreground">—</span>;

    if (!editable || !row.product_description?.trim()) return chips;

    const label = `${row.license_number}, serial ${row.serial_number ?? row.id}`;
    return (
        <div className="min-w-0">
            <DebouncedAsyncSelect
                endpoint="masters/item-names/?is_active=true"
                value={selection.value}
                onChange={(_ids: number[], options: { value: number; label: string }[]) => {
                    const unique = new Map(options.map(({ value, label }) => [value, { id: value, name: label }]));
                    void selection.change([...unique.values()]);
                }}
                ariaLabel={`Item Names for ${label}`}
                placeholder="Search Item Names…"
                isMulti
                isClearable={false}
                closeMenuOnSelect={false}
                portalMenu
                debounceDelay={200}
                searchCacheScope={user?.id}
            />
            <div className="mt-1 flex flex-wrap justify-between gap-x-2 text-xs text-muted-foreground">
                <span role="status">{selection.status || "Auto-save enabled"}</span>
                <span>{selection.value.length} selected</span>
            </div>
            {selection.error && <p role="alert" className="mt-1 text-xs text-destructive">{selection.error}</p>}
        </div>
    );
});
