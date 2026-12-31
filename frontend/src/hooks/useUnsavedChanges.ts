import { useCallback, useEffect } from "react";

/**
 * Warn before losing unsaved form edits.
 *
 * - While `isDirty`, closing/reloading the tab triggers the browser's native "Leave site?" prompt.
 * - Returns `guardClose(close)`: use it for Cancel buttons and drawer/dialog close handlers.
 *   It runs `close` immediately when clean, otherwise asks `confirmDiscard` first.
 *
 * In-app route changes are NOT blocked: the app uses BrowserRouter and React Router's
 * `useBlocker` needs a data router. shortcut: upgrade when the router is migrated.
 */
export function useUnsavedChanges(
    isDirty: boolean,
    confirmDiscard: () => Promise<boolean> | boolean = () => window.confirm("Discard unsaved changes?")
) {
    useEffect(() => {
        if (!isDirty) return;
        const onBeforeUnload = (e: BeforeUnloadEvent) => {
            e.preventDefault();
            e.returnValue = ""; // required by Chromium to show the prompt
        };
        window.addEventListener("beforeunload", onBeforeUnload);
        return () => window.removeEventListener("beforeunload", onBeforeUnload);
    }, [isDirty]);

    return useCallback(
        async (close: () => void) => {
            if (!isDirty || (await confirmDiscard())) close();
        },
        [isDirty, confirmDiscard]
    );
}
