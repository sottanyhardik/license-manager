import { useRef, useState } from "react";

export function useAutoSaveSelection<T>(
    persisted: T[],
    persist: (next: T[], previous: T[]) => Promise<T[]>,
) {
    const queue = useRef<T[][]>([]);
    const saving = useRef(false);
    const [optimistic, setOptimistic] = useState<T[] | null>(null);
    const [status, setStatus] = useState<"Saving…" | "Saved" | "Save Failed" | "">("");
    const [error, setError] = useState("");

    async function change(next: T[]) {
        queue.current.push(next);
        setOptimistic(next);
        if (saving.current) return;

        saving.current = true;
        setStatus("Saving…");
        setError("");
        try {
            let confirmed = persisted;
            for (let pending = queue.current.shift(); pending; pending = queue.current.shift()) {
                confirmed = await persist(pending, confirmed);
            }
            setStatus("Saved");
        } catch (failure) {
            // Later snapshots may include the rejected change, so discard them too.
            queue.current = [];
            setStatus("Save Failed");
            setError(failure instanceof Error ? failure.message : "The selection could not be saved.");
        } finally {
            saving.current = false;
            setOptimistic(null);
        }
    }

    return { value: optimistic ?? persisted, change, status, error };
}
