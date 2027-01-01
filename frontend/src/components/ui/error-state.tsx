import * as React from "react";
import { CircleAlert, RotateCw, type LucideIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const TONE_CLASSES = {
    muted: "bg-muted text-muted-foreground border-border",
    destructive: "bg-destructive/10 text-destructive border-destructive/20",
    warning: "bg-warning/10 text-warning border-warning/20",
    primary: "bg-primary/10 text-primary border-primary/15",
} as const;

export interface ErrorStateProps extends Omit<React.ComponentProps<"div">, "title"> {
    title: string;
    /** Supporting sentence: what happened / what to do next. */
    message?: React.ReactNode;
    /** Renders a Retry button when provided. */
    onRetry?: () => void;
    retryLabel?: string;
    icon?: LucideIcon;
    tone?: keyof typeof TONE_CLASSES;
    /** Large status code shown above the title, e.g. "404". */
    code?: string;
    /** Heading element; use "h1" when this is the whole page. */
    headingAs?: "h1" | "h2" | "h3";
    /** Extra actions rendered after Retry (links, secondary buttons). */
    children?: React.ReactNode;
}

/** Shared API-failure / dead-end state. Announced to assistive tech via role="alert". */
function ErrorState({
    title,
    message,
    onRetry,
    retryLabel = "Retry",
    icon: Icon = CircleAlert,
    tone = "destructive",
    code,
    headingAs: Heading = "h2",
    className,
    children,
    role = "alert",
    ...props
}: ErrorStateProps) {
    return (
        <div
            data-slot="error-state"
            role={role}
            className={cn("mx-auto flex w-full max-w-md flex-col items-center px-4 py-10 text-center", className)}
            {...props}
        >
            <div className={cn("mb-5 flex size-14 items-center justify-center rounded-lg border", TONE_CLASSES[tone])}>
                <Icon className="size-7" aria-hidden="true" />
            </div>
            {code && (
                <div className="mb-3 text-lg font-bold leading-none tracking-tighter text-muted-foreground">{code}</div>
            )}
            <Heading className="text-lg font-bold tracking-tight text-foreground">{title}</Heading>
            {message && (
                <p className="mx-auto mt-2 max-w-sm text-sm leading-relaxed text-muted-foreground">{message}</p>
            )}
            {(onRetry || children) && (
                <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
                    {onRetry && (
                        <Button type="button" onClick={onRetry}>
                            <RotateCw className="size-4" aria-hidden="true" />
                            {retryLabel}
                        </Button>
                    )}
                    {children}
                </div>
            )}
        </div>
    );
}

export { ErrorState };
