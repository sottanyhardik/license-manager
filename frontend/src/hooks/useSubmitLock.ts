import { useCallback, useRef, useState } from "react";

/**
 * Prevent duplicate submissions. `run(fn)` ignores calls while a previous one is still
 * pending (a ref guards the same-tick double click that React state alone would miss),
 * exposes `submitting` for disabling buttons / showing a spinner, and always unlocks
 * afterwards. Errors from `fn` propagate to the caller unchanged.
 */
export function useSubmitLock() {
    const locked = useRef(false);
    const [submitting, setSubmitting] = useState(false);

    const run = useCallback(async <T,>(fn: () => Promise<T> | T): Promise<T | undefined> => {
        if (locked.current) return undefined;
        locked.current = true;
        setSubmitting(true);
        try {
            return await fn();
        } finally {
            locked.current = false;
            setSubmitting(false);
        }
    }, []);

    return { submitting, run };
}
