/**
 * LicensesTable — premium accordion list for the /licenses route.
 *
 * Design goals (Linear / Stripe / Vercel quality):
 *  • Collapsed row: single scannable line — number, dates, scheme, status, balance
 *  • Expanded: 75 % tab panel + 25 % sticky action panel
 *  • Tabs: Overview · Allocation · Transactions · Documents · History (lazy-loaded)
 *  • Actions always visible — no dropdowns, no modals
 *  • Keyboard-accessible accordion; visible focus states; ARIA compliant
 *  • Responsive: action panel moves below tabs on mobile
 */

import { useLocation } from "react-router-dom";
import { AuthContext } from "@/context/AuthContext";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import {
    memo,
    useCallback,
    useContext,
    useEffect,
    useRef,
    useMemo,
    useState,
} from "react";
import {
    BookCheck,
    Calendar,
    CalendarX,
    ChevronDown,
    CloudDownload,
    FileSpreadsheet,
    FileText,
    Inbox,
    MapPin,
    Network,
    Pencil,
    RefreshCw,
    ScrollText,
    ShieldCheck,
    Target,
    Trash2,
} from "lucide-react";
import { toast } from "sonner";
import { useQueryClient } from "@tanstack/react-query";

import api from "../../../api/axios";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { openPdfPreview } from "../../../utils/pdfPreview";
import { openDocument, openAuthedFile } from "../../../utils/documentDownload";
import { saveFilterState } from "../../../utils/filterPersistence";
import { selectLedgerDisplayRows } from "@/utils/ledgerDisplayRows";
import LedgerTab from "./LedgerTab";
import PlanningEditor from "@/components/planning/PlanningEditor";
import LicenseOverviewContent from "@/pages/license-overview/LicenseOverviewContent";
import BoesTab from "@/pages/license-overview/BoesTab";
import AllotmentsTab from "@/pages/license-overview/AllotmentsTab";
import InvoiceLedgerTab from "@/pages/license-overview/InvoiceLedgerTab";
import ReplanStatus from "@/pages/license-overview/ReplanStatus";
import LicenseLedgerDetail from "@/pages/LicenseLedgerDetail";
import { LEDGER_ROLES } from "@/routes/authorizationRoles";
import IndividualItemCifSwitch from "@/components/IndividualItemCifSwitch";
import { autoPlanLicense } from "@/services/api/planningRuleApi";
import { licenseOverviewKeys } from "@/pages/license-overview/useLicenseOverviewSummary";
import { licenseBalanceKeys } from "@/pages/license-balance/useLicenseBalanceLedger";

// ─────────────────────────────────────────────────────────────────────────────
// Types
// ─────────────────────────────────────────────────────────────────────────────

interface LicenseListItem {
    id: number;
    license_number: string;
    license_date: string | null;
    license_expiry_date: string | null;
    ledger_date: string | null;
    port_name: string | null;
    exporter_name: string | null;
    exporter_iec: string | null;
    get_norm_class: string | null;
    get_balance_cif: string | number | null;
    individual_item_cif_override?: boolean | null;
    latest_transfer: string | null;
    purchase_status_label: string | null;
    purchase_status_code: string | null;
    is_manually_planned: boolean;
    has_tl: boolean;
    has_copy: boolean;
    has_condition_sheet: boolean;
    [key: string]: unknown;
}

interface LicenseDetail {
    id: number;
    condition_sheet: string | null;
    import_license: ImportItem[];
    export_license: ExportItem[];
    license_documents: LicenseDoc[];
    [key: string]: unknown;
}

interface ImportItem {
    id: number;
    serial_number: number;
    hs_code_label?: string;
    description: string;
    unit: string;
    quantity: number;
    cif_fc?: number;
    cif_inr?: number;
    alloted_quantity?: number;
    balanced_quantity?: number;
    [key: string]: unknown;
}

interface ExportItem {
    id: number;
    description: string;
    cif_fc?: number;
    fob_inr?: number;
    norm_class_label?: string;
    [key: string]: unknown;
}

interface LicenseDoc {
    id: number;
    type: string;
    file?: string;
    [key: string]: unknown;
}

interface LedgerTransaction {
    date: string | null;
    type: string;
    particular: string;
    invoice_number: string;
    cif_usd: number;
    debit_cif: number;
    credit_cif: number;
    rate: number;
    amount: number;
    debit_amount: number;
    credit_amount: number;
    balance: number;
    profit_loss: number;
    company_name?: string;
    trade_id?: number;
    items?: string;
    sion_norms?: string;
    qty?: number;
}

interface LedgerData {
    license_id: number;
    license_type: string;
    license_number: string;
    license_date: string | null;
    expiry_date: string | null;
    exporter: string;
    port: string;
    total_value: number;
    // Canonical API field (Phase 4C+)
    license_running_balance: number;
    // Deprecated fields (backward compat only)
    available_balance?: number;
    db_balance?: number;
    /** COMPLETE financial record — every total/balance derives from this. */
    transactions: LedgerTransaction[];
    /** PRESENTATION ONLY — see `@/utils/ledgerDisplayRows`. */
    display_transactions?: LedgerTransaction[];
    /** PRESENTATION ONLY — see `@/utils/ledgerDisplayRows`. */
    opening_display?: LedgerTransaction | null;
}

interface Transfer {
    transfer_initiation_date: string | null;
    transfer_acceptance_date: string | null;
    from_iec: string | null;
    from_name: string | null;
    to_iec: string | null;
    to_name: string | null;
    transfer_status: string | null;
}

interface OwnershipData {
    license_number: string;
    last_ownership_fetch: string | null;
    file_transfer_status: string | null;
    current_owner: { iec: string; name: string; address: string | null } | null;
    transfers: Transfer[];
}

export interface LicensesTableProps {
    loading: boolean;
    data: LicenseListItem[];
    canWrite: boolean;
    entityName: string;
    filterParams: Record<string, unknown>;
    currentPage: number;
    pageSize: number;
    navigate: (path: string) => void;
    onDelete: (item: LicenseListItem) => void;
    fetchingOwnershipIds: Set<number>;
    onFetchOwnership: (item: LicenseListItem) => void;
    invalidateList: () => void;
    onDGFTComplete?: (licenseId: number) => void;
}

// ─────────────────────────────────────────────────────────────────────────────
// Pure helpers
// ─────────────────────────────────────────────────────────────────────────────


function parseIndianDate(s: string | null | undefined): Date | null {
    if (!s) return null;
    const p = s.split("-");
    if (p.length !== 3) return null;
    return new Date(Number(p[2]), Number(p[1]) - 1, Number(p[0]));
}

function formatIndianDate(s: string | null | undefined): string {
    if (!s) return "—";
    const d = parseIndianDate(s);
    if (!d) return s;
    return d.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}

/** Derive a display status from expiry + balance */
function deriveStatus(item: LicenseListItem): {
    label: string;
    dot: string;
    badge: string;
} {
    const isExpired = !!(
        item.license_expiry_date &&
        parseIndianDate(item.license_expiry_date)! < new Date()
    );
    const balance = Number(item.get_balance_cif ?? 0);

    if (isExpired) {
        return {
            label: "Expired",
            dot: "bg-destructive",
            badge: "bg-destructive/10 text-destructive ring-1 ring-destructive/20",
        };
    }
    if (balance <= 0) {
        return {
            label: "Exhausted",
            dot: "bg-muted-foreground/60",
            badge: "bg-muted text-muted-foreground ring-1 ring-border",
        };
    }
    if (item.is_manually_planned) {
        return {
            label: "Planned",
            dot: "bg-success/100",
            badge: "bg-success/10 text-success ring-1 ring-success/30",
        };
    }
    return {
        label: "Active",
        dot: "bg-success/100",
        badge: "bg-success/10 text-success ring-1 ring-success/30",
    };
}

function borderAccentCls(item: LicenseListItem): string {
    const isExpired = !!(
        item.license_expiry_date &&
        parseIndianDate(item.license_expiry_date)! < new Date()
    );
    if (isExpired) return "border-l-destructive";
    if (item.is_manually_planned) return "border-l-success";
    return "border-l-primary";
}

// ─────────────────────────────────────────────────────────────────────────────
// Action Panel
// ─────────────────────────────────────────────────────────────────────────────

interface ActionPanelProps {
    item: LicenseListItem;
    canWrite: boolean;
    isFetchingDGFT: boolean;
    onEdit: () => void;
    onDownloadPdf: () => void;
    onDownloadExcel: () => void;
    onAutoPlan: () => void;
    isPlanning: boolean;
    onFetchDGFT: () => void;
    onDelete: () => void;
}

function ActionPanel({
    item,
    canWrite,
    isFetchingDGFT,
    onEdit,
    onDownloadPdf,
    onDownloadExcel,
    onAutoPlan,
    isPlanning,
    onFetchDGFT,
    onDelete,
}: ActionPanelProps) {
    return (
        <aside
            aria-label={`Actions for license ${item.license_number}`}
            className="w-full shrink-0 border-t border-border/50 bg-muted/20 px-4 py-4 lg:w-60 lg:border-l lg:border-t-0"
        >
            {/* Actions */}
            <div className="flex flex-col gap-0.5">
                {canWrite && <ActionRow icon={isPlanning ? RefreshCw : Target} label={isPlanning ? "Planning…" : "Auto Plan"} onClick={onAutoPlan} disabled={isPlanning} spinning={isPlanning} />}
                <ActionRow icon={FileText} label="Balance PDF" onClick={onDownloadPdf} />
                <ActionRow icon={FileSpreadsheet} label="Balance Excel" onClick={onDownloadExcel} />

                {canWrite && (
                    <>
                        <Separator className="my-2" />
                        <ActionRow
                            icon={isFetchingDGFT ? RefreshCw : CloudDownload}
                            label={isFetchingDGFT ? "Fetching…" : "Fetch from DGFT"}
                            onClick={onFetchDGFT}
                            disabled={isFetchingDGFT}
                            spinning={isFetchingDGFT}
                        />
                    </>
                )}

                {canWrite && (
                    <>
                        <Separator className="my-2" />
                        <button
                            type="button"
                            onClick={onDelete}
                            className="flex w-full cursor-pointer items-center gap-2.5 rounded-lg border border-destructive/30 px-3 py-2 text-sm font-medium text-destructive transition-colors hover:bg-destructive/5"
                        >
                            <Trash2 className="size-4 shrink-0" aria-hidden="true" />
                            Delete
                        </button>
                    </>
                )}
            </div>

            {/* Edit button */}
            {canWrite && (
                <div className="mt-3">
                    <Button variant="outline" size="sm" onClick={onEdit} className="w-full gap-1.5">
                        <Pencil className="size-3.5" aria-hidden="true" />
                        Edit
                    </Button>
                </div>
            )}
        </aside>
    );
}

function ActionRow({
    icon: Icon,
    label,
    onClick,
    disabled = false,
    spinning = false,
}: {
    icon: React.ElementType;
    label: string;
    onClick: () => void;
    disabled?: boolean;
    spinning?: boolean;
}) {
    return (
        <button
            type="button"
            onClick={onClick}
            disabled={disabled}
            className="flex w-full cursor-pointer items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium text-foreground/80 transition-colors hover:bg-accent hover:text-foreground disabled:cursor-not-allowed disabled:opacity-50"
        >
            <Icon className={cn("size-4 shrink-0", spinning && "animate-spin")} aria-hidden="true" />
            {label}
        </button>
    );
}

// ─────────────────────────────────────────────────────────────────────────────
// Tab content components (all lazy)
// ─────────────────────────────────────────────────────────────────────────────

function OverviewField({ label, value, wide = false }: { label: string; value: string; wide?: boolean }) {
    return (
        <div className={wide ? "sm:col-span-3" : ""}>
            <dt className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                {label}
            </dt>
            <dd className="mt-0.5 text-sm font-medium text-foreground" title={value}>
                {value}
            </dd>
        </div>
    );
}

function OverviewTab({ item, detail }: { item: LicenseListItem; detail: LicenseDetail | null }) {
    const [notesExpanded, setNotesExpanded] = useState(false);
    const notes = detail?.condition_sheet;
    const NOTES_PREVIEW_LINES = 5;

    // Trim the preview to first N lines
    const notesLines = notes ? notes.split("\n") : [];
    const isLong = notesLines.length > NOTES_PREVIEW_LINES;
    const previewText = isLong && !notesExpanded
        ? notesLines.slice(0, NOTES_PREVIEW_LINES).join("\n")
        : notes;

    return (
        <div className="space-y-5 px-1 py-4">
            {/* ── Row 1: License identity ──────────────────────── */}
            <dl className="grid grid-cols-2 gap-x-8 gap-y-4 sm:grid-cols-3">
                <OverviewField label="Port"       value={item.port_name || "—"} />
                <OverviewField label="Scheme"     value={item.purchase_status_label || "—"} />
                <OverviewField label="Norm Class" value={item.get_norm_class || "—"} />
            </dl>

            {/* ── Row 2: Dates ─────────────────────────────────── */}
            <div className="border-t border-border/40 pt-4">
                <dl className="grid grid-cols-2 gap-x-8 gap-y-4 sm:grid-cols-3">
                    <OverviewField label="Created On"   value={formatIndianDate(item.license_date)} />
                    <OverviewField label="Valid Until"  value={formatIndianDate(item.license_expiry_date)} />
                    <OverviewField label="Ledger Date"  value={formatIndianDate(item.ledger_date)} />
                </dl>
            </div>

            {/* ── Row 3: Party / ownership ─────────────────────── */}
            <div className="border-t border-border/40 pt-4">
                <dl className="grid grid-cols-1 gap-x-8 gap-y-4 sm:grid-cols-3">
                    <OverviewField label="Exporter" value={item.exporter_name || "—"} />
                    <OverviewField label="IEC"      value={item.exporter_iec || "—"} />
                    {/* Transfer status spans full width — can be very long */}
                    <OverviewField
                        label="Transfer Status"
                        value={item.latest_transfer || "—"}
                        wide
                    />
                </dl>
            </div>

            {/* ── Condition Sheet / Notes ───────────────────────── */}
            <div className="border-t border-border/40 pt-4">
                <div className="mb-2.5 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                    <ScrollText className="size-3.5" aria-hidden="true" />
                    Condition Sheet / Notes
                </div>

                {detail === null ? (
                    <div className="space-y-1.5">
                        <Skeleton className="h-3 w-3/4" />
                        <Skeleton className="h-3 w-1/2" />
                        <Skeleton className="h-3 w-2/3" />
                    </div>
                ) : notes ? (
                    <div className="overflow-hidden rounded-lg border border-border/50 bg-muted/30">
                        <pre className="whitespace-pre-wrap px-4 py-3 font-sans text-xs leading-relaxed text-foreground/80">
                            {previewText}
                            {isLong && !notesExpanded && (
                                <span className="text-muted-foreground">…</span>
                            )}
                        </pre>
                        {isLong && (
                            <button
                                type="button"
                                onClick={() => setNotesExpanded((v) => !v)}
                                className="w-full border-t border-border/50 bg-muted/50 px-4 py-1.5 text-left text-xs font-medium text-primary hover:bg-muted transition-colors cursor-pointer"
                            >
                                {notesExpanded
                                    ? "Show less ↑"
                                    : `Show all ${notesLines.length} lines ↓`}
                            </button>
                        )}
                    </div>
                ) : (
                    <p className="text-sm text-muted-foreground italic">No condition sheet recorded.</p>
                )}
            </div>
        </div>
    );
}

function AllocationTab({ item: _item, detail, loading }: { item: LicenseListItem; detail: LicenseDetail | null; loading: boolean }) {
    if (loading) return <TabSkeleton />;
    const rows = detail?.import_license ?? [];

    if (rows.length === 0) {
        return (
            <EmptyTabState
                icon={ShieldCheck}
                title="No import items"
                description="This license has no import line items."
            />
        );
    }

    return (
        <Table label="Import items">
                <TableHeader className="uppercase tracking-wide">
                    <TableRow>
                        <TableHead className="pb-2 pr-4">Sl#</TableHead>
                        <TableHead className="pb-2 pr-4">HS Code</TableHead>
                        <TableHead className="pb-2 pr-4">Description</TableHead>
                        <TableHead numeric className="pb-2 pr-4">Qty</TableHead>
                        <TableHead numeric className="pb-2 pr-4">Allotted</TableHead>
                        <TableHead numeric className="pb-2">Balance</TableHead>
                    </TableRow>
                </TableHeader>
                <TableBody className="divide-y divide-border/40">
                    {rows.map((r) => {
                        const bal = (r.balanced_quantity ?? 0);
                        const balCls = bal > 0 ? "text-success font-semibold" : "text-muted-foreground";
                        return (
                            <TableRow key={r.id}>
                                <TableCell className="pr-4 font-mono text-xs text-muted-foreground">{r.serial_number}</TableCell>
                                <TableCell className="pr-4 font-mono text-xs">{r.hs_code_label || "—"}</TableCell>
                                <TableCell className="max-w-[200px] pr-4">
                                    <span className="line-clamp-2 text-xs leading-relaxed" title={r.description}>
                                        {r.description || "—"}
                                    </span>
                                </TableCell>
                                <TableCell numeric className="pr-4">{r.quantity?.toFixed(3) ?? "—"}</TableCell>
                                <TableCell numeric className="pr-4">{(r.alloted_quantity ?? 0).toFixed ? Number(r.alloted_quantity ?? 0).toFixed(3) : "—"}</TableCell>
                                <TableCell className={cn("py-2 text-right tabular-nums", balCls)}>{Number(bal).toFixed(3)}</TableCell>
                            </TableRow>
                        );
                    })}
                </TableBody>
            </Table>
    );
}

function TransactionsTab({
    item: _item,
    ledger,
    loading,
}: {
    item: LicenseListItem;
    ledger: LedgerData | null;
    loading: boolean;
}) {
    if (loading) return <TabSkeleton />;
    if (!ledger) return <TabSkeleton />;

    // THE DISPLAY RULE lives in `selectLedgerDisplayRows` — never re-expressed
    // here. `txns` is PURCHASE + SALE only; `openingRow` is the starting state,
    // present only when this licence has no purchase.
    const { rows: txns, openingRow } = selectLedgerDisplayRows<LedgerTransaction>(ledger);

    if (txns.length === 0 && !openingRow) {
        return (
            <EmptyTabState
                icon={ScrollText}
                title="No transactions"
                description="No ledger entries found for this license."
            />
        );
    }

    // The opening row leads the table as the starting state, visually set apart
    // from the ordinary transaction rows below it.
    const displayRows: { txn: LedgerTransaction; isOpening: boolean }[] = [
        ...(openingRow ? [{ txn: openingRow, isOpening: true }] : []),
        ...txns.map((txn) => ({ txn, isOpening: false })),
    ];

    function typeBadge(type: string) {
        const t = (type || "").toUpperCase();
        if (t === "OPENING") return "bg-info/10 text-info ring-1 ring-info/30";
        if (t.includes("PURCHASE") || t.includes("COMMISSION")) return "bg-warning/10 text-warning ring-1 ring-warning/30";
        if (t === "SALE") return "bg-success/10 text-success ring-1 ring-success/30";
        return "bg-muted text-muted-foreground ring-1 ring-border";
    }

    const fmtNum = (v: number | undefined | null, dp = 2) => {
        if (!v && v !== 0) return "—";
        return Number(v).toLocaleString("en-US", { minimumFractionDigits: dp, maximumFractionDigits: dp });
    };

    return (
        <div className="py-3">
            {/* Summary bar */}
            <div className="mb-3 flex flex-wrap gap-4 rounded-lg bg-muted/30 px-4 py-2.5 text-sm">
                <div>
                    <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">Total Value</span>
                    <div className="font-semibold tabular-nums">${fmtNum(ledger.total_value)}</div>
                </div>
                <div>
                    <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">License Balance</span>
                    <div className="font-semibold tabular-nums text-primary">${fmtNum(ledger.license_running_balance ?? ledger.available_balance ?? 0)}</div>
                </div>
                <div>
                    <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">Transactions</span>
                    <div className="font-semibold tabular-nums">{displayRows.length}</div>
                </div>
            </div>

            {/* Ledger table */}
            <Table label="Transactions">
                    <TableHeader className="uppercase tracking-wide">
                        <TableRow>
                            <TableHead>Date</TableHead>
                            <TableHead>Type</TableHead>
                            <TableHead>Particular</TableHead>
                            <TableHead>Reference</TableHead>
                            <TableHead numeric>Debit (CIF $)</TableHead>
                            <TableHead numeric>Credit (CIF $)</TableHead>
                            <TableHead numeric>Balance (CIF $)</TableHead>
                            <TableHead numeric className="hidden lg:table-cell">P/L (&#8377;)</TableHead>
                        </TableRow>
                    </TableHeader>
                    <TableBody className="divide-y divide-border/40">
                        {displayRows.map(({ txn, isOpening }, idx) => {
                            const isDebit = txn.debit_cif > 0;
                            const isCredit = txn.credit_cif > 0;
                            return (
                                <TableRow
                                    key={`${txn.trade_id ?? idx}`}
                                    className={cn(
                                        "transition-colors hover:bg-muted/20",
                                        isOpening && "bg-muted/40 font-medium",
                                    )}
                                >
                                    <TableCell className="whitespace-nowrap text-xs text-muted-foreground">
                                        {txn.date ? String(txn.date) : "—"}
                                    </TableCell>
                                    <TableCell>
                                        <span className={cn("rounded-full px-2 py-0.5 text-xs font-semibold", typeBadge(txn.type))}>
                                            {txn.type}
                                        </span>
                                    </TableCell>
                                    <TableCell className="max-w-[200px]">
                                        <div className="truncate text-xs" title={txn.particular}>{txn.particular || "—"}</div>
                                        {txn.items && <div className="truncate text-xs text-muted-foreground" title={txn.items}>{txn.items}</div>}
                                    </TableCell>
                                    <TableCell className="whitespace-nowrap font-mono text-xs text-muted-foreground">
                                        {txn.invoice_number || "—"}
                                    </TableCell>
                                    <TableCell numeric className="text-xs">
                                        {isDebit ? <span className="font-medium text-warning">{fmtNum(txn.debit_cif)}</span> : <span className="text-muted-foreground/40">—</span>}
                                    </TableCell>
                                    <TableCell numeric className="text-xs">
                                        {isCredit ? <span className="font-medium text-success">{fmtNum(txn.credit_cif)}</span> : <span className="text-muted-foreground/40">—</span>}
                                    </TableCell>
                                    <TableCell numeric className="text-xs font-semibold text-foreground">
                                        {fmtNum(txn.balance)}
                                    </TableCell>
                                    <TableCell numeric className="hidden text-xs lg:table-cell">
                                        {txn.profit_loss !== 0 ? (
                                            <span className={txn.profit_loss > 0 ? "text-success" : "text-destructive"}>
                                                {txn.profit_loss > 0 ? "+" : ""}{fmtNum(txn.profit_loss, 0)}
                                            </span>
                                        ) : <span className="text-muted-foreground/40">—</span>}
                                    </TableCell>
                                </TableRow>
                            );
                        })}
                    </TableBody>
                </Table>
        </div>
    );
}

function DocumentsTab({ item: _item, detail, loading }: { item: LicenseListItem; detail: LicenseDetail | null; loading: boolean }) {
    if (loading) return <TabSkeleton />;

    const docs = detail?.license_documents ?? [];

    const typeBadgeCls = (type: string) => {
        const t = (type || "").toUpperCase();
        if (t === "LICENSE COPY") return "bg-info/10 text-info ring-1 ring-info/30";
        if (t === "TRANSFER LETTER") return "bg-violet-50 text-violet-700 ring-1 ring-violet-200";
        return "bg-muted text-muted-foreground ring-1 ring-border";
    };

    const getFileName = (file: string | undefined) => {
        if (!file) return "document";
        try {
            return decodeURIComponent(String(file).split("?")[0].split("/").pop() || "document");
        } catch {
            return "document";
        }
    };

    if (docs.length === 0) {
        return (
            <EmptyTabState
                icon={FileText}
                title="No documents"
                description="No documents have been uploaded for this license."
            />
        );
    }

    return (
        <div className="py-3">
            <Table label="Documents">
                    <TableHeader className="uppercase tracking-wide">
                        <TableRow>
                            <TableHead>Type</TableHead>
                            <TableHead>File Name</TableHead>
                            <TableHead numeric>Actions</TableHead>
                        </TableRow>
                    </TableHeader>
                    <TableBody className="divide-y divide-border/40">
                        {docs.map((doc) => {
                            const fileName = getFileName(doc.file as string | undefined);
                            return (
                                <TableRow key={doc.id}>
                                    <TableCell className="py-3">
                                        <span className={cn("rounded-full px-2.5 py-0.5 text-xs font-semibold", typeBadgeCls(doc.type as string))}>
                                            {doc.type as string || "OTHER"}
                                        </span>
                                    </TableCell>
                                    <TableCell className="max-w-[300px] py-3">
                                        <div className="flex items-center gap-2">
                                            <FileText className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                                            <span className="truncate text-xs text-foreground" title={fileName}>{fileName}</span>
                                        </div>
                                    </TableCell>
                                    <TableCell numeric className="py-3">
                                        {doc.file && (
                                            <button
                                                type="button"
                                                onClick={() => openDocument(doc.file as string)}
                                                className="text-xs font-medium text-primary hover:underline focus-visible:underline focus-visible:outline-none"
                                            >
                                                View
                                            </button>
                                        )}
                                    </TableCell>
                                </TableRow>
                            );
                        })}
                    </TableBody>
                </Table>
        </div>
    );
}

function HistoryTab({
    item: _item,
    ownershipData,
    loading,
}: {
    item: LicenseListItem;
    ownershipData: OwnershipData | null;
    loading: boolean;
}) {
    if (loading) return <TabSkeleton />;

    if (!ownershipData) {
        return (
            <EmptyTabState
                icon={Network}
                title="No ownership data"
                description="Click 'Fetch from DGFT' in the action panel to load ownership history."
            />
        );
    }

    const transfers = ownershipData.transfers ?? [];

    function statusConfig(status: string | null) {
        const s = (status || "").toUpperCase();
        if (s.includes("COMPLETE") || s.includes("TRANSFER")) return { dot: "bg-success/100", badge: "bg-success/10 text-success" };
        if (s.includes("PENDING") || s.includes("PROCESSING") || s.includes("INITIAT")) return { dot: "bg-warning", badge: "bg-warning/10 text-warning" };
        if (s.includes("REJECT") || s.includes("CANCEL")) return { dot: "bg-destructive", badge: "bg-destructive/10 text-destructive" };
        return { dot: "bg-muted-foreground/40", badge: "bg-muted text-muted-foreground" };
    }

    return (
        <div className="py-3">
            {/* Current owner card */}
            {ownershipData.current_owner && (
                <div className="mb-4 rounded-lg border border-border/50 bg-card px-4 py-3">
                    <div className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">Current Owner</div>
                    <div className="mt-1 font-semibold text-foreground">{ownershipData.current_owner.name}</div>
                    <div className="text-xs text-muted-foreground">IEC: {ownershipData.current_owner.iec}</div>
                    {ownershipData.current_owner.address && (
                        <div className="mt-0.5 text-xs text-muted-foreground">{ownershipData.current_owner.address}</div>
                    )}
                    {ownershipData.last_ownership_fetch && (
                        <div className="mt-2 text-xs text-muted-foreground">
                            Last synced: {new Date(ownershipData.last_ownership_fetch).toLocaleString("en-IN")}
                        </div>
                    )}
                </div>
            )}

            {/* File transfer status */}
            {ownershipData.file_transfer_status && (
                <div className="mb-4 rounded-lg border border-border/50 bg-muted/30 px-4 py-2.5">
                    <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">File Transfer Status: </span>
                    <span className="text-sm font-medium text-foreground">{ownershipData.file_transfer_status}</span>
                </div>
            )}

            {/* Vertical timeline of transfers */}
            {transfers.length === 0 ? (
                <EmptyTabState
                    icon={Network}
                    title="No transfer history"
                    description="No ownership transfers recorded for this license."
                />
            ) : (
                <div className="relative pl-6">
                    {/* Vertical line */}
                    <div className="absolute bottom-0 left-2 top-0 w-px bg-border" aria-hidden="true" />

                    {transfers.map((t, idx) => {
                        const sc = statusConfig(t.transfer_status);
                        const date = t.transfer_acceptance_date || t.transfer_initiation_date;
                        const formattedDate = date
                            ? new Date(date).toLocaleDateString("en-IN", {
                                day: "numeric", month: "short", year: "numeric",
                            })
                            : null;

                        return (
                            <div key={idx} className="relative mb-5 last:mb-0">
                                {/* Dot */}
                                <div className={cn("absolute -left-[22px] top-1.5 size-3 rounded-full ring-2 ring-background", sc.dot)} aria-hidden="true" />

                                <div className="rounded-lg border border-border/50 bg-card px-4 py-3">
                                    {/* Header */}
                                    <div className="flex flex-wrap items-center justify-between gap-2">
                                        <span className={cn("rounded-full px-2.5 py-0.5 text-xs font-semibold", sc.badge)}>
                                            {t.transfer_status || "Unknown"}
                                        </span>
                                        {formattedDate && (
                                            <span className="text-xs text-muted-foreground">{formattedDate}</span>
                                        )}
                                    </div>

                                    {/* From ↔ To */}
                                    <div className="mt-2 flex flex-wrap items-center gap-2 text-sm">
                                        <div>
                                            <div className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">From</div>
                                            <div className="font-medium text-foreground">{t.from_name || "—"}</div>
                                            {t.from_iec && <div className="text-xs text-muted-foreground">IEC: {t.from_iec}</div>}
                                        </div>
                                        <Network className="mx-2 size-4 shrink-0 text-muted-foreground/50" aria-hidden="true" />
                                        <div>
                                            <div className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">To</div>
                                            <div className="font-medium text-foreground">{t.to_name || "—"}</div>
                                            {t.to_iec && <div className="text-xs text-muted-foreground">IEC: {t.to_iec}</div>}
                                        </div>
                                    </div>

                                    {/* Dates */}
                                    {t.transfer_initiation_date && (
                                        <div className="mt-1.5 text-xs text-muted-foreground">
                                            Initiated: {new Date(t.transfer_initiation_date).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" })}
                                        </div>
                                    )}
                                </div>
                            </div>
                        );
                    })}
                </div>
            )}
        </div>
    );
}

// ─────────────────────────────────────────────────────────────────────────────
// Shared UI sub-components
// ─────────────────────────────────────────────────────────────────────────────

function TabSkeleton() {
    return (
        <div className="space-y-3 py-4">
            {[1, 2, 3].map((i) => (
                <div key={i} className="flex gap-3">
                    <Skeleton className="h-4 w-1/4" />
                    <Skeleton className="h-4 w-1/3" />
                    <Skeleton className="h-4 w-1/4" />
                </div>
            ))}
        </div>
    );
}

function EmptyTabState({
    icon: Icon,
    title,
    description,
}: {
    icon: React.ElementType;
    title: string;
    description: string;
}) {
    return (
        <div className="flex flex-col items-center py-10 text-center">
            <div className="mb-3 flex size-10 items-center justify-center rounded-full bg-muted">
                <Icon className="size-5 text-muted-foreground/60" aria-hidden="true" />
            </div>
            <div className="text-sm font-medium text-muted-foreground">{title}</div>
            <div className="mt-1 text-xs text-muted-foreground/70">{description}</div>
        </div>
    );
}

// ─────────────────────────────────────────────────────────────────────────────
// Single license accordion row
// ─────────────────────────────────────────────────────────────────────────────

type TabId =
    | "overview"
    | "boes-allotments"
    | "items"
    | "invoice-ledger"
    | "ledger"
    | "plan"
    | "transactions"
    | "documents"
    | "history";

interface LicenseRowProps {
    item: LicenseListItem;
    expanded: boolean;
    onToggle: () => void;
    canWrite: boolean;
    entityName: string;
    filterParams: Record<string, unknown>;
    currentPage: number;
    pageSize: number;
    navigate: (path: string) => void;
    onDelete: (item: LicenseListItem) => void;
    isFetchingDGFT: boolean;
    onFetchDGFT: (item: LicenseListItem) => void;
    onDGFTComplete?: (licenseId: number) => void;
    initialTab?: TabId;
    ledgerCompany?: string;
}

const LicenseRow = memo(function LicenseRow({
    item,
    expanded,
    onToggle,
    canWrite,
    entityName,
    filterParams,
    currentPage,
    pageSize,
    navigate,
    onDelete,
    isFetchingDGFT,
    onFetchDGFT,
    onDGFTComplete,
    initialTab = "overview",
    ledgerCompany,
}: LicenseRowProps) {
    const queryClient = useQueryClient();
    const prevFetchingDGFT = useRef(isFetchingDGFT);
    const [activeTab, setActiveTab] = useState<TabId>(initialTab);
    const [visited, setVisited] = useState<Set<TabId>>(new Set([initialTab]));
    const { hasAnyRole } = useContext(AuthContext);
    const [detail] = useState<LicenseDetail | null>(null);
    const [detailLoading] = useState(false);
    const [ownershipData, setOwnershipData] = useState<OwnershipData | null>(null);
    const [ownershipLoading, setOwnershipLoading] = useState(false);
    const [isPlanning, setIsPlanning] = useState(false);

    // Dynamic tabs — computed once detail and ledger are known.
    // Rules:
    //   Ledger   — always shown once expanded (shows empty state if no import items)
    //   Balance  — always shown
    //   Plan     — only for canWrite users
    //   Transactions — only when ledger is loaded AND has transactions
    //               (ledger is fetched eagerly on expand so this resolves quickly)
    //   Documents — only when documents exist
    //   History  — always shown
    const visibleTabs = useMemo<{ id: TabId; label: string }[]>(() => {
        const tabs: { id: TabId; label: string }[] = [];
        tabs.push({ id: "overview", label: "Overview" });
        tabs.push({ id: "boes-allotments", label: "BOEs & Allotments" });
        if (canWrite) tabs.push({ id: "plan", label: "Planning" });
        tabs.push({ id: "items", label: "Items" });
        tabs.push({ id: "invoice-ledger", label: "Invoice Ledger" });
        if (hasAnyRole(LEDGER_ROLES)) tabs.push({ id: "ledger", label: "Ledger" });
        // Documents — only when documents actually exist
        if (detail?.license_documents && detail.license_documents.length > 0) {
            tabs.push({ id: "documents", label: "Documents" });
        }
        tabs.push({ id: "history", label: "History" });
        return tabs;
    }, [detail, canWrite, hasAnyRole]);

    const isExpired = !!(
        item.license_expiry_date && parseIndianDate(item.license_expiry_date)! < new Date()
    );
    const status = deriveStatus(item);

    // Fetch detail AND ledger eagerly when first expanded.
    // Fetching both in the same effect ensures:
    //   1. The Ledger tab content renders as soon as the accordion opens.
    //   2. The Transactions tab gate (ledger.transactions.length > 0) resolves
    //      quickly (~1 s) so the tab appears without any user interaction needed.
    //   Previously the ledger was only fetched when the user clicked "Transactions",
    //   which created a chicken-and-egg: the tab never appeared because the gate
    //   required data that was never fetched.
    const handleTabChange = useCallback((tab: string) => {
        const t = tab as TabId;
        setActiveTab(t);
        setVisited((prev) => new Set([...prev, t]));
        // Lazy-fetch ownership on first visit to history tab
        if (t === "history" && !ownershipData && !ownershipLoading) {
            setOwnershipLoading(true);
            api.get(`license-actions/${item.id}/ownership-data/`)
                .then(({ data }) => setOwnershipData(data))
                .catch(() => toast.error("Failed to load ownership data"))
                .finally(() => setOwnershipLoading(false));
        }
    }, [item.id, ownershipData, ownershipLoading]);

    // Keep activeTab in sync when visibleTabs change (e.g. detail loads, removing a tab)
    useEffect(() => {
        if (!visibleTabs.find((t) => t.id === activeTab)) {
            setActiveTab(visibleTabs[0]?.id ?? "overview");
        }
    }, [visibleTabs, activeTab]);

    // Clear ownership cache when DGFT fetch completes so History tab reflects new data
    useEffect(() => {
        if (prevFetchingDGFT.current && !isFetchingDGFT && ownershipData) {
            setOwnershipData(null);
            onDGFTComplete?.(item.id);
        }
        prevFetchingDGFT.current = isFetchingDGFT;
    }, [isFetchingDGFT, ownershipData, item.id, onDGFTComplete]);

    const handleOpenMergedPdf = useCallback(async (e: React.MouseEvent) => {
        e.stopPropagation(); // prevent accordion toggle
        if (!item.has_tl && !item.has_copy) return;
        try {
            const r = await api.get(`licenses/${item.id}/merged-documents/`, {
                responseType: "blob",
                headers: { Authorization: `Bearer ${localStorage.getItem("access")}` },
            });
            openPdfPreview(r.data as Blob, `${item.license_number || item.id}-documents.pdf`);
        } catch (err: unknown) {
            const status = (err as { response?: { status?: number } })?.response?.status;
            if (status === 404) {
                toast.warning("Document files are not available on this server.");
            } else {
                toast.error("Failed to load license documents");
            }
        }
    }, [item.id, item.license_number, item.has_tl, item.has_copy]);

    const navigateToEdit = useCallback(() => {
        saveFilterState(entityName, {
            filters: filterParams,
            pagination: { currentPage, pageSize },
            search: "",
        });
        navigate(`/licenses/${item.id}/edit`);
    }, [entityName, filterParams, currentPage, pageSize, navigate, item.id]);

    const handleAutoPlan = useCallback(async () => {
        if (isPlanning) return;
        setIsPlanning(true);
        try {
            const result = await autoPlanLicense(item.id);
            const id = String(item.id);
            await Promise.all([
                queryClient.invalidateQueries({ queryKey: licenseOverviewKeys.summary(id) }),
                queryClient.invalidateQueries({ queryKey: licenseOverviewKeys.items(id) }),
                queryClient.invalidateQueries({ queryKey: licenseOverviewKeys.planning(id) }),
                queryClient.invalidateQueries({ queryKey: licenseBalanceKeys.ledger(id) }),
                queryClient.invalidateQueries({ queryKey: ["entity-list", "licenses"] }),
            ]);
            toast.success(result.message || "Licence planning has completed.");
        } catch {
            toast.error("Failed to auto-plan licence.");
        } finally {
            setIsPlanning(false);
        }
    }, [isPlanning, item.id, queryClient]);

    // Both handlers below use the shared `openAuthedFile`/`openPdfPreview`
    // helpers (axios instance already attaches the auth header on every
    // request — no need to set it manually) — same pattern
    // `LicenseOverviewPage.tsx` uses for its own PDF/Excel buttons, replacing
    // the previous bespoke blob+anchor-download code for Excel.
    const handleDownloadPdf = useCallback(async () => {
        try {
            const r = await api.get(`licenses/${item.id}/balance-pdf/`, { responseType: "blob" });
            openPdfPreview(r.data as Blob, `${item.license_number || item.id}-balance.pdf`);
        } catch (err: unknown) {
            toast.error((err as { response?: { data?: { error?: string } } })?.response?.data?.error || "Failed to generate PDF");
        }
    }, [item.id, item.license_number]);

    const handleDownloadExcel = useCallback(async () => {
        try {
            toast.info("Generating Excel file...");
            await openAuthedFile(`licenses/${item.id}/balance-excel/`, `${item.license_number || item.id}-balance.xlsx`);
            toast.success("Excel file downloaded successfully!");
        } catch (err: unknown) {
            console.error("Excel download error:", err);
            let errorMsg = "Failed to download Excel file";

            if (err && typeof err === "object") {
                if ("response" in err && (err as any).response?.data?.error) {
                    errorMsg = (err as any).response.data.error;
                } else if ("message" in err) {
                    errorMsg = (err as any).message;
                }
            }

            toast.error(errorMsg);
        }
    }, [item.id, item.license_number]);

    return (
        <article
            aria-label={`License ${item.license_number || item.id}`}
            className={cn(
                "license-row overflow-hidden rounded-2xl border border-l-[3px] bg-card shadow-sm transition-shadow",
                expanded ? "shadow-md" : "hover:shadow-md",
                borderAccentCls(item)
            )}
        >
            {/* ── Collapsed / always-visible header ─────────────────── */}
            {/*
              The whole header is click-to-toggle for pointer users, but it is a plain div: it contains
              interactive controls (the PDF link and the chevron), and a role="button" parent would nest
              them. Keyboard and screen-reader users toggle through the chevron <button> below.
            */}
            <div
                onClick={onToggle}
                className="group w-full cursor-pointer text-left"
            >
                <div className="license-row__header flex flex-wrap items-center gap-x-4 gap-y-1.5 px-5 py-3.5">
                    {/* License number — primary visual anchor; click opens merged PDF */}
                    <button
                        type="button"
                        onClick={handleOpenMergedPdf}
                        onKeyDown={(e) => e.key === "Enter" && handleOpenMergedPdf(e as unknown as React.MouseEvent)}
                        aria-label={`View documents for license ${item.license_number}`}
                        className={cn(
                            "font-mono text-base font-bold tracking-tight",
                            "underline-offset-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:rounded",
                            (item.has_tl || item.has_copy)
                                ? "cursor-pointer text-primary hover:underline focus-visible:underline"
                                : "cursor-default text-foreground"
                        )}
                    >
                        {item.license_number || "—"}
                    </button>

                    {/* Dates row */}
                    <span className="license-row__metadata flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                        {item.license_date && (
                            <span className="flex items-center gap-1">
                                <Calendar className="size-3" aria-hidden="true" />
                                {item.license_date}
                            </span>
                        )}
                        {item.license_expiry_date && (
                            <span className={cn("flex items-center gap-1", isExpired && "text-destructive")}>
                                <CalendarX className="size-3" aria-hidden="true" />
                                Exp: {item.license_expiry_date}
                            </span>
                        )}
                        {item.ledger_date && (
                            <span className="flex items-center gap-1 font-medium text-success">
                                <BookCheck className="size-3" aria-hidden="true" />
                                Ledger: {item.ledger_date}
                            </span>
                        )}
                        {item.port_name && (
                            <span className="flex items-center gap-1">
                                <MapPin className="size-3" aria-hidden="true" />
                                {item.port_name}
                            </span>
                        )}
                    </span>

                    {/* Scheme label */}
                    {item.purchase_status_label && (
                        <span className="text-xs text-muted-foreground">{item.purchase_status_label}</span>
                    )}

                    <span className="license-row__summary">
                        <span className={cn("inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold", status.badge)}>
                            <span className={cn("size-1.5 rounded-full", status.dot)} aria-hidden="true" />
                            {status.label}
                        </span>
                        {!expanded && (
                            <span className="text-sm font-bold tabular-nums text-foreground">
                                Balance CIF <span className="ml-1">{Number(item.get_balance_cif || 0) < 0 ? "-" : ""}${Math.abs(Number(item.get_balance_cif || 0)).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</span>
                            </span>
                        )}
                        <button
                            type="button"
                            aria-expanded={expanded}
                            aria-controls={`license-content-${item.id}`}
                            aria-label={`${expanded ? "Collapse" : "Expand"} license ${item.license_number || item.id}`}
                            className="rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                        >
                            <ChevronDown
                                className={cn(
                                    "size-4 shrink-0 text-muted-foreground/60 transition-transform duration-200",
                                    expanded && "rotate-180"
                                )}
                                aria-hidden="true"
                            />
                        </button>
                    </span>
                </div>
            </div>

            {/* ── Expanded content ───────────────────────────────────── */}
            {expanded && (
                <div id={`license-content-${item.id}`}>
                    {/* Info strip */}
                    <div className="grid grid-cols-2 gap-4 border-y border-border/50 bg-muted/30 px-5 py-3 sm:grid-cols-4 lg:grid-cols-5">
                        <InfoField label="Norm Class" value={item.get_norm_class} mono />
                        <InfoField label="Exporter" value={item.exporter_name} />
                        <InfoField label="IEC" value={item.exporter_iec} mono />
                        <InfoField label="Transfer Status" value={item.latest_transfer} />
                        <div className="col-span-2 sm:col-span-4 lg:col-span-1">
                            <div className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                                Balance CIF
                            </div>
                            <div className="mt-0.5 text-lg font-bold tabular-nums leading-none text-foreground">
                                {Number(item.get_balance_cif || 0) < 0 ? "-" : ""}${Math.abs(Number(item.get_balance_cif || 0)).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                            </div>
                            <IndividualItemCifSwitch
                                licenseId={item.id}
                                override={item.individual_item_cif_override}
                                canWrite={canWrite}
                                className="mt-2 border-t border-border/50 pt-2"
                            />
                        </div>
                    </div>

                    {/* Main content + action panel */}
                    <div className="flex flex-col lg:flex-row">
                        {/* Left: Tabs (75%) */}
                        <div className="min-w-0 flex-1 px-5 pb-5">
                            <div>
                                <ReplanStatus licenseId={item.id} />
                                {/* Dynamic underline-style tab list */}
                                <div className="mb-4 border-b border-border/50">
                                    <div
                                        role="tablist"
                                        aria-label={`License ${item.license_number} sections`}
                                        className="-mb-px flex gap-0 overflow-x-auto"
                                    >
                                        {visibleTabs.map((tab) => (
                                            <button
                                                key={tab.id}
                                                role="tab"
                                                aria-selected={activeTab === tab.id}
                                                aria-controls={`tabpanel-${item.id}-${tab.id}`}
                                                type="button"
                                                onClick={() => handleTabChange(tab.id)}
                                                className={cn(
                                                    "shrink-0 border-b-2 px-4 py-2.5 text-sm font-medium transition-colors",
                                                    "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1",
                                                    activeTab === tab.id
                                                        ? "border-primary text-primary"
                                                        : "border-transparent text-muted-foreground hover:text-foreground"
                                                )}
                                            >
                                                {tab.label}
                                            </button>
                                        ))}
                                    </div>
                                </div>

                                {/* Tab panels — only render when visible tab */}
                                {visibleTabs.map((tab) => (
                                    <div
                                        key={tab.id}
                                        id={`tabpanel-${item.id}-${tab.id}`}
                                        role="tabpanel"
                                        aria-labelledby={`tab-${item.id}-${tab.id}`}
                                        hidden={activeTab !== tab.id}
                                        className="min-h-[180px]"
                                    >
                                        {visited.has(tab.id) && (
                                            <>
                                                {tab.id === "overview" && <LicenseOverviewContent licenseId={item.id} activeTab="overview" mode="embedded" />}
                                                {tab.id === "boes-allotments" && (
                                                    <div className="space-y-6">
                                                        <BoesTab licenseId={String(item.id)} isActive={activeTab === tab.id} />
                                                        <AllotmentsTab licenseId={String(item.id)} isActive={activeTab === tab.id} />
                                                    </div>
                                                )}
                                                {tab.id === "items" && <LicenseOverviewContent licenseId={item.id} activeTab="items" mode="embedded" />}
                                                {tab.id === "invoice-ledger" && <InvoiceLedgerTab licenseId={String(item.id)} isActive={activeTab === tab.id} />}
                                                {tab.id === "ledger" && activeTab === tab.id && (
                                                    <LicenseLedgerDetail licenseId={String(item.id)} itemId={ledgerCompany} onClose={() => handleTabChange("overview")} />
                                                )}
                                                {tab.id === "plan" && (
                                                    <LicenseOverviewContent licenseId={item.id} activeTab="planning" mode="embedded" />
                                                )}
                                                {tab.id === "documents" && (
                                                    <DocumentsTab item={item} detail={detail} loading={detailLoading} />
                                                )}
                                                {tab.id === "history" && (
                                                    <HistoryTab item={item} ownershipData={ownershipData} loading={ownershipLoading} />
                                                )}
                                            </>
                                        )}
                                    </div>
                                ))}
                            </div>
                        </div>

                        {/* Right: Action panel (25%) */}
                        <ActionPanel
                            item={item}
                            canWrite={canWrite}
                            isFetchingDGFT={isFetchingDGFT}
                            onEdit={navigateToEdit}
                            onDownloadPdf={handleDownloadPdf}
                            onDownloadExcel={handleDownloadExcel}
                            onAutoPlan={handleAutoPlan}
                            isPlanning={isPlanning}
                            onFetchDGFT={() => onFetchDGFT(item)}
                            onDelete={() => onDelete(item)}
                        />
                    </div>
                </div>
            )}
        </article>
    );
});

// ─────────────────────────────────────────────────────────────────────────────
// Info field (in the expanded strip)
// ─────────────────────────────────────────────────────────────────────────────

function InfoField({
    label,
    value,
    mono = false,
}: {
    label: string;
    value?: string | null;
    mono?: boolean;
}) {
    return (
        <div className="min-w-0">
            <div className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                {label}
            </div>
            <div
                className={cn(
                    "mt-0.5 truncate text-sm font-medium",
                    mono ? "font-mono text-foreground" : "text-foreground",
                    !value && "text-muted-foreground/50"
                )}
                title={value || ""}
            >
                {value || "—"}
            </div>
        </div>
    );
}

// ─────────────────────────────────────────────────────────────────────────────
// Skeleton loading state
// ─────────────────────────────────────────────────────────────────────────────

function LicenseSkeleton() {
    return (
        <div className="space-y-2">
            {[80, 65, 90, 70, 75].map((w, i) => (
                <div key={i} className="overflow-hidden rounded-2xl border border-border/60 bg-card p-4">
                    <div className="flex items-center gap-4">
                        <Skeleton className="h-5 rounded" style={{ width: `${w * 2}px` }} />
                        <Skeleton className="h-3.5 w-24 rounded" />
                        <Skeleton className="h-3.5 w-28 rounded" />
                        <Skeleton className="ml-auto h-5 w-16 rounded-full" />
                        <Skeleton className="h-4 w-20 rounded" />
                        <Skeleton className="h-4 w-4 rounded" />
                    </div>
                </div>
            ))}
        </div>
    );
}

// ─────────────────────────────────────────────────────────────────────────────
// Root: LicensesTable
// ─────────────────────────────────────────────────────────────────────────────

export default function LicensesTable({
    loading,
    data,
    canWrite,
    entityName,
    filterParams,
    currentPage,
    pageSize,
    navigate,
    onDelete,
    fetchingOwnershipIds,
    onFetchOwnership,
    onDGFTComplete,
}: LicensesTableProps) {
    // Only one accordion open at a time
    const [expandedId, setExpandedId] = useState<number | null>(null);
    // Deep link /licenses?id=<n>&tab=<t>: the list is filtered to that licence, so open it on the requested tab.
    const { search } = useLocation();
    const deep = useMemo(() => {
        const q = new URLSearchParams(search);
        const raw = q.get("tab");
        const tab = (raw === "planning" ? "plan" : raw === "boes" || raw === "allotments" ? "boes-allotments" : raw) as TabId | null;
        return { id: Number(q.get("id")) || null, tab: tab ?? undefined, company: q.get("company") ?? undefined };
    }, [search]);
    useEffect(() => {
        if (deep.id && data.some((d) => d.id === deep.id)) setExpandedId(deep.id);
    }, [deep.id, data]);

    const handleToggle = useCallback((id: number) => {
        setExpandedId((prev) => (prev === id ? null : id));
    }, []);

    if (loading) return <LicenseSkeleton />;

    if (data.length === 0) {
        return (
            <div className="flex flex-col items-center py-16 text-center">
                <div className="mb-4 flex size-14 items-center justify-center rounded-full bg-muted">
                    <Inbox className="size-7 text-muted-foreground/50" aria-hidden="true" />
                </div>
                <h3 className="text-base font-semibold text-foreground">No licenses found</h3>
                <p className="mt-1 text-sm text-muted-foreground">
                    Try adjusting your search or filters.
                </p>
            </div>
        );
    }

    return (
        <div className="license-list flex flex-col gap-2" role="list" aria-label="Licenses">
            {data.map((item) => (
                <div role="listitem" key={item.id}>
                <LicenseRow
                    item={item}
                    expanded={expandedId === item.id}
                    onToggle={() => handleToggle(item.id)}
                    canWrite={canWrite}
                    entityName={entityName}
                    filterParams={filterParams}
                    currentPage={currentPage}
                    pageSize={pageSize}
                    navigate={navigate}
                    onDelete={onDelete}
                    isFetchingDGFT={fetchingOwnershipIds.has(item.id)}
                    onFetchDGFT={onFetchOwnership}
                    onDGFTComplete={onDGFTComplete}
                    initialTab={item.id === deep.id ? deep.tab : undefined}
                    ledgerCompany={item.id === deep.id ? deep.company : undefined}
                />
                </div>
            ))}
        </div>
    );
}
