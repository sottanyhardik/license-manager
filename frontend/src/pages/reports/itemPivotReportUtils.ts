export type ItemPivotPathOptions = {
    format: string; normClass?: unknown; selectedCompanies?: unknown[]; excludeCompanies?: unknown[];
    minBalance?: unknown; licenseStatus?: unknown; recentlyExpiredDays?: unknown; expiryDateFrom?: unknown; expiryDateTo?: unknown; purchaseStatus?: unknown[]; licenseNumbers?: string;
};
export function toFiniteNumber(value: unknown, fallback = 0): number {
    const parsed = Number.parseFloat(String(value ?? ""));
    return Number.isFinite(parsed) ? parsed : fallback;
}
const normalizeFilterValues = (values?: unknown[]) => Array.isArray(values) ? values.map((value) => String(value ?? "").trim()).filter(Boolean) : [];
export function buildItemPivotReportPath({ format, normClass, selectedCompanies = [], excludeCompanies = [], minBalance = 200, licenseStatus = "active", recentlyExpiredDays = "", expiryDateFrom, expiryDateTo, purchaseStatus = [], licenseNumbers = "" }: ItemPivotPathOptions): string {
    const params = new URLSearchParams({ format, days: "30" });
    const normClassValue = String(normClass ?? "").trim();
    const expiryFrom = String(expiryDateFrom ?? "").trim(); const expiryTo = String(expiryDateTo ?? "").trim();
    if (normClassValue) params.set("sion_norm", normClassValue);
    const included = normalizeFilterValues(selectedCompanies); const excluded = normalizeFilterValues(excludeCompanies); const statuses = normalizeFilterValues(purchaseStatus);
    if (included.length) params.set("company_ids", included.join(",")); if (excluded.length) params.set("exclude_company_ids", excluded.join(","));
    params.set("min_balance", String(toFiniteNumber(minBalance, 200))); params.set("license_status", String(licenseStatus || "active"));
    const recentDays = Math.floor(toFiniteNumber(recentlyExpiredDays, 0)); if (recentDays > 0) params.set("include_recently_expired_days", String(recentDays));
    if (expiryFrom) params.set("expiry_date_from", expiryFrom); if (expiryTo) params.set("expiry_date_to", expiryTo); if (statuses.length) params.set("purchase_status", statuses.join(","));
    const licNos = String(licenseNumbers ?? "").split(",").map((n) => n.trim()).filter(Boolean);
    if (licNos.length) params.set("license_numbers", licNos.join(",")); // backend ignores all other filters
    return `reports/item-pivot/?${params.toString()}`;
}

// Heading of the all-notification total section. Every norm uses this same text.
export const TOTAL_SUMMARY_TITLE = "TOTAL SUMMARY — ALL NOTIFICATIONS";

export const ITEM_FIELD_KEYS = ['hsn_code','description','total_qty','allotted_qty','allotted_cif','debited_qty','boe_used_cif','billed_qty','billed_cif','balance_qty','reallocated_qty','split_status','restriction_percent','restriction_value','plan_qty','planned_cif'];
export const ITEM_FIELD_LABELS = ['HSN CODE','DESCRIPTION','TOTAL QTY','ALLOTTED QTY','ALLOTTED CIF','DEBITED QTY','DEBITED CIF','BILLED QTY','BILLED CIF','BALANCE QTY','REALLOCATED QTY','STATUS','RESTRICTION %','RESTRICTION VAL','PLAN QTY','PLANNED CIF'];

// RUTILE blocks carry a UNIT PRICE column right after BALANCE QTY: total balance CIF / total balance QTY.
export function itemFieldKeys(item: any): string[] {
    if (item?.product_category !== 'RUTILE') return ITEM_FIELD_KEYS;
    return [...ITEM_FIELD_KEYS.slice(0, 10), 'unit_price', ...ITEM_FIELD_KEYS.slice(10)];
}

export function itemFieldLabels(item: any): string[] {
    if (item?.product_category !== 'RUTILE') return ITEM_FIELD_LABELS;
    return [...ITEM_FIELD_LABELS.slice(0, 10), 'UNIT PRICE', ...ITEM_FIELD_LABELS.slice(10)];
}

// A field column is hidden for an item block when every licence cell and the item total for it are null or 0.
// HSN CODE and DESCRIPTION are identity columns and always show.
export const ALWAYS_SHOWN_ITEM_FIELDS = ['hsn_code', 'description'];

export function hasPivotValue(value: unknown): boolean {
    if (typeof value === 'string' && Number.isNaN(Number(value))) return value !== '';  // text cells, e.g. split STATUS
    return value != null && value !== '' && Number(value) !== 0;
}

export function visibleItemFields(item: any, group: any): { key: string; label: string }[] {
    const keys = itemFieldKeys(item);
    const labels = itemFieldLabels(item);
    const total = group.totals?.items?.[item.key];
    return keys
        .map((key, index) => ({ key, label: labels[index] }))
        .filter(({ key }) => ALWAYS_SHOWN_ITEM_FIELDS.includes(key)
            || hasPivotValue(total?.[key])
            || group.licenses.some((license: any) => hasPivotValue(license.items?.[item.key]?.[key])));
}

// Item Summary name: the product category (RUTILE, ALUMINIUM OXIDE, ...), because item names can be raw import descriptions.
export function itemSummaryName(row: { product_category?: string | null; item_name?: string | null }): string {
    const category = row.product_category;
    return category && category !== 'UNCLASSIFIED' ? category : (row.item_name || '');
}

// Summary unit price = planned CIF / balance qty; blank when no balance qty is left.
export const summaryUnitPrice = (plannedCif: unknown, balanceQty: unknown) => (Number(balanceQty) > 0 ? Number(plannedCif) / Number(balanceQty) : null);

// One Item Summary row per matrix item, read from the same totals the matrix shows above it.
// The SION suffix is dropped from the fallback name because the SION has its own column.
export function itemSummaryRowsFromMatrix(group: any): any[] {
    return (group.item_groups || []).map((item: any) => {
        const total = group.totals?.items?.[item.key] || {};
        const cells = (group.licenses || []).map((license: any) => license.items?.[item.key] && { ...license.items[item.key], licenseTotalCif: Number(license.total_cif) || 0 }).filter(Boolean);
        const sionSuffix = ` - ${item.sion}`;
        const rawName = item.name?.endsWith(sionSuffix) ? item.name.slice(0, -sionSuffix.length) : item.name;
        return {
            item_name: itemSummaryName({ product_category: item.product_category, item_name: rawName }),
            product_category: item.product_category, raw_name: rawName, canonical_item_id: item.canonical_item_id,
            sion: item.sion,
            hsn_codes: [...new Set(cells.map((cell: any) => cell.hsn_code).filter(Boolean))],
            license_count: cells.length,
            total_cif: cells.reduce((sum: number, c: any) => sum + c.licenseTotalCif, 0), total_qty: total.total_qty, allotted_qty: total.allotted_qty, allotted_cif: total.allotted_cif,
            boe_used_qty: total.debited_qty, boe_used_cif: total.boe_used_cif, balance_qty: total.balance_qty, balance_cif: total.balance_cif,
            unit_price: summaryUnitPrice(total.planned_cif, total.balance_qty), planned_qty: total.plan_qty, planned_cif: total.planned_cif,
        };
    });
}

// A matrix column is keyed by product category, so several distinct items can share one column (DEF-021) and
// itemSummaryRowsFromMatrix would show them as one row named after the first. The backend projection is keyed by
// canonical item + SION. Matrix columns are keyed `<category>:<SION>` with every unclassified item sharing the
// `UNCLASSIFIED` bucket, so for each column take the backend rows with the same SION and the same category bucket;
// when that is more than one item, show one row per item instead of the column row. Otherwise keep the column row
// and tag it with its canonical item id so the all-notification merge can match it. Quantities line up with the matrix columns (balance_qty there is
// availability). Per-item balance CIF is not apportionable from a category column, so it stays blank; the SUBTOTAL
// keeps using the matrix rows, so it does not change.
export const isClassifiedCategory = (category: unknown) => !!category && category !== 'UNCLASSIFIED';
const categoryBucket = (category: unknown) => (isClassifiedCategory(category) ? String(category) : 'UNCLASSIFIED');
export function itemSummaryDisplayRows(group: any): { rows: any[]; subtotalRows: any[] } {
    const matrixRows = itemSummaryRowsFromMatrix(group);
    const items: any[] = group?.item_summary || [];
    const rows = matrixRows.flatMap((column: any) => {
        const matches = items.filter((row: any) => (row.sion || '') === (column.sion || '')
            && categoryBucket(row.product_category) === categoryBucket(column.product_category));
        if (matches.length > 1) {
            return matches.map((row: any) => ({
                ...row, split: true, item_name: row.item_name || itemSummaryName(row),
                balance_qty: row.available_qty, balance_cif: null, unit_price: summaryUnitPrice(row.planned_cif, row.available_qty),
            }));
        }
        // One match: that item's id. None: the column's own id, so a column without a backend row still merges by id across notifications.
        return [matches.length === 1 ? { ...column, canonical_item_id: matches[0].canonical_item_id } : column];
    });
    return { rows, subtotalRows: matrixRows };
}

// SUBTOTAL for the Item Summary rows. Unit price is the balance-weighted average of the rows that have one.
export function itemSummarySubtotal(rows: any[], totalCif?: number): Record<string, number | null> {
    const sum = (key: string) => rows.reduce((total, row) => total + (Number(row[key]) || 0), 0);
    return {
        total_cif: totalCif ?? sum('total_cif'), total_qty: sum('total_qty'), allotted_qty: sum('allotted_qty'), allotted_cif: sum('allotted_cif'),
        boe_used_qty: sum('boe_used_qty'), boe_used_cif: sum('boe_used_cif'), balance_qty: sum('balance_qty'), balance_cif: sum('balance_cif'),
        planned_qty: sum('planned_qty'), planned_cif: sum('planned_cif'),
        unit_price: summaryUnitPrice(sum('planned_cif'), sum('balance_qty')),
    };
}

// All-notification total built as the sum of each notification's Item Summary rows, so the two always reconcile.
export function sumItemSummaryGroups(groups: any[], base: any): any {
    const merged = new Map<string, any>();
    const mergedSubtotal = new Map<string, any>(); // matrix rows: the SUBTOTAL must not change when rows are split per item (DEF-021)
    let totalCif = 0;
    const FIELDS = ['license_count', 'total_cif', 'total_qty', 'allotted_qty', 'allotted_cif', 'boe_used_qty', 'boe_used_cif', 'balance_qty', 'balance_cif', 'planned_qty', 'planned_cif'];
    // Canonical id when known, so one item is one row whether a notification split it or kept its column row.
    const add = (into: Map<string, any>, row: any, byCanonical: boolean) => {
        const key = `${byCanonical && row.canonical_item_id != null ? `id:${row.canonical_item_id}` : row.item_name}\u0000${row.sion}`;
        const acc = into.get(key);
        if (!acc) { into.set(key, { ...row, hsn_codes: [...(row.hsn_codes || [])] }); return; }
        for (const f of FIELDS) acc[f] = (Number(acc[f]) || 0) + (Number(row[f]) || 0);
        // A split row has the item's own name; a kept row only the category's. Whichever order they arrive in, show the item's.
        if (row.split && !acc.split) { acc.split = true; acc.item_name = row.item_name; acc.product_category = row.product_category; }
        acc.hsn_codes = [...new Set([...acc.hsn_codes, ...(row.hsn_codes || [])])];
    };
    for (const group of groups) {
        totalCif += (group.licenses || []).filter((l: any) => Object.keys(l.items || {}).length).reduce((t: number, l: any) => t + (Number(l.total_cif) || 0), 0);
        const { rows, subtotalRows } = itemSummaryDisplayRows(group);
        rows.forEach(row => add(merged, row, true));
        subtotalRows.forEach(row => add(mergedSubtotal, row, false));
    }
    if (!merged.size) return base;
    // Balance CIF is not apportionable per item, so an item that any notification split has none; summing the
    // other notifications' figures would read as complete and be partial.
    for (const row of merged.values()) if (row.split) row.balance_cif = null;
    return { ...base, item_summary: [...merged.values()], item_summary_subtotal_rows: [...mergedSubtotal.values()], item_summary_totals: { total_cif: totalCif } };
}

// Reallocated qty is a signed planning move (+ on the over-debited member, - on the one absorbing it), so it is not clamped at 0.
export const signedPivotQty = (value: unknown) => {
    const n = Number(value);
    if (value == null || value === '' || !Number.isFinite(n)) return '—';
    return `${n > 0 ? '+' : ''}${n.toLocaleString('en-IN', { minimumFractionDigits: 3, maximumFractionDigits: 3 })}`;
};
