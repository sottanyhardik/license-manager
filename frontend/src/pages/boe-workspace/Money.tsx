import { formatDecimal, isNegative } from "./format";

/** Shows the API string as-is (grouped); negatives are red and never clamped. */
export default function Money({ value, className = "" }: { value: string | null | undefined; className?: string }) {
    const neg = isNegative(value);
    return (
        <span className={`tabular-nums ${neg ? "text-destructive font-medium" : ""} ${className}`} data-negative={neg || undefined}>
            {formatDecimal(value)}
        </span>
    );
}
