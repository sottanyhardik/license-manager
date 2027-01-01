import { formatDateForInput } from "../utils/dateFormatter";

export function formatTradeDateForApi(date: any): any {
    if (!date) return null;
    if (!(date instanceof Date)) return date;
    return formatDateForInput(date);
}

export function getEntityId(value: any) {
    return typeof value === "object" ? value?.id : value;
}

function removeEmptyId(record: Record<string, any>) {
    if (record.id === "" || record.id === null || record.id === undefined) {
        delete record.id;
    }
    return record;
}

export function cleanTradeLine(line: Record<string, any>) {
    const cleanedLine = removeEmptyId({ ...line });
    if (cleanedLine.sr_number && typeof cleanedLine.sr_number === "object") {
        cleanedLine.sr_number = cleanedLine.sr_number.id;
    }
    cleanedLine.hsn_code = "49070000";
    return cleanedLine;
}

export function cleanIncentiveLine(line: Record<string, any>) {
    const cleanedLine = removeEmptyId({ ...line });
    if (cleanedLine.incentive_license && typeof cleanedLine.incentive_license === "object") {
        cleanedLine.incentive_license = cleanedLine.incentive_license.id;
    }
    return cleanedLine;
}

export function cleanTradePayment(payment: Record<string, any>) {
    return removeEmptyId({
        ...payment,
        date: formatTradeDateForApi(payment.date),
    });
}

export function buildTradeJsonPayload(formData: Record<string, any>, autoCreatePaired: boolean) {
    const isIncentiveTrade = formData.license_type === "INCENTIVE";
    return {
        direction: formData.direction,
        license_type: formData.license_type,
        from_company: getEntityId(formData.from_company),
        to_company: getEntityId(formData.to_company),
        boes: (formData.boes || []).filter(Boolean).map(getEntityId),
        invoice_number: formData.invoice_number?.trim() || "",
        invoice_date: formatTradeDateForApi(formData.invoice_date),
        remarks: formData.remarks || "",
        from_pan: formData.from_pan || "",
        from_gst: formData.from_gst || "",
        from_addr_line_1: formData.from_addr_line_1 || "",
        from_addr_line_2: formData.from_addr_line_2 || "",
        to_pan: formData.to_pan || "",
        to_gst: formData.to_gst || "",
        to_addr_line_1: formData.to_addr_line_1 || "",
        to_addr_line_2: formData.to_addr_line_2 || "",
        // The two license types use different line models. Exclude inactive
        // (possibly hidden) rows so their required fields are never validated.
        lines: isIncentiveTrade ? [] : (formData.lines || []).map(cleanTradeLine),
        incentive_lines: isIncentiveTrade ? (formData.incentive_lines || []).map(cleanIncentiveLine) : [],
        payments: (formData.payments || []).map(cleanTradePayment),
        auto_create_paired: autoCreatePaired,
    };
}

// Mirrors the server's compute_amount() with exact integer math (DEF-009): no float drift, ROUND_HALF_UP.
const scaled = (v: unknown, dp: number): bigint => {
    let s = String(v ?? "").trim();
    if (/e/i.test(s)) s = Number(s).toFixed(12);
    if (!/^-?\d*\.?\d*$/.test(s) || s === "" || s === "-" || s === ".") return 0n;
    const neg = s.startsWith("-");
    const [i = "", f = ""] = s.replace("-", "").split(".");
    let n = BigInt((i || "0") + f.slice(0, dp).padEnd(dp, "0"));
    if (f.length > dp && f.charCodeAt(dp) >= 53) n += 1n;
    return neg ? -n : n;
};

const divRoundHalfUp = (n: bigint, d: bigint): string => {
    const neg = n < 0n;
    const a = neg ? -n : n;
    const q = (a * 2n + d) / (d * 2n);
    const out = (neg ? -q : q).toString().padStart(3, "0");
    return `${out.slice(0, -2)}.${out.slice(-2)}`;
};

export type TradeAmountInput = { mode?: string; qty_kg?: unknown; rate_inr_per_kg?: unknown; cif_inr?: unknown; fob_inr?: unknown; pct?: unknown };

export const computeLineAmount = (l: TradeAmountInput): string => {
    if (l.mode === "QTY") return divRoundHalfUp(scaled(l.qty_kg, 4) * scaled(l.rate_inr_per_kg, 3), 100000n);
    if (l.mode === "CIF_INR") return divRoundHalfUp(scaled(l.cif_inr, 2) * scaled(l.pct, 6), 100000000n);
    if (l.mode === "FOB_INR") return divRoundHalfUp(scaled(l.fob_inr, 2) * scaled(l.pct, 6), 100000000n);
    return "0.00";
};

export const computeIncentiveAmount = (licenseValue: unknown, ratePct: unknown): string =>
    divRoundHalfUp(scaled(licenseValue, 2) * scaled(ratePct, 6), 100000000n);
