/**
 * Exact decimal arithmetic for money/quantity display maths (BigInt, no floats).
 *
 * The backend is the authority for every financial figure; these helpers only let forms preview the SAME result the
 * server will store, using the SAME rounding mode (Python Decimal ROUND_HALF_UP / ROUND_UP / ROUND_DOWN; both HALF_UP
 * and UP round away from zero). Never use Number arithmetic, toFixed or Math.round on money (audit O-12).
 * Every function returns a fixed-decimal string, or null when an input is not a finite number (or divides by zero).
 */
export type RoundingMode = "HALF_UP" | "UP" | "DOWN";

type Dec = { n: bigint; s: number }; // value = n / 10^s

const POW10: bigint[] = [];
const pow10 = (k: number): bigint => (POW10[k] ??= 10n ** BigInt(k));

export function parseDecimal(value: unknown): Dec | null {
    const str = (typeof value === "number" ? (Number.isFinite(value) ? String(value) : "") : String(value ?? "")).trim();
    const m = /^([+-]?)(\d*)(?:\.(\d*))?(?:[eE]([+-]?\d+))?$/.exec(str);
    if (!m) return null;
    const [, sign, intPart = "", fracPart = "", exp] = m;
    if (!intPart && !fracPart) return null;
    let digits = (intPart || "0") + fracPart;
    let scale = fracPart.length - (exp ? parseInt(exp, 10) : 0);
    if (scale < 0) { digits += "0".repeat(-scale); scale = 0; }
    const n = BigInt(digits);
    return { n: sign === "-" ? -n : n, s: scale };
}

function divInt(n: bigint, d: bigint, mode: RoundingMode): bigint {
    if (d < 0n) { n = -n; d = -d; }
    const neg = n < 0n;
    const a = neg ? -n : n;
    let q = a / d;
    const r = a % d;
    if (r !== 0n && (mode === "UP" || (mode === "HALF_UP" && r * 2n >= d))) q += 1n;
    return neg ? -q : q;
}

const rescale = (x: Dec, dp: number, mode: RoundingMode): bigint =>
    x.s <= dp ? x.n * pow10(dp - x.s) : divInt(x.n, pow10(x.s - dp), mode);

function format(n: bigint, dp: number): string {
    const neg = n < 0n;
    const digits = (neg ? -n : n).toString().padStart(dp + 1, "0");
    const body = dp ? `${digits.slice(0, -dp)}.${digits.slice(-dp)}` : digits;
    return neg && /[1-9]/.test(body) ? `-${body}` : body;
}

/** a x b rounded to `dp` decimals. */
export function mulRound(a: unknown, b: unknown, dp: number, mode: RoundingMode = "HALF_UP"): string | null {
    const x = parseDecimal(a); const y = parseDecimal(b);
    if (!x || !y) return null;
    return format(rescale({ n: x.n * y.n, s: x.s + y.s }, dp, mode), dp);
}

/** a / b rounded to `dp` decimals; null when b is zero. */
export function divRound(a: unknown, b: unknown, dp: number, mode: RoundingMode = "HALF_UP"): string | null {
    const x = parseDecimal(a); const y = parseDecimal(b);
    if (!x || !y || y.n === 0n) return null;
    return format(divInt(x.n * pow10(dp + y.s), y.n * pow10(x.s), mode), dp);
}

/** Exact sum rounded to `dp` decimals; values that are not numbers count as 0 (blank form cells). */
export function sumRound(values: unknown[], dp: number, mode: RoundingMode = "HALF_UP"): string {
    const parsed = values.map(parseDecimal).filter((v): v is Dec => v !== null);
    const scale = parsed.reduce((m, v) => Math.max(m, v.s), 0);
    const total = parsed.reduce((t, v) => t + v.n * pow10(scale - v.s), 0n);
    return format(rescale({ n: total, s: scale }, dp, mode), dp);
}

/** Round a single value to `dp` decimals. */
export function roundTo(value: unknown, dp: number, mode: RoundingMode = "HALF_UP"): string | null {
    const x = parseDecimal(value);
    return x ? format(rescale(x, dp, mode), dp) : null;
}
