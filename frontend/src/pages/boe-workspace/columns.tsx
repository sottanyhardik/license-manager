import type { ReactNode } from "react";
import Money from "./Money";
import StatusBadge from "./StatusBadge";
import { formatDate, formatDateTime } from "./format";
import type { BoeRow, OrderingKey } from "./types";

export interface Column {
    id: string;
    label: string;
    sortKey?: OrderingKey;
    align?: "right";
    render: (r: BoeRow) => ReactNode;
}

export const COLUMNS: Column[] = [
    { id: "number", label: "BOE no", sortKey: "bill_of_entry_number", render: (r) => r.bill_of_entry_number },
    { id: "date", label: "Date", sortKey: "bill_of_entry_date", render: (r) => formatDate(r.bill_of_entry_date) },
    { id: "port", label: "Port", sortKey: "port_name", render: (r) => r.port_name ?? "-" },
    { id: "importer", label: "Importer", sortKey: "company_name", render: (r) => r.company_name ?? "-" },
    { id: "invoice", label: "Invoice ref", render: (r) => r.invoice_no || "-" },
    { id: "licences", label: "Licence no(s)", render: (r) => r.license_numbers.join(", ") || "-" },
    { id: "items", label: "Items", sortKey: "item_count", align: "right", render: (r) => r.item_count },
    { id: "qty", label: "Qty", sortKey: "total_quantity", align: "right", render: (r) => <Money value={r.total_quantity} /> },
    { id: "cif", label: "CIF (FC)", sortKey: "total_cif_fc", align: "right", render: (r) => <Money value={r.total_cif_fc} /> },
    { id: "alloc", label: "Invoice-allocated CIF", align: "right", render: (r) => <Money value={r.invoice_allocated_cif_fc} /> },
    { id: "status", label: "Status", render: (r) => <StatusBadge status={r.reconciliation_status} /> },
    { id: "updated", label: "Last updated", sortKey: "modified_on", render: (r) => formatDateTime(r.modified_on) },
];

const STORAGE_KEY = "boe-workspace:columns";

export function loadHiddenColumns(): string[] {
    try {
        const raw = localStorage.getItem(STORAGE_KEY);
        const parsed = raw ? JSON.parse(raw) : [];
        return Array.isArray(parsed) ? parsed.filter((x) => typeof x === "string") : [];
    } catch {
        return [];
    }
}

export function saveHiddenColumns(hidden: string[]) {
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(hidden)); } catch { /* storage unavailable */ }
}
