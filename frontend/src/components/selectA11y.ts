/**
 * react-select renders its own <input>; without an aria-label it has no accessible name (axe `label`, critical).
 * An explicit label always wins; otherwise a non-empty string placeholder is used as a safety net.
 */
export function selectAriaLabel(ariaLabel?: string, placeholder?: unknown): string | undefined {
    if (ariaLabel && ariaLabel.trim()) return ariaLabel;
    return typeof placeholder === "string" && placeholder.trim() ? placeholder : undefined;
}
