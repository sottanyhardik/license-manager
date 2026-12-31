import { useContext } from "react";
import { Navigate, useLocation } from "react-router-dom";

import { AuthContext } from "../context/AuthContext";
import MasterList from "../pages/masters/MasterList";

const MANAGER_PATH = /^\/allotments\/(create|[^/]+\/edit)\/?$/;

/**
 * The allotment list, plus the create/edit drawer on /allotments/create and /allotments/:id/edit.
 * The list is open to every allotment role; the drawer URLs need ALLOTMENT_MANAGER. The check lives
 * here, not inside MasterList, so an unauthorised user is redirected before the list mounts.
 */
export default function AllotmentsRoute() {
    const { pathname } = useLocation();
    const { hasAnyRole } = useContext(AuthContext);
    if (MANAGER_PATH.test(pathname) && !hasAnyRole(["ALLOTMENT_MANAGER"])) return <Navigate to="/403" replace />;
    return <MasterList />;
}
