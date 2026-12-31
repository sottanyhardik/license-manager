/**
 * Premium loading fallbacks — skeleton-first, no spinners for page loads.
 * All inline styles converted to Tailwind utilities.
 */
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ShieldCheck } from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";

export function PageLoader() {
    return (
        <div className="flex min-h-[360px] flex-col items-center justify-center gap-4">
            <span
                className="size-7 animate-spin rounded-full border-2 border-primary border-t-transparent"
                role="status"
                aria-label="Loading"
            />
            <span className="text-sm text-muted-foreground">Loading…</span>
        </div>
    );
}

export function FullPageLoader() {
    return (
        <div className="fixed inset-0 z-[9999] flex flex-col items-center justify-center gap-4 bg-background">
            {/* Animated brand mark */}
            <div
                className="flex size-12 items-center justify-center rounded-lg text-white shadow-sm"
                style={{ background: "linear-gradient(135deg, var(--tb-brand) 0%, var(--tb-brand-hover) 100%)" }}
            >
                <ShieldCheck className="size-6 animate-pulse" aria-hidden="true" />
            </div>
            <span className="text-sm text-muted-foreground">Loading…</span>
        </div>
    );
}

export function TableSkeletonLoader({ rows = 6, columns = 5 }) {
    return (
        <Table label="Loading table" aria-busy="true">
                <TableHeader>
                    <TableRow>
                        {Array.from({ length: columns }).map((_, i) => (
                            <TableHead key={i} scope="col">
                                <Skeleton className="h-2.5 w-3/5" />
                            </TableHead>
                        ))}
                    </TableRow>
                </TableHeader>
                <TableBody>
                    {Array.from({ length: rows }).map((_, ri) => (
                        <TableRow key={ri}>
                            {Array.from({ length: columns }).map((_, ci) => (
                                <TableCell key={ci}>
                                    <Skeleton
                                        className="h-3"
                                        style={{ width: `${45 + ci * 10}%` }}
                                    />
                                </TableCell>
                            ))}
                        </TableRow>
                    ))}
                </TableBody>
            </Table>
    );
}

export function FormSkeletonLoader({ fields = 6 }) {
    return (
        <div className="card">
            <div className="card-body">
                <Skeleton className="mb-6 h-5 w-[30%]" />
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                    {Array.from({ length: fields }).map((_, i) => (
                        <div key={i} className="space-y-2">
                            <Skeleton className="h-3 w-[40%]" />
                            <Skeleton className="h-10 w-full" />
                        </div>
                    ))}
                </div>
                <Skeleton className="mt-6 h-10 w-24" />
            </div>
        </div>
    );
}

export function InlineLoader({ text = "Loading…" }) {
    return (
        <span className="inline-flex items-center gap-2 text-sm text-muted-foreground">
            <span
                className="size-4 animate-spin rounded-full border-2 border-current border-t-transparent"
                role="status"
                aria-hidden="true"
            />
            {text}
        </span>
    );
}

export default PageLoader;
