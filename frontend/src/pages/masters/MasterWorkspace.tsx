import { useContext } from "react";
import { Navigate } from "react-router-dom";
import { useParams } from "react-router-dom";
import { AuthContext } from "../../context/AuthContext";
import { LinkTabs, useWorkspaceRoute } from "@/components/workspace";
import { masterEntities } from "../../routes/config";
import { USER_ADMIN_ROLES } from "../../routes/authorizationRoles";
import MasterList from "./MasterList";

/**
 * One Master Data workspace for /masters/:entity, /create and /:id/edit.
 * The list stays mounted (filters live in the query string, kept on every transition); create/edit open
 * MasterList's drawer. Entities with nested rows still get the full-page form from MasterList.
 */
export default function MasterWorkspace() {
    const { entity } = useParams();
    const route = useWorkspaceRoute(`/masters/${entity}`);
    const { hasAnyRole } = useContext(AuthContext);
    // Same guard the old /create and /:id/edit routes had.
    if ((route.mode === "create" || route.mode === "edit") && !hasAnyRole(USER_ADMIN_ROLES)) return <Navigate to="/403" replace />;
    // A bare /masters/:entity/:id is not a route today; send it to the list.
    if (route.mode === "view") return <Navigate to={`/masters/${entity}${route.search}`} replace />;
    return (
        <>
            <LinkTabs label="Master data" tabs={masterEntities.filter((m) => !(m as { deprecated?: boolean }).deprecated && (!m.roles || hasAnyRole(m.roles)))} />
            <MasterList workspace={route} />
        </>
    );
}
