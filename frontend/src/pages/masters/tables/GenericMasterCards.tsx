import { Inbox, Pencil, Trash2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { saveFilterState } from "../../../utils/filterPersistence";

interface GenericMasterCardsProps {
    loading: boolean;
    data: any[];
    metadata: Record<string, any>;
    entityName: string;
    entityTitle?: string;
    filterParams: Record<string, any>;
    currentPage: number;
    pageSize: number;
    navigate: (path: string) => void;
    onDelete: (item: any) => void;
    /** When set, Edit calls this instead of navigating to the edit route. */
    onEdit?: (item: any) => void;
    /** Hides Edit/Delete for read-only roles. */
    canWrite?: boolean;
    /** When set, each card gets a read-only Details button. */
    onView?: (id: string | number) => void;
}

export default function GenericMasterCards({
    loading,
    data,
    metadata,
    entityName,
    entityTitle,
    filterParams,
    currentPage,
    pageSize,
    navigate,
    onDelete,
    onEdit,
    canWrite = true,
    onView,
}: GenericMasterCardsProps) {
    const columns: string[] = metadata.list_display || [];
    const formatLabel = (column: string) => column.replace(/_/g, " ").replace(/\b\w/g, c => c.toUpperCase());
    const getValue = (item: Record<string, any>, column: string) => {
        const fieldKey = column.replace(/__/g, "_");
        const value = item[fieldKey] !== undefined ? item[fieldKey] : item[column];
        if (value === null || value === undefined || value === "") return null;
        if (typeof value === "boolean") return value ? "Yes" : "No";
        if (typeof value === "object") return JSON.stringify(value);
        return String(value);
    };
    // Numbers/dates/codes read as figures: right-align pure numerics, mono for identifiers.
    // Only decimals / grouped numbers: zero-padded IDs (IEC, HS code) stay left-aligned.
    const isNumeric = (v: string | null) => v !== null && /^-?(\d+\.\d+|\d{1,3}(,\d{3})+(\.\d+)?)$/.test(v);

    if (loading) {
        return (
            <div role="status" aria-label={`Loading ${entityTitle ?? "records"}`} className="space-y-2">
                {Array.from({ length: 8 }, (_, i) => <Skeleton key={i} className="h-10 w-full" />)}
            </div>
        );
    }

    if (data.length === 0) {
        return (
            <div role="status" className="flex flex-col items-center gap-2 py-12 text-center text-muted-foreground">
                <Inbox className="size-6" aria-hidden="true" />
                <div className="text-sm font-medium text-foreground">No {entityTitle ? entityTitle.toLowerCase() : "records"} found</div>
                <div className="text-xs">Try adjusting the search or filters.</div>
            </div>
        );
    }

    const hasActions = canWrite || !!onView;

    return (
        <Table label={entityTitle ?? "Records"}>
            <TableHeader>
                <TableRow>
                    {columns.map(column => {
                        const numeric = data.length > 0 && data.every(item => { const v = getValue(item, column); return v === null || isNumeric(v); }) && data.some(item => getValue(item, column) !== null);
                        return <TableHead key={column} numeric={numeric} className="uppercase tracking-wide">{formatLabel(column)}</TableHead>;
                    })}
                    {hasActions && <TableHead className="text-right"><span className="sr-only">Actions</span></TableHead>}
                </TableRow>
            </TableHeader>
            <TableBody>
                {data.map(item => (
                    <TableRow key={item.id}>
                        {columns.map((column, index) => {
                            const value = getValue(item, column);
                            const numeric = isNumeric(value);
                            return (
                                <TableCell key={column} numeric={numeric} title={value && value.length > 28 ? value : undefined} className={cn("max-w-[28ch] truncate", index === 0 ? "font-medium text-foreground" : "text-muted-foreground")}>
                                    {value ?? <span aria-label="No value" className="text-muted-foreground/60">—</span>}
                                </TableCell>
                            );
                        })}
                        {hasActions && (
                            <TableCell className="w-px whitespace-nowrap">
                                <div className="flex items-center justify-end gap-1.5">
                                    {onView && (
                                        <button type="button" onClick={() => onView(item.id)} title="Details"
                                            className="inline-flex h-8 cursor-pointer items-center rounded-md border border-border px-2.5 text-xs text-foreground hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
                                            Details
                                        </button>
                                    )}
                                    {canWrite && (<>
                                        <button
                                            type="button"
                                            onClick={() => {
                                                if (onEdit) { onEdit(item); return; }
                                                saveFilterState(entityName, {
                                                    filters: filterParams,
                                                    pagination: { currentPage, pageSize },
                                                    search: "",
                                                });
                                                navigate(`/masters/${entityName}/${item.id}/edit`);
                                            }}
                                            title="Edit"
                                            className="inline-flex h-8 cursor-pointer items-center gap-1 rounded-md border border-primary/30 bg-primary/5 px-2.5 text-xs text-primary hover:bg-primary/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                                        >
                                            <Pencil className="size-3.5" aria-hidden="true" /> Edit
                                        </button>
                                        <button
                                            type="button"
                                            onClick={() => onDelete(item)}
                                            title="Delete"
                                            aria-label="Delete"
                                            className="inline-flex size-8 cursor-pointer items-center justify-center rounded-md border border-destructive/30 bg-destructive/10 text-destructive hover:bg-destructive/20 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                                        >
                                            <Trash2 className="size-3.5" aria-hidden="true" />
                                        </button>
                                    </>)}
                                </div>
                            </TableCell>
                        )}
                    </TableRow>
                ))}
            </TableBody>
        </Table>
    );
}
