import { useCallback, useMemo } from "react";
import { matchPath, useLocation, useNavigate } from "react-router-dom";

export type WorkspaceMode = "list" | "create" | "edit" | "view";

/**
 * Workspace state derived only from the URL under `base` (e.g. "/trades"):
 * "" -> list, "create", ":id/edit", ":id" -> view. Query string (filters, page, tab) is carried across
 * every transition so the list underneath keeps its filters and pagination.
 */
export function useWorkspaceRoute(base: string) {
    const { pathname, search } = useLocation();
    const navigate = useNavigate();

    const state = useMemo(() => {
        if (matchPath(`${base}/create`, pathname)) return { mode: "create" as WorkspaceMode, recordId: undefined };
        const edit = matchPath(`${base}/:id/edit`, pathname);
        if (edit) return { mode: "edit" as WorkspaceMode, recordId: edit.params.id };
        const view = matchPath(`${base}/:id`, pathname);
        if (view && view.params.id !== "create") return { mode: "view" as WorkspaceMode, recordId: view.params.id };
        return { mode: "list" as WorkspaceMode, recordId: undefined };
    }, [base, pathname]);

    const go = useCallback((path: string) => navigate({ pathname: path, search }), [navigate, search]);
    return {
        ...state,
        search,
        createHref: `${base}/create${search}`,
        openCreate: () => go(`${base}/create`),
        openEdit: (id: string | number) => go(`${base}/${id}/edit`),
        openView: (id: string | number) => go(`${base}/${id}`),
        close: () => go(base),
    };
}
