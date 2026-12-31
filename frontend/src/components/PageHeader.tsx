import * as React from "react";
import { Link, useInRouterContext } from "react-router-dom";
import { cn } from "@/lib/utils";

export interface Breadcrumb {
    label: string;
    /** Omit for the current page (and for parents that have no route of their own). */
    to?: string;
}

interface PageHeaderProps {
    /** Trail shown above the title, e.g. [{label:"Users", to:"/admin/users"}, {label:"Edit user"}]. Replaces `pretitle`. */
    breadcrumbs?: Breadcrumb[];
    pretitle?: React.ReactNode;
    title?: React.ReactNode;
    description?: React.ReactNode;
    actions?: React.ReactNode;
    children?: React.ReactNode;
    className?: string;
}

function BreadcrumbTrail({ items }: { items: Breadcrumb[] }) {
    // Pages are also rendered standalone (unit tests, previews); a plain anchor keeps the trail usable there.
    const inRouter = useInRouterContext();
    return (
        <nav aria-label="Breadcrumb" className="mb-1 text-xs font-medium text-muted-foreground">
            <ol className="flex flex-wrap items-center gap-1.5">
                {items.map((crumb, i) => {
                    const last = i === items.length - 1;
                    return (
                        <li key={`${crumb.label}-${i}`} className="flex items-center gap-1.5">
                            {crumb.to && !last ? (
                                inRouter
                                    ? <Link to={crumb.to} className="hover:text-foreground hover:underline">{crumb.label}</Link>
                                    : <a href={crumb.to} className="hover:text-foreground hover:underline">{crumb.label}</a>
                            ) : (
                                <span aria-current={last ? "page" : undefined}>{crumb.label}</span>
                            )}
                            {!last && <span aria-hidden="true" className="opacity-50">/</span>}
                        </li>
                    );
                })}
            </ol>
        </nav>
    );
}

/**
 * Tailwind/shadcn page header. API-compatible with the legacy PageHeader
 * (pretitle / title / description / actions) for drop-in migration.
 *
 * Design: a single, calm page-summary surface that keeps navigation, context,
 * and next actions together without competing with the working content below.
 */
export default function PageHeader({
    breadcrumbs,
    pretitle,
    title,
    description,
    actions,
    children,
    className,
}: PageHeaderProps) {
    return (
        <div
            className={cn(
                "app-page-header mb-6 flex flex-wrap items-center justify-between gap-x-5 gap-y-4",
                "rounded-lg border border-border/60 bg-card px-5 py-4 shadow-sm sm:px-6 sm:py-5",
                className
            )}
        >
            {/* Left: Breadcrumb + title + description */}
            <div className="min-w-0 flex-1">
                {breadcrumbs && breadcrumbs.length > 0 ? (
                    <BreadcrumbTrail items={breadcrumbs} />
                ) : pretitle && (
                    <div className="mb-1 flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
                        {pretitle}
                    </div>
                )}
                {title && (
                    <h1 className="text-lg font-semibold text-foreground">
                        {title}
                    </h1>
                )}
                {description && (
                    <div className="mt-1 text-sm text-muted-foreground">
                        {description}
                    </div>
                )}
                {children}
            </div>

            {/* Right: Actions */}
            {actions && (
                <div className="flex shrink-0 flex-wrap items-center gap-2 sm:gap-3">
                    {actions}
                </div>
            )}
        </div>
    );
}
