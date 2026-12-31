/** Display helpers and the trade-lines column set, shared by the trades list and the trade view drawer. */

export const dash = "—";

export function hasValue(value: unknown) {
    return value !== null && value !== undefined && value !== "";
}

/** Keeps explicit zero values visible while preserving API decimal values. */
export function formatInr(value: unknown) {
    if (!hasValue(value)) return dash;
    const parsed = Number(value);
    if (!Number.isFinite(parsed)) return String(value);
    return `₹${parsed.toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;
}

export function formatDecimal(value: unknown, digits = 3) {
    if (!hasValue(value)) return dash;
    const parsed = Number(value);
    if (!Number.isFinite(parsed)) return String(value);
    return parsed.toLocaleString("en-IN", { maximumFractionDigits: digits });
}

export function formatForeignCurrency(value: unknown) {
    if (!hasValue(value)) return dash;
    const parsed = Number(value);
    if (!Number.isFinite(parsed)) return String(value);
    return `$${parsed.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

/** Columns of the trade-lines table, shared by the list's inline detail and the trade view drawer. */
export const tradeLineColumns = [
    { key: "sr_number_label", label: "Sr#", nowrap: true, render: (value: unknown, row: any) => value || (row.sr_number != null ? String(row.sr_number) : dash) },
    { key: "description", label: "Description", muted: true, render: (value: unknown) => hasValue(value) ? value : dash },
    { key: "hsn_code", label: "HSN", nowrap: true, render: (value: unknown) => hasValue(value) ? <code>{String(value)}</code> : dash },
    { key: "qty_kg", label: "Qty (KG)", align: "right", nowrap: true, render: (value: unknown) => formatDecimal(value) },
    { key: "cif_fc", label: "CIF FC $", align: "right", nowrap: true, render: (value: unknown) => formatForeignCurrency(value) },
    { key: "cif_inr", label: "CIF INR", align: "right", nowrap: true, render: (value: unknown) => formatInr(value) },
    { key: "amount_inr", label: "Amount INR", align: "right", nowrap: true, bold: true, render: (value: unknown) => formatInr(value) },
];
