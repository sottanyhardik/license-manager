import { useContext, useState, useMemo } from "react";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useMatch, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Plus, Pencil, Trash2, Search, ShieldCheck, Users } from "lucide-react";

import { deleteUser, listUsers } from "../../api/users";
import { AuthContext } from "../../context/AuthContext";
import { getErrorMessage } from "../../utils/errorUtils";
import { ROLE_LABELS, ROLE_BADGE_COLOR, ROLE_BADGE_STYLE } from "../../utils/roleConstants";
import EmptyState from "@/components/EmptyState";
import PageHeader from "@/components/PageHeader";
import ActiveFilters, { type ActiveFilterItem } from "@/components/ActiveFilters";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
    Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import {
    Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter,
} from "@/components/ui/dialog";
import UserForm from "./UserForm";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { useSmoothListFilters } from "@/hooks/useSmoothListFilters";

interface UserRecord {
    id: number;
    username: string;
    email?: string;
    first_name?: string;
    last_name?: string;
    is_active: boolean;
    is_superuser?: boolean;
    is_staff?: boolean;
    roles?: string[];
    date_joined?: string;
}

const BOOTSTRAP_TO_BADGE: Record<string, "default" | "secondary" | "destructive" | "success" | "warning" | "info"> = {
    primary: "default", success: "success", danger: "destructive",
    warning: "warning", info: "info", secondary: "secondary", dark: "secondary",
};

export default function UserList() {
    const navigate = useNavigate();
    // The create/edit drawer is driven by the URL so /admin/users/create and /:id/edit stay valid deep links.
    const editId = useMatch("/admin/users/:id/edit")?.params.id;
    const isCreate = Boolean(useMatch("/admin/users/create"));
    const drawerOpen = isCreate || Boolean(editId);
    const closeDrawer = () => {
        queryClient.invalidateQueries({ queryKey: ["admin-users"] });
        navigate("/admin/users");
    };
    const { user: currentUser } = useContext(AuthContext);

    const [confirmDelete, setConfirmDelete] = useState<UserRecord | null>(null);
    const queryClient = useQueryClient();
    const {
        filters, appliedFilters, isDebouncing, setTextFilter, setImmediateFilter, replaceFilters,
    } = useSmoothListFilters({ search: "", role: "", is_active: "" });

    const userQuery = useQuery({
        queryKey: ["admin-users", appliedFilters],
        queryFn: async ({ signal }) => {
            const params: Record<string, string> = {};
            if (appliedFilters.search) params.search = appliedFilters.search;
            if (appliedFilters.role) params.role = appliedFilters.role;
            if (appliedFilters.is_active !== "") params.is_active = appliedFilters.is_active;
            const { data } = await listUsers(params, signal);
            return (Array.isArray(data) ? data : data.results ?? []) as UserRecord[];
        },
        placeholderData: previous => previous,
    });
    const users = userQuery.data ?? [];
    const loading = userQuery.isLoading;
    const refreshing = userQuery.isFetching && !loading;
    const activeUsers = users.filter((user) => user.is_active).length;
    const superusers = users.filter((user) => user.is_superuser).length;

    const handleDelete = async (userId: number) => {
        try {
            await deleteUser(userId);
            toast.success("User deleted");
            setConfirmDelete(null);
            await queryClient.invalidateQueries({ queryKey: ["admin-users"] });
        } catch (err: unknown) {
            toast.error(getErrorMessage(err as Error));
        }
    };

    // Select uses non-empty sentinel values; map to "" for the API
    const ALL = "__all__";

    return (
        <>
            <PageHeader
                pretitle="Admin"
                title="User Management"
                description="Manage users, roles and access"
                actions={
                    <Button onClick={() => navigate("/admin/users/create")}>
                        <Plus className="size-4" />
                        Add User
                    </Button>
                }
            />

            <section aria-label="User access summary" className="mb-3 grid grid-cols-2 overflow-hidden rounded-lg border border-border bg-card sm:grid-cols-3">
                <div className="border-b border-r border-border px-3 py-2.5 sm:border-b-0">
                    <p className="text-xs font-semibold uppercase tracking-[0.08em] text-muted-foreground">Users</p>
                    <p className="mt-0.5 text-lg font-semibold tabular-nums text-foreground">{loading ? "—" : users.length}</p>
                </div>
                <div className="border-b border-border px-3 py-2.5 sm:border-b-0 sm:border-r">
                    <p className="text-xs font-semibold uppercase tracking-[0.08em] text-muted-foreground">Active</p>
                    <p className="mt-0.5 text-lg font-semibold tabular-nums text-success">{loading ? "—" : activeUsers}</p>
                </div>
                <div className="col-span-2 flex items-center gap-2 px-3 py-2.5 sm:col-span-1">
                    <span className="flex size-7 items-center justify-center rounded-md bg-primary/10 text-primary"><ShieldCheck className="size-4" aria-hidden="true" /></span>
                    <div>
                        <p className="text-xs font-semibold uppercase tracking-[0.08em] text-muted-foreground">Super administrators</p>
                        <p className="text-sm font-semibold tabular-nums text-foreground">{loading ? "—" : superusers}</p>
                    </div>
                </div>
            </section>

            {/* Filters */}
            <Card className="mb-3">
                <CardContent className="flex flex-wrap items-center gap-2 p-2">
                    <div className="relative min-w-0 basis-full sm:min-w-[220px] sm:flex-1">
                        <Search className="absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
                        <Input
                            className="h-8 pl-8"
                            placeholder="Search by username or email…"
                            value={filters.search}
                            onChange={(e) => setTextFilter("search", e.target.value)}
                        />
                    </div>
                    <Select value={filters.role || ALL} onValueChange={(v) => setImmediateFilter("role", v === ALL ? "" : v)}>
                        <SelectTrigger aria-label="Filter by role" className="h-8 w-full sm:w-[200px]"><SelectValue placeholder="All Roles" /></SelectTrigger>
                        <SelectContent>
                            <SelectItem value={ALL}>All Roles</SelectItem>
                            {Object.keys(ROLE_LABELS).map((code) => (
                                <SelectItem key={code} value={code}>{ROLE_LABELS[code]}</SelectItem>
                            ))}
                        </SelectContent>
                    </Select>
                    <Select value={filters.is_active || ALL} onValueChange={(v) => setImmediateFilter("is_active", v === ALL ? "" : v)}>
                        <SelectTrigger aria-label="Filter by status" className="h-8 w-full sm:w-[140px]"><SelectValue placeholder="All Status" /></SelectTrigger>
                        <SelectContent>
                            <SelectItem value={ALL}>All Status</SelectItem>
                            <SelectItem value="true">Active</SelectItem>
                            <SelectItem value="false">Inactive</SelectItem>
                        </SelectContent>
                    </Select>
                </CardContent>
            </Card>

            {/* Active Filters Display */}
            <UserListActiveFiltersDisplay
                filters={filters}
                onRemoveFilter={(key) => setImmediateFilter(key as keyof typeof filters, "")}
                onClearAll={() => replaceFilters({ search: "", role: "", is_active: "" })}
            />

            {/* Table */}
            <Card>
                <CardContent className="p-0">
                    {(isDebouncing || refreshing) && (
                        <div role="status" className="border-b border-border/60 px-4 py-1.5 text-xs text-muted-foreground">
                            Updating results…
                        </div>
                    )}
                    {userQuery.isError && (
                        <div role="alert" className="flex items-center justify-between gap-3 border-b border-destructive/30 bg-destructive/5 px-4 py-2 text-sm text-destructive">
                            <span>{getErrorMessage(userQuery.error as Error)}</span>
                            <Button size="sm" variant="outline" onClick={() => userQuery.refetch()}>Retry</Button>
                        </div>
                    )}
                    {loading ? (
                        <Table label="Users (loading)" containerClassName="rounded-none border-0" maxHeight="calc(100vh - 20rem)">
                                <TableHeader className="uppercase tracking-wide">
                                    <TableRow>
                                        <TableHead>User</TableHead>
                                        <TableHead>Email</TableHead>
                                        <TableHead>Roles</TableHead>
                                        <TableHead>Status</TableHead>
                                        <TableHead numeric>Actions</TableHead>
                                    </TableRow>
                                </TableHeader>
                                <TableBody>
                                    {[...Array(5)].map((_, i) => (
                                        <TableRow key={i}>
                                            <TableCell><Skeleton className="h-4 w-28" /></TableCell>
                                            <TableCell><Skeleton className="h-3 w-36" /></TableCell>
                                            <TableCell><Skeleton className="h-4 w-20 rounded-full" /></TableCell>
                                            <TableCell><Skeleton className="h-4 w-14 rounded-full" /></TableCell>
                                            <TableCell><div className="flex justify-end gap-1.5"><Skeleton className="h-7 w-16 rounded-md" /><Skeleton className="size-7 rounded-md" /></div></TableCell>
                                        </TableRow>
                                    ))}
                                </TableBody>
                            </Table>
                    ) : users.length === 0 ? (
                        <EmptyState
                            icon={Users}
                            title="No users found"
                            description="Try adjusting the filters or add a new user"
                            action={<Button size="sm" onClick={() => navigate("/admin/users/create")}><Plus className="size-4" />Add User</Button>}
                        />
                    ) : (
                        <Table label="Users" containerClassName="rounded-none border-0" maxHeight="calc(100vh - 20rem)">
                                <TableHeader className="uppercase tracking-wide">
                                    <TableRow>
                                        <TableHead>User</TableHead>
                                        <TableHead>Email</TableHead>
                                        <TableHead>Roles</TableHead>
                                        <TableHead>Status</TableHead>
                                        <TableHead numeric>Actions</TableHead>
                                    </TableRow>
                                </TableHeader>
                                <TableBody>
                                    {users.map((u) => (
                                        <TableRow key={u.id}>
                                            <TableCell>
                                                <div className="flex items-center gap-1.5 font-medium text-foreground">
                                                    {u.username}
                                                    {u.is_superuser && <Badge variant="destructive">Super Admin</Badge>}
                                                </div>
                                                {(u.first_name || u.last_name) && (
                                                    <div className="text-xs text-muted-foreground">{u.first_name} {u.last_name}</div>
                                                )}
                                            </TableCell>
                                            <TableCell className="text-muted-foreground">{u.email || "—"}</TableCell>
                                            <TableCell>
                                                {(u.roles ?? []).length === 0 ? (
                                                    <span className="text-xs text-muted-foreground">No roles</span>
                                                ) : (
                                                    <div className="flex flex-wrap gap-1">
                                                        {(u.roles ?? []).map((r) => {
                                                            const customStyle = ROLE_BADGE_STYLE?.[r as keyof typeof ROLE_BADGE_STYLE];
                                                            const bootstrapColor = ROLE_BADGE_COLOR?.[r as keyof typeof ROLE_BADGE_COLOR];
                                                            const label = ROLE_LABELS[r as keyof typeof ROLE_LABELS] ?? r;
                                                            if (customStyle) {
                                                                return (
                                                                    <span key={r} className="inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium" style={customStyle}>
                                                                        {label}
                                                                    </span>
                                                                );
                                                            }
                                                            const variant = BOOTSTRAP_TO_BADGE[bootstrapColor ?? "secondary"] ?? "secondary";
                                                            return <Badge key={r} variant={variant} className="text-xs">{label}</Badge>;
                                                        })}
                                                    </div>
                                                )}
                                            </TableCell>
                                            <TableCell>
                                                <Badge variant={u.is_active ? "success" : "secondary"}>
                                                    {u.is_active ? "Active" : "Inactive"}
                                                </Badge>
                                            </TableCell>
                                            <TableCell>
                                                <div className="flex justify-end gap-1.5">
                                                    <Button variant="outline" size="sm" onClick={() => navigate(`/admin/users/${u.id}/edit`)}>
                                                        <Pencil className="size-3.5" aria-hidden="true" />
                                                        Edit
                                                    </Button>
                                                    {currentUser?.is_superuser && u.id !== currentUser?.id && (
                                                        <Button variant="outline" size="sm" className="text-destructive hover:bg-destructive/10" onClick={() => setConfirmDelete(u)} aria-label={`Delete user ${u.username}`}>
                                                            <Trash2 className="size-3.5" aria-hidden="true" />
                                                        </Button>
                                                    )}
                                                </div>
                                            </TableCell>
                                        </TableRow>
                                    ))}
                                </TableBody>
                            </Table>
                    )}
                </CardContent>
            </Card>

            {/* Delete confirmation */}
            <Dialog open={!!confirmDelete} onOpenChange={(o) => !o && setConfirmDelete(null)}>
                <DialogContent className="max-w-sm">
                    <DialogHeader>
                        <DialogTitle>Delete User</DialogTitle>
                        <DialogDescription>
                            Are you sure you want to delete <strong className="text-foreground">{confirmDelete?.username}</strong>? This cannot be undone.
                        </DialogDescription>
                    </DialogHeader>
                    <DialogFooter>
                        <Button variant="outline" onClick={() => setConfirmDelete(null)}>Cancel</Button>
                        <Button variant="destructive" onClick={() => handleDelete(confirmDelete.id)}>Delete</Button>
                    </DialogFooter>
                </DialogContent>
            </Dialog>

            <Sheet open={drawerOpen} onOpenChange={(open) => { if (!open) closeDrawer(); }}>
                <SheetContent className="w-full overflow-y-auto sm:max-w-xl">
                    <SheetHeader>
                        <SheetTitle>{editId ? "Edit user access" : "Create user"}</SheetTitle>
                        <SheetDescription>Manage account details, operational roles, and access flags.</SheetDescription>
                    </SheetHeader>
                    {drawerOpen && <UserForm key={editId ?? "new"} userId={editId} onDone={closeDrawer} />}
                </SheetContent>
            </Sheet>
        </>
    );
}

/**
 * ActiveFilters display component for UserList
 */
function UserListActiveFiltersDisplay({
    filters,
    onRemoveFilter,
    onClearAll,
}: {
    filters: Record<string, string>;
    onRemoveFilter: (key: string) => void;
    onClearAll: () => void;
}) {
    const activeFilters: ActiveFilterItem[] = useMemo(() => {
        const items: ActiveFilterItem[] = [];
        const ALL = "__all__";

        // Search filter
        if (filters.search) {
            items.push({
                key: 'search',
                label: 'Search',
                value: `"${filters.search}"`,
            });
        }

        // Role filter
        if (filters.role && filters.role !== "") {
            const roleLabel = ROLE_LABELS[filters.role as keyof typeof ROLE_LABELS] || filters.role;
            items.push({
                key: 'role',
                label: 'Role',
                value: roleLabel,
            });
        }

        // is_active filter
        if (filters.is_active !== "") {
            const statusLabel = filters.is_active === "true" ? "Active" : filters.is_active === "false" ? "Inactive" : "All Status";
            items.push({
                key: 'is_active',
                label: 'Status',
                value: statusLabel,
            });
        }

        return items;
    }, [filters]);

    // Don't display if no active filters
    if (activeFilters.length === 0) {
        return null;
    }

    return (
        <div className="mb-3">
            <ActiveFilters
                filters={activeFilters}
                onRemove={onRemoveFilter}
                onClearAll={onClearAll}
                showCount={true}
                compact={false}
            />
        </div>
    );
}
