import type { CSSObjectWithLabel, StylesConfig, Theme } from "react-select";

// One skin for every react-select: colours come from the shadcn semantic variables,
// so light/dark follow the active theme. Per-instance sizing goes through skin({...}).
export const selectTheme = (t: Theme): Theme => ({
    ...t,
    borderRadius: 8,
    spacing: { ...t.spacing, controlHeight: 36 },
    colors: {
        ...t.colors,
        primary: "var(--primary)",
        primary75: "color-mix(in srgb, var(--primary) 75%, transparent)",
        primary50: "color-mix(in srgb, var(--primary) 18%, transparent)",
        primary25: "var(--accent)",
        danger: "var(--destructive)",
        dangerLight: "color-mix(in srgb, var(--destructive) 15%, transparent)",
        neutral0: "var(--card)",
        neutral5: "var(--muted)",
        neutral10: "var(--border)",
        neutral20: "var(--input)",
        neutral30: "var(--ring)",
        neutral40: "var(--muted-foreground)",
        neutral50: "var(--muted-foreground)",
        neutral60: "var(--muted-foreground)",
        neutral70: "var(--foreground)",
        neutral80: "var(--foreground)",
        neutral90: "var(--foreground)",
    },
});

type Styles = StylesConfig<any, any, any>;

const base: Styles = {
    // react-select hard-codes white text on a selected option; use the token that pairs with --primary.
    option: (b, s) => (s.isSelected ? { ...b, color: "var(--primary-foreground)" } : b),
    // Above Radix dialogs (z-1050/1061) and the app's own popovers.
    // pointerEvents: a modal Radix drawer sets body{pointer-events:none}; a body-portaled menu inherits it, so clicks fall through and nothing can be picked.
    menuPortal: (b) => ({ ...b, zIndex: 1070, pointerEvents: "auto" }),
    menu: (b) => ({ ...b, zIndex: 1070 }),
    // The empty search input collapses to ~2px; give it a 24px target (axe target-size, WCAG 2.5.8).
    input: (b) => ({ ...b, gridTemplateColumns: "0 minmax(24px, min-content)" }),
};

/** Base skin plus per-instance overrides; an override receives the skinned style as its `base`. */
export function skin(extra: Styles = {}): Styles {
    const out: Record<string, unknown> = { ...base };
    for (const [key, fn] of Object.entries(extra)) {
        const prev = (base as Record<string, any>)[key];
        out[key] = (b: CSSObjectWithLabel, s: unknown) => (fn as any)(prev ? prev(b, s) : b, s);
    }
    return out as Styles;
}
