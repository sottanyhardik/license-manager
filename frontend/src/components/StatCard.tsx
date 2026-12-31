import * as React from "react";
import type { LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";

type Tone = "primary" | "success" | "danger" | "warning" | "info" | "neutral";

// Tone colours the value text only; primary/neutral stay calm (foreground).
const TONE: Record<Tone, string> = {
    primary: "text-foreground",
    neutral: "text-foreground",
    success: "text-success",
    danger: "text-destructive",
    warning: "text-warning",
    info: "text-info",
};

interface StatCardProps {
    label: string;
    value: React.ReactNode;
    /** Accepted for caller compatibility; Ledger stat tiles render no icon. */
    icon?: LucideIcon;
    tone?: Tone;
    onClick?: () => void;
    loading?: boolean;
    /** Small, muted line under the primary value — e.g. an abbreviated
     * Lakh/Crore form for currency cards. Renders nothing when omitted. */
    secondaryValue?: React.ReactNode;
    /** Native `title=""` attribute on the value element — full-precision
     * value on hover. Not set when omitted. */
    title?: string;
    /** Opt-in to the denser layout (tighter padding/icon/gap) and
     * length-aware value sizing, for pages whose values can be long
     * currency strings. Defaults to `false` so every EXISTING caller
     * (Dashboard, ReconciliationIssues, ReconciliationPanel) keeps
     * rendering at its original size/spacing/fixed font — this prop must
     * be explicitly passed `true` to change anything for them. */
    compact?: boolean;
}

// Length-aware sizing for string values only (a plain `.length` check at
// render time, never a DOM measurement) — keeps long, unbreakable currency
// strings (e.g. "1,26,90,443.00") from clipping against the card's own
// `overflow-hidden`. Only ever consulted when `compact` is true — the
// default (non-compact) callers always get the original fixed size
// regardless of their value's type/length (this also sidesteps a real bug
// the compact mode would otherwise inherit: `cif_difference` on the
// Reconciliation pages arrives as a STRING at runtime — DRF's default
// `COERCE_DECIMAL_TO_STRING` — so a length check on non-compact callers
// would have silently shrunk that one card on real data, not just in the
// currently-zero test fixtures).
// Thresholds are deliberately conservative: undershooting is invisible,
// overshooting reintroduces the clipping bug.
function valueTextSize(value: React.ReactNode): string {
    if (typeof value !== "string") return "text-lg";
    const len = value.length;
    if (len <= 6) return "text-lg";
    if (len <= 10) return "text-lg";
    if (len <= 14) return "text-lg";
    return "text-base";
}

export default function StatCard({
    label, value, tone = "primary", onClick, loading, secondaryValue, title, compact = false,
}: StatCardProps) {
    const interactive = !!onClick;
    const Comp = interactive ? "button" : "div";
    return (
        <Comp
            onClick={onClick}
            className={cn(
                "app-stat-card flex w-full flex-col justify-center overflow-hidden rounded-lg border border-border bg-card text-left shadow-sm",
                compact ? "px-3.5 py-3" : "px-5 py-4",
                interactive && "cursor-pointer transition-colors hover:border-[var(--tb-border-strong)] focus-visible:outline-2 focus-visible:outline-ring"
            )}
        >
            <div className="text-xs font-medium text-muted-foreground">{label}</div>
            <div
                title={title}
                className={cn(
                    "mt-1 font-mono font-semibold leading-none tabular-nums",
                    TONE[tone],
                    // Only guaranteed single-line in compact mode (see valueTextSize).
                    compact && "whitespace-nowrap",
                    compact && !loading ? valueTextSize(value) : "text-lg",
                )}
            >
                {loading
                    ? <span className="inline-block h-7 w-14 animate-pulse rounded-md bg-muted" />
                    : (value ?? "—")}
            </div>
            {!loading && secondaryValue != null && (
                <div className="mt-1 whitespace-nowrap text-xs text-muted-foreground">
                    {secondaryValue}
                </div>
            )}
        </Comp>
    );
}
