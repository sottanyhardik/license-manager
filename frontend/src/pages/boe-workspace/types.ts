export type ReconStatus = "MATCHED" | "EXTERNAL" | "PENDING" | "UNMATCHED" | "HIDDEN";
export const RECON_STATUSES: ReconStatus[] = ["MATCHED", "EXTERNAL", "PENDING", "UNMATCHED", "HIDDEN"];

/** Money / quantity values arrive as decimal STRINGS and are never converted for arithmetic. */
export interface BoeRow {
    id: number;
    bill_of_entry_number: string;
    bill_of_entry_date: string | null;
    port_id: number | null;
    port_name: string | null;
    company_id: number | null;
    company_name: string | null;
    invoice_no: string | null;
    invoice_date: string | null;
    product_name: string | null;
    license_numbers: string[];
    item_count: number;
    total_quantity: string;
    total_cif_fc: string;
    total_cif_inr: string;
    invoice_allocated_cif_fc: string;
    reconciliation_status: ReconStatus;
    has_dispute: boolean;
    has_pdf: boolean;
    is_fetch: boolean;
    modified_on: string | null;
}

export interface WorkspaceSummary {
    total_boes: number;
    total_cif_fc: string;
    total_cif_inr: string;
    total_quantity: string;
    matched: number;
    external: number;
    pending: number;
    unmatched: number;
    hidden: number;
}

export interface WorkspaceList {
    count: number;
    page: number;
    page_size: number;
    num_pages: number;
    results: BoeRow[];
    summary?: WorkspaceSummary;
}

export interface BoeItem {
    id: number;
    license_id: number | null;
    license_number: string | null;
    item_serial_number: number | null;
    item_description: string | null;
    hs_code: string | null;
    transaction_type: string;
    qty: string;
    cif_fc: string;
    cif_inr: string;
    is_frozen: boolean;
    is_dispute: boolean;
    invoice_allocated_cif_fc: string;
    external_invoice_number: string | null;
}

export interface BoeLicence {
    license_id: number;
    license_number: string;
    boe_cif_fc: string;
    boe_qty: string;
    financial_available_cif: string;
    is_over_utilised: boolean;
}

export interface BoeDetail {
    boe: BoeRow & {
        exchange_rate: string | null;
        appraisement: string | null;
        ooc_date: string | null;
        cha: string | null;
        comments: string | null;
        planning_target_item_name: string | null;
        allotment_ids: number[];
        created_on: string | null;
        created_by: string | null;
        modified_by: string | null;
    };
    items: BoeItem[];
    licences: BoeLicence[];
    allotments: { id: number; item_name: string; invoice: string; company: string; required_quantity: string; allocated_cif_fc: string }[];
    invoices: { trade_id: number; invoice_number: string; invoice_date: string | null; direction: string; allocated_cif_fc: string }[];
    reconciliation: {
        status: ReconStatus;
        total_cif_fc: string;
        invoice_allocated_cif_fc: string;
        notes: { id: number; status: string; text: string; created_on: string }[];
    };
    documents: { kind: string; name: string; url: string }[];
    audit: { id: number; action: string; reason: string; user: string; created_on: string }[];
    permissions: { can_write: boolean };
}

/** Ordering keys accepted by the backend (contract section 1). */
export const ORDERING_KEYS = [
    "bill_of_entry_date", "bill_of_entry_number", "company_name", "port_name",
    "total_cif_fc", "total_quantity", "item_count", "modified_on",
] as const;
export type OrderingKey = (typeof ORDERING_KEYS)[number];

export interface WorkspaceParams {
    page: number;
    page_size: number;
    ordering: string;
    search: string;
    bill_of_entry_number: string;
    invoice_no: string;
    license_number: string;
    date_from: string;
    date_to: string;
    reconciliation_status: string; // comma list
}
