import type { LicenceItemRow } from "./LicenceItemList";

export const itemMetrics = [
    ["TOTAL QTY", "quantity", 1000],
    ["DEBITED QTY", "debited_quantity", 1000],
    ["DEBITED CIF", "debited_cif", 1000],
    ["BALANCE QTY", "available_quantity", 1000],
    ["UNIT PRICE", "unit_price", null],
    ["PLANNED CIF", "planned_cif", 100],
] as const;

export const exportColumns = [
    ["SR NO", 72], ["DFIA NO", 160, "license_number"],
    ["EXPIRY DT", 120, "license_expiry_date"], ["TOTAL CIF", 135], ["BALANCE CIF", 135],
    ["HSN CODE", 106], ["DESCRIPTION", 300],
    ...itemMetrics.map(([label]) => [label, 130] as const),
] as const;

export const columns = [
    ...exportColumns.slice(0, 7),
    ["ITEM NAME", 280],
    ...exportColumns.slice(7),
] as const;

export const frozenColumnCount = 5;
export const isExportNumericColumn = (index: number) => index === 0 || index === 3 || index === 4 || index >= 7;
export const isNumericColumn = (index: number) => index === 0 || index === 3 || index === 4 || index >= 8;

export function licenceItemTotals(groups: LicenceItemRow[][]) {
    const totalCif = sumAtPrecision(groups.map(([row]) => row?.total_cif), 100);
    const balanceCif = sumAtPrecision(groups.map(([row]) => row?.balance_cif), 100);
    const rows = groups.flat();
    return [totalCif, balanceCif, ...itemMetrics.map(([, field, precision]) => (
        precision === null ? null : sumAtPrecision(rows.map((row) => row[field]), precision)
    ))];
}

function sumAtPrecision(values: (number | undefined)[], scale: number) {
    // Source quantities and BOE debit CIF have three decimal places. Accumulate
    // in those units so half-cent display rounding is stable across both views.
    let total = 0n;
    for (const value of values) total += BigInt(Math.round((value ?? 0) * scale));
    return Number(total) / scale;
}

export type LicenceItemTotals = ReturnType<typeof licenceItemTotals>;

export function licenceTotalRow([totalCif, balanceCif, ...items]: LicenceItemTotals) {
    return ["TOTAL", null, null, totalCif, balanceCif, null, null, null, ...items];
}
