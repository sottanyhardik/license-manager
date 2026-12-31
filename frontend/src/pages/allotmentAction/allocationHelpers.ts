import type { AllottedDetailGroup } from "./types";

export function getAllocationErrorMessage(error: unknown): string {
    const data = (error as any)?.response?.data ?? error as any;
    const item = data?.item_name;
    if (data?.code === "NO_PLANNED_BALANCE") return `Cannot allocate ${item || "this item"}: no planned quantity or value remains.`;
    return data?.message || data?.detail || data?.error || data?.errors?.[0]?.message || data?.errors?.[0]?.error || "The allocation could not be completed.";
}

function addDecimalStrings(left: unknown, right: unknown): string {
    const parts = (value: unknown) => {
        const text = String(value ?? "0").trim();
        const match = /^(-?)(\d+)(?:\.(\d+))?$/.exec(text);
        return match ? { negative: match[1] === "-", whole: match[2], fraction: match[3] || "" } : { negative: false, whole: "0", fraction: "" };
    };
    const a = parts(left);
    const b = parts(right);
    const scale = Math.max(a.fraction.length, b.fraction.length);
    const toUnits = ({ negative, whole, fraction }: ReturnType<typeof parts>) => {
        const magnitude = BigInt(`${whole}${fraction.padEnd(scale, "0")}`);
        return negative ? -magnitude : magnitude;
    };
    const sum = toUnits(a) + toUnits(b);
    if (scale === 0) return sum.toString();
    const negative = sum < 0n;
    const digits = (negative ? -sum : sum).toString().padStart(scale + 1, "0");
    return `${negative ? "-" : ""}${digits.slice(0, -scale)}.${digits.slice(-scale)}`;
}

/**
 * The allocation ledger keeps an entry per canonical plan/source identity.
 * The operator-facing table is easier to reconcile at the licence + serial
 * level, so aggregate only its display projection.  Mutations still target
 * the original ledger IDs exposed in `allocationIds`.
 */
export function aggregateAllottedDetails(details: Array<Record<string, any>>): AllottedDetailGroup[] {
    const groups = new Map<string, AllottedDetailGroup>();
    for (const detail of details) {
        const licenseNumber = String(detail.license_number ?? "").trim();
        const serialNumber = String(detail.serial_number ?? "").trim();
        // Do not collapse incomplete identifiers: only a known licence/serial
        // pair represents the same displayed source item.
        const key = licenseNumber && serialNumber
            ? `${licenseNumber}\u0000${serialNumber}`
            : `allocation\u0000${detail.id}`;
        const existing = groups.get(key);
        if (existing) {
            existing.qty = addDecimalStrings(existing.qty, detail.qty);
            existing.cif_fc = addDecimalStrings(existing.cif_fc, detail.cif_fc);
            existing.allocationIds.push(detail.id);
            existing.allocationCount += 1;
        } else {
            groups.set(key, {
                ...detail,
                allocationIds: [detail.id],
                allocationCount: 1,
            });
        }
    }
    return [...groups.values()];
}

