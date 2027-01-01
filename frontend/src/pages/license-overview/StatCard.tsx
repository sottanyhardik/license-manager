import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

export type StatAccent = "blue" | "indigo" | "purple" | "orange" | "red" | "cyan" | "green";

interface AccentStyle {
    icon: string;
    iconChip: string;
    tint: string;
    ring: string;
    ringHighlighted: string;
}

/**
 * Closed-union color map, spelled out as full static Tailwind class strings
 * (never string-concatenated), mapped to semantic tokens per DESIGN.md so the classes survive Tailwind's build-time
 * purge — `bg-${accent}-500/5` would not.
 */
const ACCENT_STYLES: Record<StatAccent, AccentStyle> = {
    blue: {
        icon: "text-primary",
        iconChip: "bg-primary/10",
        tint: "bg-primary/5",
        ring: "ring-primary/20",
        ringHighlighted: "ring-primary/40",
    },
    indigo: {
        icon: "text-primary",
        iconChip: "bg-primary/10",
        tint: "bg-primary/5",
        ring: "ring-primary/20",
        ringHighlighted: "ring-primary/40",
    },
    purple: {
        icon: "text-primary",
        iconChip: "bg-primary/10",
        tint: "bg-primary/5",
        ring: "ring-primary/20",
        ringHighlighted: "ring-primary/40",
    },
    orange: {
        icon: "text-brass-text",
        iconChip: "bg-warning/10",
        tint: "bg-warning/5",
        ring: "ring-warning/20",
        ringHighlighted: "ring-warning/40",
    },
    red: {
        icon: "text-destructive",
        iconChip: "bg-destructive/10",
        tint: "bg-destructive/5",
        ring: "ring-destructive/20",
        ringHighlighted: "ring-destructive/40",
    },
    cyan: {
        icon: "text-info",
        iconChip: "bg-info/10",
        tint: "bg-info/5",
        ring: "ring-info/20",
        ringHighlighted: "ring-info/40",
    },
    green: {
        icon: "text-success",
        iconChip: "bg-success/10",
        tint: "bg-success/5",
        ring: "ring-success/20",
        ringHighlighted: "ring-success/40",
    },
};

export interface StatCardProps {
    icon: LucideIcon;
    title: string;
    value: string;
    /** Short unit/helper caption shown under the value, e.g. "Bills of entry linked". */
    helper?: string;
    accent: StatAccent;
    /** Balance CIF gets this: slightly larger value text + a stronger accent ring. */
    highlighted?: boolean;
    footer?: ReactNode;
}

/**
 * Reusable metric tile for the Overview tab's stat grid — accent icon +
 * title on top, a large bold value in the middle, a muted helper caption at
 * the bottom. Deliberately no gradients/neon: a soft color-tinted background
 * plus a subtle ring is the entire "glow" treatment.
 */
export default function StatCard({ icon: Icon, title, value, helper, accent, highlighted = false, footer }: StatCardProps) {
    const styles = ACCENT_STYLES[accent];
    return (
        <div
            className={cn(
                "flex min-w-0 flex-col gap-1.5 rounded-lg border border-border/60 p-3 ring-1 transition-shadow",
                styles.tint,
                highlighted ? cn(styles.ringHighlighted, "shadow-sm") : styles.ring
            )}
        >
            <div className="flex items-center gap-2">
                <span className={cn("flex size-7 shrink-0 items-center justify-center rounded-md", styles.iconChip, styles.icon)}>
                    <Icon className="size-3.5" aria-hidden="true" />
                </span>
                <span className="truncate text-xs font-semibold uppercase tracking-wide text-muted-foreground">{title}</span>
            </div>
            <div
                className={cn(
                    "font-mono tabular-nums font-semibold text-foreground text-lg leading-none"
                )}
            >
                {value}
            </div>
            {helper && <div className="truncate text-xs text-muted-foreground" title={helper}>{helper}</div>}
            {footer}
        </div>
    );
}
