export type ItemName = { id: number; name: string };

export type ItemNameApproval = { id: number; version: number; item: ItemName | null; items?: ItemName[] };

export function createItemNameUpdates() {
    const changes = new Map<number, { names: ItemName[]; savedAt: number; version?: number }>();
    const listeners = new Map<number, Set<() => void>>();
    const snapshotListeners = new Set<() => void>();
    let lastSave = -Infinity;

    return {
        get(id: number, requestedAt: number) {
            const change = changes.get(id);
            return change && change.savedAt >= requestedAt ? change.names : undefined;
        },
        subscribe(id: number, listener: () => void) {
            const rowListeners = listeners.get(id) ?? new Set();
            listeners.set(id, rowListeners);
            rowListeners.add(listener);
            return () => {
                rowListeners.delete(listener);
                if (!rowListeners.size) listeners.delete(id);
            };
        },
        subscribeToSnapshot(listener: () => void) {
            snapshotListeners.add(listener);
            return () => { snapshotListeners.delete(listener); };
        },
        hasChangesSince(requestedAt: number) {
            return lastSave >= requestedAt;
        },
        apply(ids: number[], names: ItemName[], version?: number) {
            const savedAt = performance.now();
            if (!ids.length) return;
            lastSave = savedAt;
            for (const id of ids) {
                const previous = changes.get(id);
                if (previous?.version != null && version != null && previous.version > version) continue;
                changes.set(id, { names, savedAt, version });
                listeners.get(id)?.forEach((listener) => listener());
            }
            snapshotListeners.forEach((listener) => listener());
        },
    };
}

export type ItemNameUpdates = ReturnType<typeof createItemNameUpdates>;
