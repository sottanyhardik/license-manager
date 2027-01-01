import { Card, CardHeader, CardContent } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { cn } from "@/lib/utils";
import { TOTAL_SUMMARY_TITLE } from "./itemPivotReportUtils";

// Flat C969 entitlement table: one row per product category, eight standard columns.
// Columns and values come from the backend (`c969_entitlement`); the layout is the flat
// row-per-item layout used across the report, not a grouped product matrix.

type EntitlementColumn = { key: string; label: string };
export type EntitlementRow = {
    category: string;
    hsn_code: string;
    description: string;
    total_qty: string;
    allotted_qty: string;
    allotted_cif: string;
    debited_qty: string;
    debited_cif: string;
    balance_qty: string;
    line_count: number;
    license_count: number;
    source_descriptions: string[];
};
export type UnrecognisedItem = {
    import_item_id: number;
    serial_number: number;
    licence_number: string;
    description: string;
    quantity: string;
    unit: string;
    current_classifiers: string[];
};
export type C969Entitlement = {
    columns: EntitlementColumn[];
    rows: EntitlementRow[];
    unrecognised_items?: UnrecognisedItem[];
};

const NUMERIC_DIGITS: Record<string, number> = {
    total_qty: 3,
    allotted_qty: 3,
    allotted_cif: 2,
    debited_qty: 3,
    debited_cif: 2,
    balance_qty: 3,
};

// Same display rule as the rest of the report: blank shows as a dash, negatives never show.
function formatValue(value: unknown, digits: number) {
    if (value == null || value === "") return "—";
    const n = Number(value);
    if (!Number.isFinite(n)) return "—";
    return Math.max(n, 0).toLocaleString("en-IN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

function UnrecognisedTable({ items }: { items: UnrecognisedItem[] }) {
    return (
        <Card className="mb-4 rounded-md shadow-none">
            <CardHeader className="border-b bg-warning/10 py-3">
                <h2 className="text-base font-semibold">Unclassified C969 Lines — to classify</h2>
                <p className="text-xs text-muted-foreground">
                    {items.length === 0
                        ? "No unclassified lines. Every C969 line is named."
                        : `${items.length} line${items.length === 1 ? "" : "s"} name no product yet. Give each a classifier.`}
                </p>
            </CardHeader>
            {items.length > 0 && (
                <CardContent className="p-0">
                    <Table label="Unclassified C969 lines" className="text-xs">
                            <TableHeader className="uppercase tracking-wide">
                                <TableRow>
                                    {["IMPORT ITEM ID", "SERIAL NO", "LICENCE", "ORIGINAL DESCRIPTION", "QUANTITY", "UNIT", "CURRENT CLASSIFIER", "SUGGESTED CLASSIFIER"].map((label) => (
                                        <TableHead key={label} className="whitespace-nowrap border p-2 text-left font-semibold">{label}</TableHead>
                                    ))}
                                </TableRow>
                            </TableHeader>
                            <TableBody>
                                {items.map((item) => (
                                    <TableRow key={item.import_item_id}>
                                        <TableCell className="border p-2 tabular-nums">{item.import_item_id}</TableCell>
                                        <TableCell className="border p-2 tabular-nums">{item.serial_number}</TableCell>
                                        <TableCell className="border p-2">{item.licence_number}</TableCell>
                                        <TableCell className="border p-2">{item.description || "—"}</TableCell>
                                        <TableCell numeric className="whitespace-nowrap border p-2">{formatValue(item.quantity, 3)}</TableCell>
                                        <TableCell className="border p-2">{item.unit || "—"}</TableCell>
                                        <TableCell className="border p-2">{item.current_classifiers.join(", ") || "—"}</TableCell>
                                        <TableCell className="border p-2 text-muted-foreground">to be classified</TableCell>
                                    </TableRow>
                                ))}
                            </TableBody>
                        </Table>
                </CardContent>
            )}
        </Card>
    );
}

export default function C969EntitlementTable({ data, licenceCount }: { data: C969Entitlement; licenceCount?: number }) {
    const columns = data.columns;
    const rows = data.rows;
    return (
        <>
            <Card className="mt-4 rounded-md border-2 border-primary shadow-none">
                <CardHeader className="border-b bg-primary py-3 text-primary-foreground">
                    <h2 className="text-base font-semibold">{TOTAL_SUMMARY_TITLE}</h2>
                    <p className="text-xs opacity-80">{licenceCount != null ? `${licenceCount} Licences · ` : ""}{rows.length} categories</p>
                </CardHeader>
                <CardContent className="p-0">
                    <Table label="C969 total summary" className="text-xs">
                            <TableHeader className="uppercase tracking-wide">
                                <TableRow>
                                    {columns.map((column) => (
                                        <TableHead key={column.key} className="whitespace-nowrap border p-2 text-left font-semibold">
                                            {column.label}
                                        </TableHead>
                                    ))}
                                </TableRow>
                            </TableHeader>
                            <TableBody>
                                {rows.map((row) => (
                                    <TableRow key={row.category}>
                                        {columns.map((column) => {
                                            const digits = NUMERIC_DIGITS[column.key];
                                            const value = (row as Record<string, unknown>)[column.key];
                                            if (digits === undefined) {
                                                const isDescription = column.key === "description";
                                                return (
                                                    <TableCell
                                                        key={column.key}
                                                        className={cn("border p-2", isDescription && "font-semibold")}
                                                        title={isDescription ? row.source_descriptions.join("\n") || undefined : undefined}
                                                    >
                                                        {value == null || value === "" ? "—" : String(value)}
                                                    </TableCell>
                                                );
                                            }
                                            return (
                                                <TableCell key={column.key} className="whitespace-nowrap border p-2 text-right tabular-nums">
                                                    {formatValue(value, digits)}
                                                </TableCell>
                                            );
                                        })}
                                    </TableRow>
                                ))}
                            </TableBody>
                        </Table>
                </CardContent>
            </Card>
            <UnrecognisedTable items={data.unrecognised_items ?? []} />
        </>
    );
}

// Per-notification "Item Summary" for C969: one row per product category, summarising the
// same entitlement lines as the flat table. HSN CODES are the distinct codes of those lines.
const GROUP_SUMMARY_COLUMNS: { key: keyof EntitlementRow | "licenses"; label: string; digits?: number; align: "left" | "right" }[] = [
    { key: "description", label: "ITEM", align: "left" },
    { key: "hsn_code", label: "HSN CODES", align: "left" },
    { key: "license_count", label: "LICENCES", align: "right" },
    { key: "total_qty", label: "TOTAL QTY", digits: 3, align: "right" },
    { key: "allotted_qty", label: "ALLOTTED QTY", digits: 3, align: "right" },
    { key: "allotted_cif", label: "ALLOTTED CIF", digits: 2, align: "right" },
    { key: "debited_qty", label: "DEBITED QTY", digits: 3, align: "right" },
    { key: "debited_cif", label: "DEBITED CIF", digits: 2, align: "right" },
    { key: "balance_qty", label: "BALANCE QTY", digits: 3, align: "right" },
];

const SUM_KEYS = ["total_qty", "allotted_qty", "allotted_cif", "debited_qty", "debited_cif", "balance_qty"] as const;

export function C969GroupSummary({ group }: { group: { c969_entitlement: C969Entitlement } }) {
    const rows = group.c969_entitlement.rows;
    const totals: Record<string, number> = {};
    for (const key of SUM_KEYS) {
        totals[key] = rows.reduce((sum, row) => sum + (Number(row[key]) || 0), 0);
    }
    const licenseCount = rows.reduce((max, row) => Math.max(max, row.license_count), 0);
    return (
        <CardContent className="p-0">
            <Table label="C969 group summary" className="text-xs">
                    <TableHeader className="uppercase tracking-wide">
                        <TableRow>
                            {GROUP_SUMMARY_COLUMNS.map((column) => (
                                <TableHead key={column.label} className={cn("whitespace-nowrap border p-2 font-semibold", column.align === "right" ? "text-right" : "text-left")}>
                                    {column.label}
                                </TableHead>
                            ))}
                        </TableRow>
                    </TableHeader>
                    <TableBody>
                        {rows.map((row) => (
                            <TableRow key={row.category}>
                                <TableCell className="border p-2 font-semibold">{row.category}</TableCell>
                                <TableCell className="border p-2">{row.hsn_code || "—"}</TableCell>
                                <TableCell numeric className="border p-2">{row.license_count}</TableCell>
                                {SUM_KEYS.map((key) => (
                                    <TableCell key={key} className="whitespace-nowrap border p-2 text-right tabular-nums">
                                        {formatValue(row[key], NUMERIC_DIGITS[key])}
                                    </TableCell>
                                ))}
                            </TableRow>
                        ))}
                        <TableRow className="bg-muted font-bold">
                            <TableCell className="border p-2">SUBTOTAL</TableCell>
                            <TableCell className="border p-2">—</TableCell>
                            <TableCell numeric className="border p-2">{licenseCount}</TableCell>
                            {SUM_KEYS.map((key) => (
                                <TableCell key={key} className="whitespace-nowrap border p-2 text-right tabular-nums">
                                    {formatValue(totals[key], NUMERIC_DIGITS[key])}
                                </TableCell>
                            ))}
                        </TableRow>
                    </TableBody>
                </Table>
        </CardContent>
    );
}
