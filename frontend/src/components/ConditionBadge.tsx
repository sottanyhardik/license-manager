import { cn } from "@/lib/utils";
import { TONE_MAP } from "../theme/tokens";

const CONDITION_TONE = { AU: "info", "2%": "danger", "3%": "warning", "5%": "primary", "10%": "success" };

export default function ConditionBadge({ type, size = "sm" }) {
    if (!type) return null;
    const style = TONE_MAP[CONDITION_TONE[type] ?? "neutral"];
    const sizeClasses = size === "xs"
        ? "px-1.5 py-0.5 text-xs"
        : "px-2 py-1 text-xs";
    return (
        <span
            className={cn(
                "ml-1.5 inline-flex items-center whitespace-nowrap rounded font-bold leading-tight",
                sizeClasses
            )}
            style={{
                background: style.bg,
                color: style.fg,
            }}
            title={type === "AU"
                ? "Actual-user condition (non-transferable for this item)"
                : `Restricted: CIF shall not exceed ${type} of total licence CIF`}
        >
            {type}
        </span>
    );
}
