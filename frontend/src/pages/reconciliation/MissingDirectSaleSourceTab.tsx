import { Fragment, useState } from "react";
import { Link } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { getErrorMessage } from "@/utils/errorUtils";
import { useReconTabQuery } from "./useReconTabQuery";
import ReconPagination from "./ReconPagination";
import { fmtList, pick, type ReconRow } from "./reconciliationHelpers";

type DirectSaleSourceRow = ReconRow & {
    import_item_id?: number | string;
    license_id?: number | string | null;
    license_number?: string;
    licence_number?: string;
    sr_number_label?: string;
    canonical_item_name?: string;
    hsn?: string;
    stored_available_quantity?: string | number | null;
    canonical_available_quantity?: string | number | null;
    stored_available_cif?: string | number | null;
    canonical_available_cif?: string | number | null;
    direct_sale_source_status?: string;
    reason?: string;
    recommended_action?: string;
    warnings?: unknown;
    source_transaction_refs?: unknown;
};

const REQUIRED_FIELDS = [
    "import_item_id",
    "license_number",
    "sr_number_label",
    "direct_sale_source_status",
    "reason",
    "recommended_action",
];

function hasRequiredFields(row: ReconRow): boolean {
    return REQUIRED_FIELDS.every((field) => pick(row, field) !== null);
}

function statusLabel(status: unknown): string {
    const value = String(status ?? "").toUpperCase();
    if (value === "INCOMPLETE") return "Source incomplete";
    if (value === "VERIFIED_ZERO") return "Verified zero";
    if (value === "VERIFIED_SOURCE_ROWS") return "Verified source rows";
    if (value === "COMPLETE") return "Source complete";
    if (value === "UNKNOWN") return "Source unknown";
    return value || "—";
}

function parseDecimal(value: unknown, digits: number): bigint | null {
    if (value === null || value === undefined || value === "") return null;
    const text = String(value).trim();
    const match = text.match(/^([+-]?)(\d+)(?:\.(\d+))?$/);
    if (!match) return null;
    const [, sign, whole, fraction = ""] = match;
    const scaled = `${whole}${fraction.padEnd(digits, "0").slice(0, digits)}`.replace(/^0+(?=\d)/, "");
    const parsed = BigInt(scaled || "0");
    return sign === "-" ? -parsed : parsed;
}

function formatScaledDecimal(value: bigint, digits: number): string {
    const negative = value < 0n;
    const absolute = (negative ? -value : value).toString().padStart(digits + 1, "0");
    const whole = absolute.slice(0, -digits) || "0";
    const fraction = digits ? `.${absolute.slice(-digits)}` : "";
    return `${negative ? "-" : ""}${whole}${fraction}`;
}

function fmtDecimal(value: unknown, digits: number): string {
    const parsed = parseDecimal(value, digits);
    return parsed === null ? "—" : formatScaledDecimal(parsed, digits);
}

function decimalDifference(stored: unknown, canonical: unknown, digits: number): string {
    const storedDecimal = parseDecimal(stored, digits);
    const canonicalDecimal = parseDecimal(canonical, digits);
    if (storedDecimal === null || canonicalDecimal === null) return "—";
    return formatScaledDecimal(canonicalDecimal - storedDecimal, digits);
}

function sourceRefEntries(value: unknown): Array<[string, string]> {
    if (!value || typeof value !== "object") return [];
    return Object.entries(value as Record<string, unknown>).map(([key, raw]) => [key, fmtList(raw)]);
}

function rowIdentity(row: DirectSaleSourceRow): string {
    const licence = String(pick(row, "license_number", "licence_number") ?? "—");
    const sr = String(pick(row, "sr_number_label", "sr_number", "import_item_id") ?? "—");
    return `${licence} SR ${sr}`;
}

function LoadingTable() {
    return (
        <div className="space-y-2 p-3" aria-busy="true" aria-label="Loading missing direct-sale source queue">
            <Skeleton className="h-8 w-full" />
            <Skeleton className="h-8 w-full" />
            <Skeleton className="h-8 w-3/4" />
        </div>
    );
}

export default function MissingDirectSaleSourceTab() {
    const { data, malformed, isLoading, isError, error, pagination, refetch } = useReconTabQuery(
        "missing-direct-sale-source",
        "reconciliation/missing-direct-sale-source/",
    );
    const [expanded, setExpanded] = useState<string | null>(null);

    if (isError) {
        return <p className="p-4 text-sm text-destructive">{getErrorMessage(error)}</p>;
    }

    if (isLoading) return <LoadingTable />;

    const rows = data ?? [];
    if (malformed || rows.some((row) => !hasRequiredFields(row))) {
        return (
            <div className="space-y-3 p-4 text-sm text-destructive">
                <p>Missing direct-sale source response could not be displayed safely.</p>
                <Button type="button" variant="outline" size="sm" onClick={refetch}>
                    Retry missing direct-sale source queue
                </Button>
            </div>
        );
    }

    if (rows.length === 0) {
        return (
            <div className="px-6 py-14 text-center">
                <p className="text-sm font-semibold text-foreground">No missing direct-sale source exceptions found</p>
                <p className="mt-1 text-xs text-muted-foreground">Verified direct-sale source coverage is complete for the current filters.</p>
            </div>
        );
    }

    return (
        <>
            <div className="app-data-table table-responsive-mobile" role="region" aria-label="Missing direct-sale source queue" tabIndex={0}>
                <table className="table table-hover">
                    <thead>
                        <tr>
                            <th scope="col">Licence</th>
                            <th scope="col">Import Item</th>
                            <th scope="col">Canonical Product</th>
                            <th scope="col">HSN</th>
                            <th scope="col">Source Status</th>
                            <th scope="col" className="text-right">Stored Qty</th>
                            <th scope="col" className="text-right">Canonical Qty</th>
                            <th scope="col" className="text-right">Qty Difference</th>
                            <th scope="col" className="text-right">Stored CIF</th>
                            <th scope="col" className="text-right">Canonical CIF</th>
                            <th scope="col">Reason</th>
                            <th scope="col">Warnings</th>
                            <th scope="col">Recommended Action</th>
                            <th scope="col" className="text-center">Details</th>
                        </tr>
                    </thead>
                    <tbody>
                        {rows.map((raw, index) => {
                            const row = raw as DirectSaleSourceRow;
                            const identity = rowIdentity(row);
                            const importItemId = pick(row, "import_item_id", "license_item_id");
                            const licenseId = pick(row, "license_id", "licence_id");
                            const licenceNumber = String(pick(row, "license_number", "licence_number") ?? "—");
                            const srLabel = String(pick(row, "sr_number_label", "sr_number", "import_item_id") ?? "—");
                            const key = String(pick(row, "id") ?? `${importItemId}-${index}`);
                            const detailsOpen = expanded === key;
                            const refs = sourceRefEntries(pick(row, "source_transaction_refs"));

                            return (
                                <Fragment key={key}>
                                    <tr>
                                        <td data-label="Licence">
                                            {licenseId ? <Link className="text-primary underline-offset-2 hover:underline" to={`/licenses/${licenseId}/overview`}>{licenceNumber}</Link> : licenceNumber}
                                        </td>
                                        <td data-label="Import Item">
                                            {licenseId && importItemId ? (
                                                <Link className="text-primary underline-offset-2 hover:underline" to={`/licenses/${licenseId}/overview?tab=items`}>SR {srLabel}</Link>
                                            ) : `SR ${srLabel}`}
                                        </td>
                                        <td data-label="Canonical Product">{String(pick(row, "canonical_item_name", "product", "description") ?? "—")}</td>
                                        <td data-label="HSN">{String(pick(row, "hsn", "hs_code") ?? "—")}</td>
                                        <td data-label="Source Status">{statusLabel(pick(row, "direct_sale_source_status"))}</td>
                                        <td data-label="Stored Qty" className="text-right tabular-nums">{fmtDecimal(pick(row, "stored_available_quantity"), 3)}</td>
                                        <td data-label="Canonical Qty" className="text-right tabular-nums">{fmtDecimal(pick(row, "canonical_available_quantity"), 3)}</td>
                                        <td data-label="Qty Difference" className="text-right tabular-nums">{decimalDifference(pick(row, "stored_available_quantity"), pick(row, "canonical_available_quantity"), 3)}</td>
                                        <td data-label="Stored CIF" className="text-right tabular-nums">{fmtDecimal(pick(row, "stored_available_cif"), 2)}</td>
                                        <td data-label="Canonical CIF" className="text-right tabular-nums">{fmtDecimal(pick(row, "canonical_available_cif"), 2)}</td>
                                        <td data-label="Reason">{String(pick(row, "reason") ?? "—")}</td>
                                        <td data-label="Warnings">{fmtList(pick(row, "warnings"))}</td>
                                        <td data-label="Recommended Action">{String(pick(row, "recommended_action") ?? "—")}</td>
                                        <td data-label="Details" className="text-center">
                                            <Button
                                                type="button"
                                                variant="outline"
                                                size="sm"
                                                aria-expanded={detailsOpen}
                                                aria-label={`${detailsOpen ? "Hide" : "Show"} direct-sale source details for ${identity}`}
                                                onClick={() => setExpanded(detailsOpen ? null : key)}
                                            >
                                                {detailsOpen ? "Hide" : "Show"}
                                            </Button>
                                        </td>
                                    </tr>
                                    {detailsOpen && (
                                        <tr>
                                            <td colSpan={14}>
                                                <div role="region" aria-label={`Direct-sale source details for ${identity}`} className="rounded-md border border-border bg-muted/30 p-3 text-sm">
                                                    <p className="font-medium text-foreground">{String(pick(row, "reason") ?? "—")}</p>
                                                    <div className="mt-3 grid gap-2 sm:grid-cols-2">
                                                        {refs.length ? refs.map(([label, value]) => (
                                                            <div key={label}>
                                                                <span className="font-medium text-muted-foreground">{label}</span>
                                                                <span className="ml-2">{value}</span>
                                                            </div>
                                                        )) : <span className="text-muted-foreground">No source references reported.</span>}
                                                    </div>
                                                </div>
                                            </td>
                                        </tr>
                                    )}
                                </Fragment>
                            );
                        })}
                    </tbody>
                </table>
            </div>
            <ReconPagination pagination={pagination} />
        </>
    );
}
