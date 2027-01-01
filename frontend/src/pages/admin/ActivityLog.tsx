import { useCallback, useContext, useEffect, useRef, useState, useMemo } from "react";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useNavigate, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import {
    RefreshCw, LogIn, LogOut, Eye, PlusCircle, Pencil, Trash2,
    Download, Upload, FileDown, Search, ScrollText, FileX,
} from "lucide-react";
import ActiveFilters, { type ActiveFilterItem } from "@/components/ActiveFilters";

import api from "../../api/axios";
import { AuthContext } from "../../context/AuthContext";
import { getErrorMessage } from "../../utils/errorUtils";
import { WorkspaceShell } from "@/components/workspace";
import { ADMIN_TABS, goAdminTab } from "./adminTabs";
import EmptyState from "@/components/EmptyState";
import DateRangeFilter from "@/components/DateRangeFilter";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent } from "@/components/ui/card";
import {
    Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import { cn } from "@/lib/utils";
import { getTodayRange, getLastNDaysRange, getThisMonthRange } from "@/utils/dateRangePresets";
import { useSmoothListFilters } from "@/hooks/useSmoothListFilters";

// ─── Types ────────────────────────────────────────────────────────────────────

interface ActivityLogEntry {
    id: number | string;
    timestamp: string | null;
    username?: string | null;
    action: string;
    module?: string | null;
    resource_id?: number | string | null;
    description?: string | null;
    endpoint?: string | null;
    status_code?: number | null;
    ip_address?: string | null;
}

type FilterState = {
    username: string;
    action: string;
    module: string;
    date_from: string;
    date_to: string;
    search: string;
    limit: string;
};

// ─── Action metadata ──────────────────────────────────────────────────────────
// Tailwind classes only — no CSS var references

const ACTION_META: Record<string, { chipClass: string; Icon: typeof ScrollText }> = {
    LOGIN:    { chipClass: "bg-success/10 text-success",          Icon: LogIn },
    LOGOUT:   { chipClass: "bg-destructive/10 text-[var(--tb-danger-text)]",  Icon: LogOut },
    VIEW:     { chipClass: "bg-info/10 text-info",                Icon: Eye },
    CREATE:   { chipClass: "bg-success/10 text-success",          Icon: PlusCircle },
    UPDATE:   { chipClass: "bg-warning/10 text-warning",          Icon: Pencil },
    DELETE:   { chipClass: "bg-destructive/10 text-[var(--tb-danger-text)]",  Icon: Trash2 },
    DOWNLOAD: { chipClass: "bg-muted text-muted-foreground",      Icon: Download },
    UPLOAD:   { chipClass: "bg-muted text-muted-foreground",      Icon: Upload },
    EXPORT:   { chipClass: "bg-success/10 text-success",          Icon: FileDown },
    SEARCH:   { chipClass: "bg-muted text-muted-foreground",      Icon: Search },
};

const ACTIONS = Object.keys(ACTION_META);
const ALL = "__all__";
const PAGE_ROWS = 50; // rows in the DOM at once (PERF-004); "Show more" reveals the next page

// ─── Utilities ────────────────────────────────────────────────────────────────

function fmtDate(ts: string | null | undefined): string {
    if (!ts) return "—";
    return new Date(ts).toLocaleString("en-IN", {
        day: "2-digit", month: "short", year: "numeric",
        hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
    });
}

// ─── Component ────────────────────────────────────────────────────────────────

export default function ActivityLog() {
    const { user } = useContext(AuthContext);
    const navigate = useNavigate();
    const [searchParams] = useSearchParams();
    const [logs, setLogs] = useState<ActivityLogEntry[]>([]);
    const [loading, setLoading] = useState(false);
    const [visibleRows, setVisibleRows] = useState(PAGE_ROWS);
    const initialFilters: FilterState = {
        username: "", action: "", module: searchParams.get("module") ?? "", date_from: "", date_to: "", search: "", limit: "200",
    };
    const {
        filters, appliedFilters, isDebouncing, setTextFilter, setImmediateFilter, replaceFilters,
    } = useSmoothListFilters(initialFilters);
    const abortRef = useRef<AbortController | null>(null);

    const fetchLogs = useCallback(async () => {
        if (abortRef.current) abortRef.current.abort();
        abortRef.current = new AbortController();
        setLoading(true);
        try {
            const params = Object.fromEntries(
                Object.entries(appliedFilters).filter(([, v]) => v !== ""),
            );
            const { data } = await api.get("masters/activity-logs/", {
                params,
                signal: abortRef.current.signal,
            });
            setLogs(Array.isArray(data) ? data : data.results ?? []);
            setVisibleRows(PAGE_ROWS);
        } catch (err: unknown) {
            const e = err as { name?: string };
            if (e.name !== "CanceledError" && e.name !== "AbortError") {
                toast.error(getErrorMessage(err));
            }
        } finally {
            setLoading(false);
        }
    }, [appliedFilters]);

    useEffect(() => { fetchLogs(); }, [fetchLogs]);

    const handleFilter = (key: keyof FilterState, value: string) => {
        if (key === "username" || key === "module" || key === "search") {
            setTextFilter(key, value);
        } else {
            setImmediateFilter(key, value);
        }
    };

    const clearFilters = () =>
        replaceFilters({ ...filters, action: "", username: "", module: "", search: "", date_from: "", date_to: "" });


    return (
        <WorkspaceShell
            breadcrumbs={[{ label: "Administration" }, { label: "Activity log" }]}
            title="Activity Log"
            description={user?.is_superuser ? "All user actions across the system" : "Your recent activity"}
            primaryAction={
                <Button variant="outline" onClick={fetchLogs} disabled={loading}>
                    <RefreshCw className={cn("size-4", loading && "animate-spin")} aria-hidden="true" />
                    Refresh
                </Button>
            }
            tabs={ADMIN_TABS}
            activeTab="activity"
            onTabChange={goAdminTab(navigate)}
        >
            {/* ── Filters ──────────────────────────────────────────── */}
            <Card className="mb-3">
                <CardContent className="flex flex-wrap items-end gap-2 p-2">
                    {user?.is_superuser && (
                        <div className="min-w-[160px] flex-1">
                            <Label className="mb-1 text-xs" htmlFor="f-user">Username</Label>
                            <Input
                                id="f-user"
                                className="h-8"
                                placeholder="Search user…"
                                value={filters.username}
                                onChange={e => handleFilter("username", e.target.value)}
                            />
                        </div>
                    )}
                    <div className="min-w-[150px]">
                        <Label className="mb-1 text-xs" htmlFor="f-action">Action</Label>
                        <Select value={filters.action || ALL} onValueChange={v => handleFilter("action", v === ALL ? "" : v)}>
                            <SelectTrigger id="f-action" size="sm">
                                <SelectValue placeholder="All Actions" />
                            </SelectTrigger>
                            <SelectContent>
                                <SelectItem value={ALL}>All Actions</SelectItem>
                                {ACTIONS.map(a => <SelectItem key={a} value={a}>{a}</SelectItem>)}
                            </SelectContent>
                        </Select>
                    </div>
                    <div className="min-w-[180px] flex-[1.5]">
                        <Label className="mb-1 text-xs" htmlFor="f-search">Search</Label>
                        <Input
                            id="f-search"
                            className="h-8"
                            placeholder="IP, description…"
                            value={filters.search}
                            onChange={e => handleFilter("search", e.target.value)}
                        />
                    </div>
                    <Button type="button" variant="ghost" size="sm" onClick={clearFilters}>Clear</Button>
                </CardContent>
                    <CardContent className="grid grid-cols-1 gap-3 border-t border-border bg-muted/20 p-3 sm:grid-cols-2">
                        <div>
                            <Label className="mb-1 text-xs" htmlFor="f-module">Module</Label>
                            <Input id="f-module" className="h-8" placeholder="e.g. licenses" value={filters.module} onChange={e => handleFilter("module", e.target.value)} />
                        </div>
                        <DateRangeFilter
                            label="Date"
                            fromId="f-from"
                            toId="f-to"
                            fromValue={filters.date_from}
                            toValue={filters.date_to}
                            onFromChange={(v) => handleFilter("date_from", v)}
                            onToChange={(v) => handleFilter("date_to", v)}
                            onClear={() => replaceFilters({ ...filters, date_from: "", date_to: "" })}
                            presets={[
                                { label: "Today", range: getTodayRange },
                                { label: "Last 7 Days", range: () => getLastNDaysRange(7) },
                                { label: "Last 30 Days", range: () => getLastNDaysRange(30) },
                                { label: "This Month", range: getThisMonthRange },
                            ]}
                        />
                    </CardContent>
            </Card>

            {/* ── Active Filters Display ─────────────────────────────── */}
            <ActivityLogActiveFiltersDisplay
                filters={filters}
                onRemoveFilter={(key) => handleFilter(key as keyof FilterState, "")}
                onClearAll={clearFilters}
                user={user}
            />

            {/* ── Action summary chips ──────────────────────────────── */}
            {!loading && logs.length > 0 && (
                <div className="mb-3 flex flex-wrap items-center gap-2">
                    {ACTIONS.filter(a => logs.some(l => l.action === a)).map(a => {
                        const m = ACTION_META[a];
                        const count = logs.filter(l => l.action === a).length;
                        const Icon = m.Icon;
                        const isActive = filters.action === a;
                        return (
                            <button
                                key={a}
                                type="button"
                                onClick={() => handleFilter("action", isActive ? "" : a)}
                                aria-pressed={isActive}
                                className={cn(
                                    "inline-flex cursor-pointer items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium transition-opacity hover:opacity-80",
                                    m.chipClass,
                                    isActive && "ring-2 ring-current ring-offset-1",
                                )}
                            >
                                <Icon className="size-3.5" aria-hidden="true" />
                                {a} <strong>{count}</strong>
                            </button>
                        );
                    })}
                    <button
                        type="button"
                        className="ml-auto cursor-pointer text-xs text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:underline"
                        onClick={clearFilters}
                    >
                        Clear filters
                    </button>
                </div>
            )}

            {/* ── Log table ─────────────────────────────────────────── */}
            <Card>
                <CardContent className="p-0">
                    {(isDebouncing || (loading && logs.length > 0)) && (
                        <div role="status" className="border-b border-border/60 px-4 py-1.5 text-xs text-muted-foreground">Updating results…</div>
                    )}
                    {loading ? (
                        <div className="flex flex-col items-center gap-2 p-12 text-center">
                            <RefreshCw className="size-6 animate-spin text-primary" aria-hidden="true" />
                            <span className="text-sm text-muted-foreground">Loading activity log…</span>
                        </div>
                    ) : logs.length === 0 ? (
                        <EmptyState
                            icon={FileX}
                            title="No activity records found"
                            description="Try adjusting the date range or filters"
                        />
                    ) : (
                        <Table label="Activity log">
                                <TableHeader className="uppercase tracking-wide">
                                    <TableRow>
                                        <TableHead className="w-[170px]">Time</TableHead>
                                        {user?.is_superuser && <TableHead>User</TableHead>}
                                        <TableHead className="w-[120px]">Action</TableHead>
                                        <TableHead>Module</TableHead>
                                        <TableHead>Description</TableHead>
                                        <TableHead className="w-[70px]">Status</TableHead>
                                        <TableHead className="w-[130px]">IP</TableHead>
                                    </TableRow>
                                </TableHeader>
                                <TableBody>
                                    {logs.slice(0, visibleRows).map(log => {
                                        const m = ACTION_META[log.action] ?? { chipClass: "bg-muted text-muted-foreground", Icon: ScrollText };
                                        const Icon = m.Icon;
                                        const isError = log.status_code != null && log.status_code >= 400;
                                        return (
                                            <TableRow
                                                key={log.id}
                                                className={cn(
                                                    isError && "bg-destructive/5",
                                                )}
                                            >
                                                <TableCell className="whitespace-nowrap text-xs text-muted-foreground">
                                                    {fmtDate(log.timestamp)}
                                                </TableCell>

                                                {user?.is_superuser && (
                                                    <TableCell>
                                                        <div className="flex items-center gap-2">
                                                            <div
                                                                className="flex size-6 shrink-0 items-center justify-center rounded-full bg-primary text-xs font-bold text-primary-foreground"
                                                                aria-hidden="true"
                                                            >
                                                                {(log.username || "?")[0].toUpperCase()}
                                                            </div>
                                                            <span className="text-sm font-medium">
                                                                {log.username || "—"}
                                                            </span>
                                                        </div>
                                                    </TableCell>
                                                )}

                                                <TableCell>
                                                    <span className={cn(
                                                        "inline-flex items-center gap-1 rounded px-2 py-0.5 text-xs font-medium",
                                                        m.chipClass,
                                                    )}>
                                                        <Icon className="size-3" aria-hidden="true" />
                                                        {log.action}
                                                    </span>
                                                </TableCell>

                                                <TableCell className="text-xs text-muted-foreground">
                                                    {log.module || "—"}
                                                    {log.resource_id && (
                                                        <span className="ml-1 text-muted-foreground">
                                                            #{log.resource_id}
                                                        </span>
                                                    )}
                                                </TableCell>

                                                <TableCell className="max-w-[300px] text-xs">
                                                    <span
                                                        className="block truncate"
                                                        title={log.description ?? log.endpoint ?? undefined}
                                                    >
                                                        {log.description || log.endpoint || "—"}
                                                    </span>
                                                </TableCell>

                                                <TableCell>
                                                    {log.status_code != null ? (
                                                        <span className={cn(
                                                            "rounded px-1.5 py-0.5 text-xs font-medium",
                                                            isError
                                                                ? "bg-destructive/15 text-[var(--tb-danger-text)]"
                                                                : "bg-success/15 text-success",
                                                        )}>
                                                            {log.status_code}
                                                        </span>
                                                    ) : "—"}
                                                </TableCell>

                                                <TableCell className="text-xs text-muted-foreground">
                                                    {log.ip_address || "—"}
                                                </TableCell>
                                            </TableRow>
                                        );
                                    })}
                                </TableBody>
                            </Table>
                    )}
                </CardContent>

                {!loading && logs.length > 0 && (
                    <div className="flex items-center justify-between border-t border-border/60 px-4 py-2 text-xs text-muted-foreground">
                        <span>Showing {Math.min(visibleRows, logs.length)} of {logs.length} records · most recent first</span>
                        {visibleRows < logs.length && (
                            <Button type="button" variant="outline" size="sm" onClick={() => setVisibleRows(v => v + PAGE_ROWS)}>
                                Show more
                            </Button>
                        )}
                    </div>
                )}
            </Card>
        </WorkspaceShell>
    );
}

/**
 * ActiveFilters display component for ActivityLog
 */
function ActivityLogActiveFiltersDisplay({
    filters,
    onRemoveFilter,
    onClearAll,
    user,
}: {
    filters: FilterState;
    onRemoveFilter: (key: string) => void;
    onClearAll: () => void;
    user: any;
}) {
    const activeFilters: ActiveFilterItem[] = useMemo(() => {
        const items: ActiveFilterItem[] = [];

        // Username filter (superuser only)
        if (user?.is_superuser && filters.username) {
            items.push({
                key: 'username',
                label: 'Username',
                value: `"${filters.username}"`,
            });
        }

        // Action filter
        if (filters.action) {
            items.push({
                key: 'action',
                label: 'Action',
                value: filters.action,
            });
        }

        // Search filter
        if (filters.search) {
            items.push({
                key: 'search',
                label: 'Search',
                value: `"${filters.search}"`,
            });
        }

        // Module filter
        if (filters.module) {
            items.push({
                key: 'module',
                label: 'Module',
                value: `"${filters.module}"`,
            });
        }

        // Date range filter
        if (filters.date_from || filters.date_to) {
            const dateRange = [
                filters.date_from || '—',
                filters.date_to || '—',
            ].join(' to ');
            items.push({
                key: 'date_range',
                label: 'Date Range',
                value: dateRange,
            });
        }

        return items;
    }, [filters, user?.is_superuser]);

    // Don't display if no active filters
    if (activeFilters.length === 0) {
        return null;
    }

    return (
        <div className="mb-3">
            <ActiveFilters
                filters={activeFilters}
                onRemove={(key) => {
                    if (key === 'date_range') {
                        onRemoveFilter('date_from');
                        onRemoveFilter('date_to');
                    } else {
                        onRemoveFilter(key);
                    }
                }}
                onClearAll={onClearAll}
                showCount={true}
                compact={false}
            />
        </div>
    );
}
