/** Display-only formatting of decimal strings. No arithmetic is performed on these values. */
export function isNegative(value: string | null | undefined): boolean {
    return typeof value === "string" && value.trim().startsWith("-") && /[1-9]/.test(value);
}

export function formatDecimal(value: string | null | undefined): string {
    if (value === null || value === undefined || value === "") return "-";
    const m = /^(-?)(\d+)(?:\.(\d+))?$/.exec(value.trim());
    if (!m) return value;
    const [, sign, int, frac] = m;
    const grouped = new Intl.NumberFormat("en-IN").format(BigInt(int));
    return `${sign}${grouped}${frac ? `.${frac}` : ""}`;
}

export function formatDate(value: string | null | undefined): string {
    return value ? value.slice(0, 10) : "-";
}

export function formatDateTime(value: string | null | undefined): string {
    return value ? value.replace("T", " ").slice(0, 16) : "-";
}
