import type { WorkspaceTab } from "@/components/workspace";

export const ADMIN_TABS: WorkspaceTab[] = [{ id: "users", label: "Users" }, { id: "activity", label: "Activity log" }];
export const goAdminTab = (navigate: (to: string) => void) => (id: string) => navigate(id === "activity" ? "/admin/activity-log" : "/admin/users");
