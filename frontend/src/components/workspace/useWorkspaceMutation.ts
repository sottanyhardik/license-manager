import { useCallback } from "react";
import { useQueryClient, type QueryKey } from "@tanstack/react-query";
import { toast } from "sonner";
import { useSubmitLock } from "@/hooks/useSubmitLock";

/**
 * Submit lock + backend-confirmed success + invalidation. `fn` is the API call; only after it resolves
 * (2xx) do the toast, the invalidation of `keys` and `onSuccess` (e.g. close the drawer) run. Errors propagate
 * to the caller so the drawer stays open with the backend's field errors.
 */
export function useWorkspaceMutation(keys: readonly QueryKey[]) {
    const qc = useQueryClient();
    const { submitting, run } = useSubmitLock();
    const invalidate = useCallback(() => Promise.all(keys.map((queryKey) => qc.invalidateQueries({ queryKey }))), [qc, keys]);
    const mutate = useCallback(
        <T,>(fn: () => Promise<T>, opts: { success?: string; onSuccess?: (result: T) => void } = {}) =>
            run(async () => {
                const result = await fn();
                if (opts.success) toast.success(opts.success);
                await invalidate();
                opts.onSuccess?.(result);
                return result;
            }),
        [run, invalidate]
    );
    return { submitting, mutate, invalidate };
}
