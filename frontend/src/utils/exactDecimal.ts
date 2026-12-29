/**
 * Exact decimal arithmetic for form helpers (BigInt, no float). Used where the UI suggests a
 * derived money/rate value the user can still edit; the backend remains the source of truth.
 * Inputs are decimal strings/numbers; anything unparseable (incl. exponent form) returns null.
 */

interface Dec {
    n: bigint; // value * 10^s
    s: number;
}

const DEC_RE = /^([+-]?)(\d*)(?:\.(\d*))?$/;
const pow10 = (k: number): bigint => 10n ** BigInt(k);

export function parseDec(value: unknown): Dec | null {
    const text = String(value ?? "").trim();
    const m = DEC_RE.exec(text);
    if (!m || (!m[2] && !m[3])) return null;
    const frac = m[3] ?? "";
    const n = BigInt((m[2] || "0") + frac) * (m[1] === "-" ? -1n : 1n);
    return { n, s: frac.length };
}

function format(n: bigint, dp: number): string {
    const negative = n < 0n;
    const digits = (negative ? -n : n).toString().padStart(dp + 1, "0");
    const whole = digits.slice(0, digits.length - dp);
    const frac = dp ? `.${digits.slice(digits.length - dp)}` : "";
    return `${negative && n !== 0n ? "-" : ""}${whole}${frac}`;
}

/** a * b rounded half away from zero to `dp` places (matches the backend's ROUND_HALF_UP). */
export function mulRound(a: unknown, b: unknown, dp: number): string | null {
    const x = parseDec(a);
    const y = parseDec(b);
    if (!x || !y) return null;
    const p = x.n * y.n;
    const scale = x.s + y.s;
    if (scale <= dp) return format(p * pow10(dp - scale), dp);
    const d = pow10(scale - dp);
    let q = p / d;
    const r = p % d;
    if ((r < 0n ? -r : r) * 2n >= d) q += p < 0n ? -1n : 1n;
    return format(q, dp);
}

/** a / b to `dp` places; `b` must be > 0. mode "ceil" rounds up (toward +infinity), "half-up" away from zero. */
export function divRound(a: unknown, b: unknown, dp: number, mode: "half-up" | "ceil"): string | null {
    const x = parseDec(a);
    const y = parseDec(b);
    if (!x || !y || y.n <= 0n) return null;
    const num = x.n * pow10(y.s + dp);
    const den = y.n * pow10(x.s);
    let q = num / den;
    const r = num % den;
    if (mode === "ceil") {
        if (r > 0n) q += 1n;
    } else if ((r < 0n ? -r : r) * 2n >= den) {
        q += num < 0n ? -1n : 1n;
    }
    return format(q, dp);
}

export function isPositiveDec(value: unknown): boolean {
    const x = parseDec(value);
    return x !== null && x.n > 0n;
}
