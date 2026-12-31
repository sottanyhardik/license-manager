import * as React from "react";

import { cn } from "@/lib/utils";

// Base table for data screens. Semantics first: header cells default to scope="col",
// the scroll area is a labelled, keyboard-focusable region, numbers are right-aligned
// with tabular figures. Sticky header needs a bounded height: pass `maxHeight`.

function Table({
    className,
    label,
    maxHeight,
    containerClassName,
    focusable = true,
    children,
    ...props
}: React.ComponentProps<"table"> & {
    /** Accessible name for the scroll region (and the table). Required: say what the table lists. */
    label: string;
    /** CSS max-height of the scroll area, e.g. "70vh". Enables the sticky header to work. */
    maxHeight?: string;
    /** Extra classes for the scroll region (e.g. legacy `table-responsive-mobile` card layout). */
    containerClassName?: string;
    /** Set false for a table nested inside another scroll region, so it is not a second tab stop. */
    focusable?: boolean;
}) {
    return (
        <div
            role={focusable ? "region" : undefined}
            aria-label={focusable ? label : undefined}
            tabIndex={focusable ? 0 : undefined}
            data-slot="table-container"
            style={maxHeight ? { maxHeight } : undefined}
            className={cn("relative w-full overflow-auto rounded-md border border-border bg-card focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-ring/40", containerClassName)}
        >
            <table
                data-slot="table"
                aria-label={label}
                className={cn("w-full caption-bottom border-collapse text-sm", className)}
                {...props}
            >
                {children}
            </table>
        </div>
    );
}

function TableHeader({ className, ...props }: React.ComponentProps<"thead">) {
    return (
        <thead
            data-slot="table-header"
            className={cn("sticky top-0 z-10 bg-muted text-xs text-muted-foreground [&_tr]:border-b", className)}
            {...props}
        />
    );
}

function TableBody({ className, ...props }: React.ComponentProps<"tbody">) {
    return <tbody data-slot="table-body" className={cn("[&_tr:last-child]:border-0", className)} {...props} />;
}

function TableRow({ className, ...props }: React.ComponentProps<"tr">) {
    return (
        <tr
            data-slot="table-row"
            className={cn("border-b border-border transition-colors hover:bg-muted/50 data-[state=selected]:bg-muted", className)}
            {...props}
        />
    );
}

type CellAlign = { numeric?: boolean };

function TableHead({ className, numeric, scope = "col", ...props }: React.ComponentProps<"th"> & CellAlign) {
    return (
        <th
            data-slot="table-head"
            scope={scope}
            className={cn("h-9 whitespace-nowrap px-3 text-left align-middle font-medium", numeric && "text-right", className)}
            {...props}
        />
    );
}

function TableCell({ className, numeric, ...props }: React.ComponentProps<"td"> & CellAlign) {
    return (
        <td
            data-slot="table-cell"
            className={cn("px-3 py-2 align-middle", numeric && "text-right tabular-nums", className)}
            {...props}
        />
    );
}

/** Full-width message row for loading / empty / error states, so the column grid doesn't collapse. */
function TableMessageRow({ colSpan, children, role }: { colSpan: number; children: React.ReactNode; role?: "status" | "alert" }) {
    return (
        <tr data-slot="table-message">
            <td colSpan={colSpan} role={role} className="px-3 py-10 text-center text-sm text-muted-foreground">
                {children}
            </td>
        </tr>
    );
}

export { Table, TableHeader, TableBody, TableRow, TableHead, TableCell, TableMessageRow };
