import {useDebouncedValue} from "../../hooks/useDebouncedValue";
import React, {useEffect, useState, useCallback, useRef, useLayoutEffect, useMemo} from "react";
import LineItemNamesSelect from "./LineItemNamesSelect";
import { clearSavedLineItems } from "./lineItemNamesStore";
import {Link, useNavigate, useSearchParams} from "react-router-dom";
import ConditionBadge from "../../components/ConditionBadge";
import api from "../../api/axios";
import {formatDate} from "../../utils/dateFormatter";
import {formatIndianNumber} from "../../utils/numberFormatter";
import {toast} from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { RuleGroup } from "@/api/planningRuleApi";
import { ExpressionTreeEditor } from "@/pages/planning/ExpressionTreeEditor";
import { emptyRuleCondition } from "@/pages/planning/expressionTreeUtils";
import { Badge } from "@/components/ui/badge";
import { Card, CardHeader, CardContent } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { ArrowLeftRight, Bell, Calculator, CalendarDays, FileSpreadsheet, FileText, Filter, Inbox, Info, Loader2, Package, RefreshCw, StickyNote, Tag, Target, TriangleAlert, XCircle } from "lucide-react";
import PageHeader from "@/components/PageHeader";
import DebouncedAsyncSelect from "@/components/DebouncedAsyncSelect";
import ActiveFilters, { type ActiveFilterItem } from "@/components/ActiveFilters";
import LicensePlanningPanel from "../../components/planning/LicensePlanningPanel";
import { PURCHASE_STATUS_PALETTE, PURCHASE_STATUS_UNKNOWN } from "../../theme/tokens";
import NormCardGrid from "./NormCardGrid";
import ItemPivotFilters from "./ItemPivotFilters";
import ItemPivotGroups from "./ItemPivotGroups";
import { parseLicenseNumbers } from "./itemPivotFilterHelpers";
import C969EntitlementTable, { C969GroupSummary } from "./C969EntitlementTable";
import { openAuthedFile } from "../../utils/documentDownload";
import { usePurchaseStatusOptions } from "../../hooks/useMasterOptions";
import { buildItemPivotItemReportUrl, buildItemPivotReportPath, itemSummaryName, itemSummarySubtotal, toFiniteNumber, visibleItemFields, TOTAL_SUMMARY_TITLE, type ItemPivotPathOptions } from "./itemPivotReportUtils";

// Default Purchase Status selection on first load — Global Exim, MITC,
// Conversion (matches the bulk License Balance report's default filter).
// Distinct, subtle background tints cycled per item so each item's column
// group (and its name header) is easy to tell apart at a glance.
const ITEM_BG_COLORS = [
    'rgba(59,130,246,0.10)',   // blue
    'rgba(16,185,129,0.10)',   // green
    'rgba(249,115,22,0.10)',   // orange
    'rgba(139,92,246,0.10)',   // purple
    'rgba(236,72,153,0.10)',   // pink
    'rgba(234,179,8,0.12)',    // amber
    'rgba(6,182,212,0.10)',    // cyan
    'rgba(107,114,128,0.10)',  // gray
];
const itemBgColor = (idx) => ITEM_BG_COLORS[idx % ITEM_BG_COLORS.length];

// Compact Scroll Mode — while a pivot table is scrolled horizontally away
// from its resting position, the mid-table columns (Exporter through
// Planned CIF) are removed from the rendered table entirely (not just
// styled to zero width — `table-layout: auto` doesn't reliably treat
// max-width as a hard clamp, so a CSS-only collapse can leave reserved
// space) so the frozen Sr No/DFIA No/Expiry Dt/Balance CIF columns and the
// per-item pivot columns sit directly adjacent, needing far less scrolling
// to compare items across a wide license. Reverses itself automatically
// since it's driven live off `scrollLeft` rather than any persisted state.
//
// The frozen columns' sticky `left` offsets are never hard-coded pixel
// guesses — DFIA No/Expiry Dt/Balance CIF's cells genuinely vary in width
// (e.g. the DFIA No cell carries a license-number link, a "Docs" button,
// and stacked status badges), so a fixed px offset drifts out of alignment
// with real content and either overlaps the next column or leaves a gap.
// Instead each group's Sr No/DFIA No/Expiry Dt header cells are measured
// via ref after layout (see `useFrozenColumnOffsets` below) and the
// cumulative real widths are used as the `left` values.
function useFrozenColumnOffsets(measureKeys: string[]) {
    const cellRefs = useRef<Record<string, { srNo?: HTMLElement | null; dfia?: HTMLElement | null; expiry?: HTMLElement | null }>>({});
    const [offsets, setOffsets] = useState<Record<string, { dfia: number; expiry: number; balance: number }>>({});

    const makeRef = useCallback((groupKey: string, col: 'srNo' | 'dfia' | 'expiry') => (el: HTMLElement | null) => {
        if (!cellRefs.current[groupKey]) cellRefs.current[groupKey] = {};
        cellRefs.current[groupKey][col] = el;
    }, []);

    const measure = useCallback(() => {
        setOffsets(prev => {
            let changed = false;
            const next = { ...prev };
            for (const groupKey of measureKeys) {
                const cells = cellRefs.current[groupKey];
                if (!cells?.srNo || !cells?.dfia || !cells?.expiry) continue;
                const srNoWidth = cells.srNo.getBoundingClientRect().width;
                const dfiaWidth = cells.dfia.getBoundingClientRect().width;
                const expiryWidth = cells.expiry.getBoundingClientRect().width;
                const dfia = srNoWidth;
                const expiry = srNoWidth + dfiaWidth;
                const balance = srNoWidth + dfiaWidth + expiryWidth;
                const prevForGroup = prev[groupKey];
                if (!prevForGroup || prevForGroup.dfia !== dfia || prevForGroup.expiry !== expiry || prevForGroup.balance !== balance) {
                    next[groupKey] = { dfia, expiry, balance };
                    changed = true;
                }
            }
            return changed ? next : prev;
        });
    }, [measureKeys]);

    useLayoutEffect(() => {
        measure();
    });

    useEffect(() => {
        window.addEventListener('resize', measure);
        return () => window.removeEventListener('resize', measure);
    }, [measure]);

    return { makeRef, offsets };
}


// Shared style for the compact Condition / Transfer / Note action pills that
// sit next to each DFIA number. Soft tint + coloured text/border, icon inline.
const ACTION_PILL_BASE = {
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'flex-start',
    gap: 5,
    width: '100%',
    fontSize: 11,
    fontWeight: 600,
    lineHeight: 1.3,
    padding: '3px 8px',
    borderRadius: 6,
    whiteSpace: 'nowrap',
    cursor: 'pointer',
};

// Purchase-status badge palette now lives in theme/tokens.js (single source of truth).
const PURCHASE_STATUS_STYLES = PURCHASE_STATUS_PALETTE;
const UNKNOWN_PS_STYLE = PURCHASE_STATUS_UNKNOWN;

// Action button styles using design system colors instead of hardcoded hex values
const ACTION_BUTTON_STYLES = {
    condition: {
        color: 'var(--tb-warning-text)',
        backgroundColor: 'var(--tb-warning-soft)',
        border: '1px solid var(--tb-warning-border, #FAC9A8)',
        ariaLabel: 'View condition sheet'
    },
    transfer: {
        color: 'var(--tb-info-text)',
        backgroundColor: 'var(--tb-info-soft)',
        border: '1px solid var(--tb-info-border, #BBD4ED)',
        ariaLabel: 'View transfer status'
    },
    replan: {
        color: 'var(--tb-brand-active)',
        backgroundColor: 'var(--tb-brand-50)',
        border: '1px solid var(--tb-brand-100)',
        ariaLabel: 'Re-plan this license'
    },
    note: {
        color: 'var(--tb-danger-text)',
        backgroundColor: 'var(--tb-danger-soft)',
        border: '1px solid var(--tb-danger-border, #F0B8B8)',
        ariaLabel: 'Add or view notes'
    }
};

// Helper component for action buttons with accessibility support
function ActionButton({ icon: Icon, label, onClick, disabled, available, style, ariaLabel }) {
    if (!available && disabled) {
        return (
            <button
                type="button"
                disabled
                title={`No ${label.toLowerCase()} is available`}
                style={{...ACTION_PILL_BASE, opacity: .5}}
                aria-label={`No ${label.toLowerCase()} is available`}
            >
                {label}
            </button>
        );
    }
    return (
        <button
            type="button"
            onClick={onClick}
            style={{...ACTION_PILL_BASE, ...style}}
            aria-label={ariaLabel || label}
        >
            <Icon className="size-3.5" aria-hidden="true" />
            {label}
        </button>
    );
}

function PurchaseStatusBadge({ code, label }) {
    if (!code) return null;
    const s = PURCHASE_STATUS_STYLES[code] || UNKNOWN_PS_STYLE;
    return (
        <span
            title={label || code}
            style={{
                display: 'inline-block',
                backgroundColor: s.bg,
                color: s.color,
                fontWeight: 600,
                fontSize: 11,
                padding: '1px 6px',
                borderRadius: 'var(--tb-r-sm)',
                lineHeight: 1.4,
                whiteSpace: 'nowrap',
            }}
        >
            {s.short}
        </span>
    );
}

function pivotNumber(value: unknown, digits: number) {
    if (value == null || value === '') return '—';
    const n = Number(value);
    if (!Number.isFinite(n)) return '—';
    return n.toLocaleString('en-IN', {minimumFractionDigits: digits, maximumFractionDigits: digits});
}

/** A stale response must never turn serialized decimal zero into an issue. */
function isPositivePivotIssue(issue: any) {
    const type = String(issue?.type || '');
    const excess = type.includes('_cif_')
        ? (type.includes('over_planned') ? issue?.planned_excess_cif : issue?.actual_excess_cif)
        : (type.includes('over_planned') ? issue?.planned_excess_qty : issue?.actual_excess_qty);
    const value = Number(excess ?? 0);
    return Number.isFinite(value) && value > 0;
}

function PivotTotalCells({ group }: { group: any }) {
    return <>{group.item_groups.flatMap((item, itemIndex) => {
        const total = group.totals?.items?.[item.key];
        const bg = {backgroundColor: itemBgColor(itemIndex)};
        return visibleItemFields(item, group).map(({ key }) => {
            const text =['hsn_code','description','restriction_percent'].includes(key) ? '—' : key === 'unit_price' && total?.[key] == null ? '—' : pivotNumber(total?.[key], key.includes('cif') || key.includes('value') || key === 'unit_price' ? 2 : 3);
            return <td key={`${item.key}-total-${key}`} className={cn('border p-2', ['total_qty','allotted_qty','allotted_cif','debited_qty','boe_used_cif','billed_qty','billed_cif','balance_qty','unit_price','restriction_value','plan_qty','planned_cif'].includes(key) && 'text-right')} style={bg}>{text}</td>;
        });
    })}</>;
}

const ITEM_SUMMARY_QUANTITY_COLUMNS = [['total_qty', 'TOTAL QTY'], ['allotted_qty', 'ALLOTTED QTY'], ['allotted_cif', 'ALLOTTED CIF'], ['boe_used_qty', 'DEBITED QTY'], ['boe_used_cif', 'DEBITED CIF'], ['balance_qty', 'BALANCE QTY'], ['unit_price', 'UNIT PRICE']];
const ITEM_SUMMARY_PLAN_COLUMNS = [['planned_qty', 'PLAN QTY'], ['planned_cif', 'PLANNED CIF']];
// Missing values read "—"; a calculated zero (or a negative value) is shown as the number — a blank cell never hides data.
const itemSummaryValue = (value: unknown, key: string) => pivotNumber(value, key.endsWith("_qty") ? 3 : 2);

/** Total Summary population and consistency (backend `summary_check`): which notifications' licences it sums, and whether
 * it equals the sum of the notification Item Summaries on every metric. */
function TotalSummaryPopulation({ check }: { check: any }) {
    if (!check?.license_population) return null;
    const differing = Object.entries(check.metrics ?? {}).filter(([, m]: [string, any]) => Number(m.difference));
    return <p role="status" className="text-xs opacity-80">
        {check.distinct_license_count} distinct licences = {check.license_population.map((p: any) => `${p.license_count} (Notification ${p.notification_number}${p.purchase_status ? ` · ${p.purchase_status}` : ''})`).join(' + ')}
        {' · '}{check.consistent ? 'equals the sum of the notification Item Summaries' : `differs from the notification Item Summaries: ${differing.map(([k, m]: [string, any]) => `${k} ${pivotNumber(m.difference, 2)}`).join(', ')}`}
    </p>;
}

/** Records no planned item carries: click to list them; unmapped BOE / allotment documents can be mapped right here (one or many). */
function UnattributedRecords({ records }: { records: any[] }) {
    const [open, setOpen] = useState(false);
    const [selected, setSelected] = useState<Set<string>>(new Set());
    const [items, setItems] = useState<{ id: number; name: string }[]>([]);
    const [linkRules, setLinkRules] = useState<Record<string, RuleGroup>>({}); // extra item id -> its Link rule (absent = always add)
    const item = items[0] ?? null; // the first name is the documents' planning target; the others are linked beside it
    const [saving, setSaving] = useState(false);
    const [filter, setFilter] = useState('');
    const dirty = useRef(false);  // Item Names were saved from the list: reload the report when it closes
    // One entry per source document (a BOE with several rows is mapped once); the server rejects a document listed twice.
    const docKey = (r: any) => `${String(r.kind).toLowerCase()}:${r.record_id}`;
    const mappable = records.filter((r) => (r.reason === 'no_target' || r.reason === 'target_not_planned') && r.record_id && r.transaction_description && (r.kind === 'BOE' || r.kind === 'ALLOTMENT'));
    const docs = new Map<string, any>(mappable.map((r) => [docKey(r), r]));
    const toggle = (key: string) => setSelected((prev) => { const next = new Set(prev); if (!next.delete(key)) next.add(key); return next; });
    const needle = filter.trim().toLowerCase();
    const searchText = (r: any) => [r.transaction_description, r.license_number, r.description, r.hsn_code, r.reference].join(' ').toLowerCase();
    const shown = needle ? records.filter((r) => searchText(r).includes(needle)) : records;
    // One block per source document (a BOE with several licence lines is listed once, its lines below it).
    const documentGroups = (() => {
        const groups = new Map<string, any[]>();
        shown.forEach((r, i) => {
            const key = r.record_id ? docKey(r) : `${r.kind}:${r.row_id ?? 'x'}:${i}`;
            groups.set(key, [...(groups.get(key) ?? []), r]);
        });
        return [...groups.entries()].map(([key, rows]) => ({ key, rows }));
    })();
    const shownKeys = [...new Set(shown.filter((r) => docs.has(docKey(r))).map(docKey))];
    async function mapDocs(keys: string[], replace = false, chosen?: { id: number; name: string }) {
        const target = chosen ? [chosen] : items;
        const targetItem = target[0] ?? null;
        if (!targetItem || !keys.length) return;
        setSaving(true);
        try {
            const documents = keys.map((key) => docs.get(key)).filter(Boolean)
                .map((r) => ({ kind: String(r.kind).toLowerCase(), document_id: r.record_id, product_name: r.transaction_description }));
            const { data } = await api.post('item-pivot/matching/item-name-mapping/import/approvals/confirm-product/', { bulk: true, documents, planning_item_id: targetItem.id, also_item_ids: target.slice(1).map((i) => i.id), member_conditions: Object.fromEntries(target.slice(1).filter((i) => linkRules[String(i.id)]).map((i) => [String(i.id), linkRules[String(i.id)]])), replace_existing: replace });
            const updated = (Object.values(data?.updated ?? {}).reduce((a: number, b: any) => a + Number(b || 0), 0) as number) + Number(data?.targets_set || 0);
            // Documents already confirmed to another Item Name are skipped by the server; say so and offer to replace them.
            const conflicts: any[] = data?.conflicts ?? [];
            const mapped = documents.length - conflicts.length;
            if (mapped > 0) toast.success(`${mapped} document(s) mapped to ${target.map((i) => i.name).join(' + ')} (${updated} record(s) updated).`);
            if (conflicts.length) {
                const conflictKeys = conflicts.map((c) => `${String(c.kind).toLowerCase()}:${c.id}`);
                const others = [...new Set(conflicts.map((c) => c.planning_item?.name).filter(Boolean))].join(', ');
                toast.warning(`${conflicts.length} document(s) were already mapped to ${others || 'another item'} and were not changed.`, {
                    duration: 30000, action: { label: 'Replace', onClick: () => void mapDocs(conflictKeys, true, chosen) },
                });
            } else {
                setSelected(new Set());
                if (!chosen) setOpen(false);  // a per-row choice keeps the list open for the next record
            }
            window.dispatchEvent(new Event('item-pivot-reload'));
        } catch (error: any) {
            toast.error(error?.response?.data?.detail || 'Could not map the selected records. Try again.');
        } finally {
            setSaving(false);
        }
    }
    return <>
        <button type="button" className="block text-left text-amber-700 underline dark:text-amber-400" onClick={() => setOpen(true)}>
            {records.length} BOE / allotment / billed record(s) are not carried by a planned item. Their values remain included in the Item Summary.
        </button>
        <Dialog open={open} onOpenChange={(next) => { setOpen(next); if (!next && dirty.current) { dirty.current = false; clearSavedLineItems(); window.dispatchEvent(new Event('item-pivot-reload')); } }}>
            <DialogContent className="max-h-[85vh] max-w-5xl overflow-hidden">
                <DialogHeader><DialogTitle>Records not carried by a planned item ({records.length})</DialogTitle></DialogHeader>
                {docs.size > 0 && <div className="flex flex-wrap items-center gap-2 text-xs">
                    <span>{selected.size} of {docs.size} document(s) selected</span>
                    <div className="min-w-[260px]">
                        <DebouncedAsyncSelect endpoint="masters/item-names/" value={items} isMulti isDisabled={saving} ariaLabel="Planning Item Name for selected records"
                            placeholder="Select Planning Item Name…" portalMenu onChange={(_: unknown, options: { data: { id: number; name: string } }[]) => setItems((options ?? []).map(({ data }) => data))} />
                    </div>
                    <Button type="button" size="sm" disabled={!item || !selected.size || saving} onClick={() => void mapDocs([...selected])}>
                        {saving ? 'Mapping…' : `Map ${selected.size || ''} selected`}
                    </Button>
                    <Button type="button" size="sm" variant="outline" disabled={!item || !shownKeys.length || saving} onClick={() => void mapDocs(shownKeys)}>
                        {`Resolve all ${shownKeys.length} shown`}
                    </Button>
                </div>}
                {items.slice(1).map((extra) => {
                    const key = String(extra.id);
                    const tree = linkRules[key];
                    return <div key={extra.id} className="rounded-md border p-2 text-xs">
                        <div className="flex items-center justify-between">
                            <span className="font-medium">{`Link rule · ${extra.name}`}</span>
                            {tree
                                ? <button type="button" className="text-muted-foreground underline" onClick={() => setLinkRules(({ [key]: _drop, ...rest }) => rest)}>Always add</button>
                                : <button type="button" className="text-primary underline" onClick={() => setLinkRules((prev) => ({ ...prev, [key]: { operator: 'OR', conditions: [emptyRuleCondition()] } }))}>Add only when it matches…</button>}
                        </div>
                        {tree
                            ? <div className="mt-2"><ExpressionTreeEditor group={tree} onChange={(next) => setLinkRules((prev) => ({ ...prev, [key]: next }))} /></div>
                            : <p className="text-[10px] text-muted-foreground">Added to the group on every line it matches. Saved with the group, for later mapping.</p>}
                    </div>;
                })}
                <Input className="h-8 max-w-xs text-xs" placeholder="Filter by description, licence, HSN or reference…" aria-label="Filter records by description" value={filter} onChange={(e) => setFilter(e.target.value)} />
                <div className="max-h-[60vh] overflow-auto text-xs">
                    <table className="w-full border-collapse">
                        <thead><tr className="text-left">
                            <th className="p-1">{docs.size > 0 && <input type="checkbox" aria-label="Select all unmapped documents" checked={shownKeys.length > 0 && shownKeys.every((k) => selected.has(k))} onChange={(e) => setSelected(e.target.checked ? new Set([...selected, ...shownKeys]) : new Set([...selected].filter((k) => !shownKeys.includes(k))))} />}</th>
                            <th className="p-1">Licence</th><th className="p-1">Licence line (product description)</th><th className="p-1">HSN</th><th className="p-1">Item names</th><th className="p-1 text-right">Qty</th><th className="p-1 text-right">CIF</th><th className="p-1">Why / action</th></tr></thead>
                        {documentGroups.map(({ key, rows }) => {
                            const head = rows[0];
                            const total = (field: string) => rows.reduce((sum: number, row: any) => sum + Number(row[field] || 0), 0);
                            return <tbody key={key} className="border-t-2">
                                <tr className="bg-muted/50 font-medium">
                                    <td className="p-1">{docs.has(docKey(head)) && <input type="checkbox" aria-label={`Select ${head.kind} ${head.reference}`} checked={selected.has(docKey(head))} onChange={() => toggle(docKey(head))} />}</td>
                                    <td className="p-1" colSpan={5}>{head.kind} {head.reference || '—'} · {head.date || '—'} · {head.transaction_description || '—'}{rows.length > 1 ? ` · ${rows.length} licence lines` : ''}</td>
                                    <td className="p-1 text-right" title="Qty / CIF of this document's lines listed here">{pivotNumber(total('qty'), 3)} / {pivotNumber(total('cif_fc'), 2)}</td>
                                    <td className="p-1" />
                                </tr>
                                {rows.map((r: any, i: number) => <tr key={`${r.kind}-${r.row_id}-${i}`} className="border-t border-border/40">
                                    <td className="p-1" />
                                    <td className="whitespace-nowrap p-1 pl-4">{r.license_number || '—'}</td>
                                    <td className="max-w-[16rem] p-1" title={r.description || ''}>{r.serial_number ? `${r.serial_number}. ` : ''}{r.description || '—'}</td>
                                    <td className="whitespace-nowrap p-1">{r.hsn_code || '—'}</td>
                                    <td className="p-1">{r.import_item_id && r.license_id
                                        ? <LineItemNamesSelect licenseId={r.license_id} licenseNumber={r.license_number} importItemId={r.import_item_id} serial={r.serial_number}
                                            initial={r.line_items ?? []} onSaved={() => { dirty.current = true; }} />
                                        : (r.line_item_names ?? []).join(', ') || '—'}</td>
                                    <td className="p-1 text-right">{pivotNumber(r.qty, 3)}</td><td className="p-1 text-right">{pivotNumber(r.cif_fc, 2)}</td>
                                    <td className="p-1">{r.reason === 'no_target'
                                        ? <>No planning item mapped · <Link className="underline" to={`/mapping?tab=operational&q=${encodeURIComponent(r.reference || r.transaction_description || '')}`}>Map</Link></>
                                        : r.reason === 'target_not_planned'
                                            ? <div className="space-y-1">
                                                <div>Mapped, but that item is not planned on this licence · <Link className="underline" to="/planning">Plan</Link></div>
                                                {docs.has(docKey(r)) && (r.licence_items?.length ?? 0) > 0 && <select className="h-7 max-w-[16rem] rounded border border-input bg-card px-1 text-xs" disabled={saving}
                                                    aria-label={`Map ${r.kind} ${r.reference} to an item planned on licence ${r.license_number}`} value=""
                                                    onChange={(e) => { const opt = r.licence_items.find((o: any) => String(o.id) === e.target.value); if (opt) void mapDocs([docKey(r)], true, { id: opt.id, name: opt.name }); }}>
                                                    <option value="">Map to a licence item…</option>
                                                    {r.licence_items.map((o: any) => <option key={o.id} value={o.id}>{o.name}{o.on_line ? ' · planned on this line' : ''}</option>)}
                                                </select>}
                                            </div>
                                            : r.reason === 'target_not_carried' ? 'Mapped, but no plan row carries it' : 'Billed, no planning target'}</td>
                                </tr>)}
                            </tbody>;
                        })}
                    </table>
                </div>
                <DialogFooter><Button asChild size="sm"><Link to="/mapping?tab=operational">Open BOE &amp; Allotment mapping</Link></Button></DialogFooter>
            </DialogContent>
        </Dialog>
    </>;
}

/** Item Summary vs Licence Summary for the same licences (backend `reconciliation`): allotted / debited / planned CIF. */
function ItemSummaryReconciliation({ reconciliation }: { reconciliation: any }) {
    if (!reconciliation?.metrics) return null;
    const labels: Record<string, string> = { allotted_cif: 'Allotted CIF', debited_cif: 'Debited CIF', planned_cif: 'Planned CIF' };
    const records = reconciliation.not_attributed_records ?? [];
    return <div role="status" className={cn('border-t px-3 py-2 text-[11px]', reconciliation.reconciled ? 'text-muted-foreground' : 'text-destructive')}>
        {reconciliation.reconciled ? 'Reconciled with the Licence Summary, licence by licence' : `Does not reconcile with the Licence Summary — ${reconciliation.unreconciled_license_count ?? '?'} of ${reconciliation.license_ids?.length ?? 0} licences differ`} ({reconciliation.license_ids?.length ?? 0} licences):{' '}
        {Object.entries(reconciliation.metrics).map(([key, m]: [string, any]) => `${labels[key] ?? key} ${pivotNumber(m.licence_summary, 2)} / ${pivotNumber(m.item_summary, 2)}${Number(m.difference) ? ` (difference ${pivotNumber(m.difference, 2)})` : ''}`).join(' · ')}
        {records.length > 0 && <UnattributedRecords records={records} />}
    </div>;
}

type ItemSummaryRow = {
    canonical_item_id?: number | null;
    planning_group_id?: number | null;
    planning_group_name?: string | null;
    identity_key?: string;
    item_name?: string | null;
    sion?: string;
    sions?: string[];
    hsn_codes?: string[];
    units?: string[];
    mixed_units?: boolean;
    license_count?: number;
    source_records?: {
        import_item_id?: number;
        row_id?: number;
        license_number?: string;
        reference?: string;
        transaction_description?: string;
        description?: string;
        reason?: string;
        hsn_code?: string;
        qty?: string;
        cif_fc?: string;
    }[];
    /** Debit of this item's lines whose BOE / allotment header targets another linked Item Name (display only; already in the totals). */
    debit_splits?: { item_id: number; name: string; share_percent?: string | null; debited_qty: string; boe_used_cif: string; allotted_qty: string; allotted_cif: string }[];
    planning_splits?: {
        id: number;
        license_number: string;
        name: string;
        planned_quantity: string;
        boe_quantity: string;
        allotment_quantity: string;
        boe_descriptions: string[];
    }[];
    import_items?: {
        import_item_id: number;
        license_id: number;
        license_number: string;
        serial_number: number;
        description: string;
        hsn_code: string;
    }[];
} & Record<string, unknown>;

function ItemSummaryTable({ group }: { group: any }) {
    const rows: ItemSummaryRow[] = group?.item_summary || [];
    const mapped = rows.filter((row) => row.canonical_item_id != null);
    const unmapped = rows.filter((row) => row.canonical_item_id == null);
    const subtotal = { ...itemSummarySubtotal(rows), ...group?.item_summary_totals };
    const columns = [...ITEM_SUMMARY_QUANTITY_COLUMNS, ...ITEM_SUMMARY_PLAN_COLUMNS];
    const cellClass = 'border p-2 text-right tabular-nums';
    const renderRow = (item: ItemSummaryRow, index: number) => (
        <tr key={item.identity_key ?? `${item.canonical_item_id ?? "unmapped"}:${item.sion ?? index}`} className="hover:bg-muted/30">
            <td className="border p-2 font-semibold">
                <a className="text-primary underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                   href={item.canonical_item_id == null ? `/mapping${item.sion ? `?sion=${encodeURIComponent(item.sion)}` : ""}` : buildItemPivotItemReportUrl({ canonicalItemId: item.canonical_item_id, itemName: itemSummaryName(item), sion: item.sion })}
                   target="_blank" rel="noreferrer">
                    {itemSummaryName(item)}
                </a>
                {item.debit_splits && (
                    <div className="mt-1 min-w-[14rem] space-y-1.5 text-[11px] font-normal text-muted-foreground" title="How the debit of this item's lines without a plan divides between the Item Names they are linked to (already included in the totals)">
                        {item.debit_splits.map((split) => (
                            <div key={split.item_id} className="flex flex-col">
                                <span className="font-medium text-foreground">{split.name}{split.share_percent != null ? ` ${pivotNumber(Number(split.share_percent), 0)}%` : ''}</span>
                                <span className="whitespace-nowrap tabular-nums">{pivotNumber(Number(split.debited_qty) + Number(split.allotted_qty), 3)} qty · {pivotNumber(Number(split.boe_used_cif) + Number(split.allotted_cif), 2)} CIF</span>
                            </div>
                        ))}
                    </div>
                )}
                {item.mixed_units && <div className="text-[11px] font-normal text-muted-foreground">Mixed units · {item.units?.join(', ')}</div>}
            </td>
            <td className="border p-2 text-center">
                {item.sion ? (
                    <a className="text-primary underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                       href={buildItemPivotItemReportUrl({ canonicalItemId: item.canonical_item_id, itemName: itemSummaryName(item), sion: item.sion })}
                       target="_blank" rel="noreferrer">{item.sion}</a>
                ) : item.sions?.join(', ') || '—'}
            </td>
            <td className="border p-2">{item.hsn_codes?.join(', ') || '—'}</td>
            <td className="border p-2 text-right">{item.license_count}</td>
            {columns.map(([key]) => <td key={key} className={cellClass}>{itemSummaryValue(item[key], key)}</td>)}
        </tr>
    );

    return (
        <CardContent className="p-0">
            <div className="overflow-x-auto">
                <table className="min-w-[1000px] w-full border-collapse text-xs">
                    <thead className="sticky top-0 z-10 bg-muted">
                        <tr>
                            <th rowSpan={2} className="border p-2 text-left">ITEM NAME</th>
                            <th rowSpan={2} className="border p-2">SION</th>
                            <th rowSpan={2} className="border p-2">HSN CODES</th>
                            <th rowSpan={2} className="border p-2">LICENCES</th>
                            <th colSpan={ITEM_SUMMARY_QUANTITY_COLUMNS.length} className="border p-2 text-center">QUANTITY POSITION</th>
                            <th colSpan={ITEM_SUMMARY_PLAN_COLUMNS.length} className="border p-2 text-center">CIF POSITION</th>
                        </tr>
                        <tr>{columns.map(([key, label]) => <th key={key} className="border p-2 text-right whitespace-nowrap">{label}</th>)}</tr>
                    </thead>
                    <tbody>{mapped.map(renderRow)}</tbody>
                    {unmapped.length > 0 && (
                        <tbody aria-label="Unmapped Items">
                            <tr className="bg-muted/50"><th scope="rowgroup" colSpan={4 + columns.length} className="border p-2 text-left">Unmapped Items <Link to="/mapping" className="ml-2 text-xs font-normal text-primary underline">Open in mapping</Link></th></tr>
                            {unmapped.map(renderRow)}
                        </tbody>
                    )}
                    <tfoot>
                        <tr className="bg-muted font-bold">
                            <td colSpan={4} className="border p-2">SUBTOTAL</td>
                            {columns.map(([key]) => <td key={key} className={cellClass}>{itemSummaryValue(subtotal[key], key)}</td>)}
                        </tr>
                    </tfoot>
                </table>
            </div>
            <ItemSummaryReconciliation reconciliation={group?.reconciliation} />
        </CardContent>
    );
}

function FioriSummary({ summary, groups, grandTotal, showCards = true, showGrandTotal = true }: { summary: any; groups: any[]; grandTotal: any; showCards?: boolean; showGrandTotal?: boolean }) {
    const cards = [
        ['Total Licences', summary?.license_count, 0, 'text-blue-700'], ['Total Licence CIF', summary?.total_cif, 2, 'text-blue-700'],
        ['Actual BOE CIF', summary?.actual_boe_cif, 2, 'text-amber-700'], ['Actual Allotment CIF', summary?.actual_allotment_cif, 2, 'text-amber-700'],
        ['Actual Balance CIF', summary?.actual_balance_cif, 2, 'text-green-700'], ['Effective Planned CIF', summary?.effective_planned_cif, 2, 'text-blue-700'],
        ['Final Balance CIF', summary?.final_balance_cif, 2, 'text-green-700'], ['Coverage %', summary?.planning_coverage_percent, 2, 'text-green-700'],
    ];
    const Section = ({ title, group, strong = false }: { title: string; group: any; strong?: boolean }) => (
        <>
            <Card className={cn("mt-4 rounded-md shadow-none", strong && "border-2 border-primary")}>
                <CardHeader className={cn("border-b py-3", strong ? "bg-primary text-primary-foreground" : "bg-muted/40")}>
                    <div>
                        <h2 className="text-base font-semibold">{title}</h2>
                        <p className="text-xs opacity-80">{group?.license_count ?? 0} Licences · grouped by Item Name</p>
                        <TotalSummaryPopulation check={group?.summary_check} />
                    </div>
                </CardHeader>
                <ItemSummaryTable group={group} />
            </Card>
            {group?.c969_entitlement && (
                <Card className="mt-4 rounded-md shadow-none">
                    <CardHeader className="border-b bg-muted/40 py-3">
                        <h2 className="text-base font-semibold">C969 Entitlement by Category</h2>
                    </CardHeader>
                    <C969GroupSummary group={group} />
                </Card>
            )}
        </>
    );
    return <>{showCards && <div className="grid grid-cols-2 gap-2 md:grid-cols-4 xl:grid-cols-8">{cards.map(([label, value, digits, color]) => <Card key={String(label)} className="rounded-md shadow-none"><CardContent className="p-3"><div className="text-[11px] font-medium text-muted-foreground">{label}</div><div className={cn('mt-1 text-sm font-bold tabular-nums', color as string)}>{pivotNumber(value, digits as number)}</div></CardContent></Card>)}</div>}{groups.map(group => <Section key={`${group.notification_number}:${group.purchase_status?.name}`} title={`Item Summary — Notification ${group.notification_number} · ${group.purchase_status?.name || 'UNASSIGNED'}`} group={group} />)}{showGrandTotal && grandTotal && <Section title={TOTAL_SUMMARY_TITLE} group={grandTotal} strong />}</>;
}

function NotificationLicenseSummary({ group }: { group: any }) {
    const cards = [
        ['Licences', group?.license_count, 0], ['Total CIF', group?.totals?.total_cif, 2],
        ['Debited CIF', group?.totals?.debited_cif, 2], ['Allotted CIF', group?.totals?.allotted_cif, 2],
        ['Planned CIF', group?.totals?.planned_cif, 2], ['Balance CIF', group?.totals?.balance_cif, 2],
        ['Licences with issues', group?.issue_license_count, 0],
    ];
    return <div className="grid grid-cols-2 gap-2 md:grid-cols-4 xl:grid-cols-7">{cards.map(([label, value, digits]) => <Card key={String(label)} className="rounded-md shadow-none"><CardContent className="p-3"><div className="text-[11px] font-medium text-muted-foreground">{label}</div><div className="mt-1 text-sm font-bold tabular-nums">{pivotNumber(value, digits as number)}</div></CardContent></Card>)}</div>;
}

/** Backend-owned canonical pivot DTO.  This component formats only. */
function CanonicalPivot({ groups, onCondition, onTransfer, onReplan, onIssue, selectedItem, exceptionOnly }: { groups: any[]; onCondition: (license: any) => void; onTransfer: (license: any) => void; onReplan: (license: any) => void; onIssue: (license: any) => void; selectedItem?: string | null; exceptionOnly?: boolean }) {
    const fixed = ['SR NO', 'DFIA NO', 'EXPIRY DT', 'EXPORTER', 'TOTAL CIF', 'DEBITED CIF', 'ALLOTTED CIF', 'PLANNED CIF', 'BALANCE CIF', 'ISSUES'];
    return <div className="space-y-6">
        {groups.map((group) => {
            // Compute product category spans for merged header row
            const categorySpans = [];
            let j = 0;
            while (j < group.item_groups.length) {
                const cat = group.item_groups[j].product_category || 'UNCLASSIFIED';
                let count = 0;
                let span = 0;
                while (j + count < group.item_groups.length && (group.item_groups[j + count].product_category || 'UNCLASSIFIED') === cat) {
                    span += visibleItemFields(group.item_groups[j + count], group).length;
                    count++;
                }
                categorySpans.push({ category: cat, span, start: j });
                j += count;
            }
            // Planning-group header: classification only; item columns are never renamed or merged.
            const groupSpans: { name: string | null; span: number }[] = [];
            group.item_groups.forEach((item) => {
                const name = item.planning_group_name || null;
                const span = visibleItemFields(item, group).length;
                const last = groupSpans[groupSpans.length - 1];
                if (last && name && last.name === name) last.span += span;
                else groupSpans.push({ name, span });
            });
            const hasPlanningGroups = groupSpans.some((g) => g.name);
            const visibleLicenses = group.licenses.filter((license) => !exceptionOnly || license.issues?.some((issue) => !selectedItem || issue.item_key === selectedItem));
            return visibleLicenses.length ? <Card key={`${group.notification_number}-${group.purchase_status?.id ?? group.purchase_status?.name}`} data-item-pivot-sticky-stack>
                <CardHeader data-item-pivot-notification className="sticky top-0 z-30 flex-row items-center justify-between text-primary-foreground shadow-sm" style={{background: 'linear-gradient(135deg, var(--tb-brand), var(--tb-brand-hover))'}}>
                    <div><div className="flex items-center gap-2 font-semibold"><Bell className="size-4" /> Notification Number: {group.notification_number}<Badge variant="secondary">{group.purchase_status?.name || 'UNASSIGNED'}</Badge></div><div className="mt-1 text-xs opacity-90">{group.license_count} Licences</div></div>
                    <span className="flex size-9 items-center justify-center rounded-full bg-white/20 font-bold">{group.license_count}</span>
                </CardHeader>
                <CardContent className="p-0"><div className="overflow-x-auto" data-item-pivot-scroll-container><table className="w-max min-w-full border-collapse text-sm"><thead className="bg-muted">
                    {hasPlanningGroups && <tr data-item-pivot-header-tier data-testid="planning-group-header-row">
                        <th colSpan={fixed.length} aria-hidden="true" />
                        {groupSpans.map((g, i) => g.name
                            ? <th key={`pg-${i}`} colSpan={g.span} scope="colgroup" className="border p-2 text-center text-xs font-bold uppercase tracking-wider">{g.name}</th>
                            : <th key={`pg-${i}`} colSpan={g.span} aria-hidden="true" />)}
                    </tr>}
                    {/* Row 1: Product category headers */}
                    <tr data-item-pivot-header-tier>
                        {fixed.map((name, i) => <th key={name} rowSpan={2} className={cn('border p-2 text-left whitespace-nowrap', i < 2 && 'sticky z-30 bg-muted')} style={i === 0 ? {left: 0} : i === 1 ? {left: 58} : {}}>{name}</th>)}
                        {categorySpans.map((cs) => {
                            // Category header takes the same background as its data cells (first item block of the span).
                            const bgColor = itemBgColor(cs.start);
                            return <th key={`cat-${cs.category}`} colSpan={cs.span} className="border p-2 text-center font-bold text-xs uppercase tracking-wider" style={{backgroundColor: bgColor, color: '#374151'}}>{cs.category}</th>;
                        })}
                    </tr>
                    {/* Row 2: Field sub-headers */}
                    <tr data-item-pivot-header-tier>
                        {group.item_groups.flatMap((item, i) => visibleItemFields(item, group).map(({ key, label }) => <th key={`${item.key}-${key}`} className="border p-2 whitespace-nowrap" style={{backgroundColor: itemBgColor(i)}}>{label}</th>))}
                    </tr>
                </thead>
                <tbody>{visibleLicenses.map((license, index) => {
                    const pivotCells = group.item_groups.flatMap((item, itemIndex) => {
                        const cell = license.items?.[item.key];
                        const bg = {backgroundColor: itemBgColor(itemIndex)};
                        return visibleItemFields(item, group).map(({ key }) => {
                            const display =!cell ? '—' : (key === 'description' || key === 'hsn_code' ? (cell[key] || '—') : key === 'restriction_percent' && cell[key] != null ? <Badge>{cell[key]}%</Badge> : key === 'unit_price' && cell[key] == null ? '—' : pivotNumber(cell[key], key.includes('cif') || key.includes('value') || key === 'unit_price' ? 2 : 3));
                            return <td key={`${item.key}-${key}`} className={cn('border p-2', ['total_qty','allotted_qty','allotted_cif','debited_qty','boe_used_cif','billed_qty','billed_cif','balance_qty','unit_price','restriction_value','plan_qty','planned_cif'].includes(key) && 'text-right', (key === 'debited_qty' || key === 'boe_used_cif') && 'text-orange-700', key === 'allotted_cif' && 'text-blue-700', (key === 'billed_qty' || key === 'billed_cif') && 'text-purple-700', key === 'balance_qty' && 'text-green-700')} style={bg}>{display}</td>;
                        });
                    });
                    return <tr key={license.license_id} className={cn('align-middle hover:bg-muted/40', license.issue_count && 'border-l-4 border-l-red-600')}><td className="sticky left-0 z-10 border bg-background p-2 text-right">{index + 1}</td><td className="dfia-sticky-cell sticky z-20 border bg-background p-2" style={{left: 58, pointerEvents: 'auto'}}><Link to={`/licenses/${license.license_id}/overview`} className="font-semibold text-primary underline hover:text-primary/80 focus-visible:outline focus-visible:outline-2">{license.license_number}</Link>{license.highest_issue && <Badge variant="destructive" className="ml-1 text-[10px]">{license.highest_issue.replace('_', ' ')}</Badge>}<div className="mt-1 flex flex-col gap-1 text-[11px]">{license.condition_available ? <button type="button" onClick={(event) => { event.stopPropagation(); onCondition(license); }} style={{...ACTION_PILL_BASE, color: 'var(--tb-warning-text)', backgroundColor: 'var(--tb-warning-soft)', border: '1px solid var(--tb-warning-border, #FAC9A8)'}}><FileText className="size-3.5" aria-hidden="true" />Condition</button> : <button type="button" disabled title="No condition sheet is available" style={{...ACTION_PILL_BASE, opacity: .5}}>Condition</button>}{license.transfer_available ? <button type="button" onClick={(event) => { event.stopPropagation(); onTransfer(license); }} style={{...ACTION_PILL_BASE, color: 'var(--tb-info-text)', backgroundColor: 'var(--tb-info-soft)', border: '1px solid var(--tb-info-border, #BBD4ED)'}}><ArrowLeftRight className="size-3.5" aria-hidden="true" />Transfer</button> : <button type="button" disabled title="No transfer status is available" style={{...ACTION_PILL_BASE, opacity: .5}}>Transfer</button>}<button type="button" onClick={(event) => { event.stopPropagation(); onReplan(license); }} style={{...ACTION_PILL_BASE, color: 'var(--tb-brand-active)', backgroundColor: 'var(--tb-brand-50)', border: '1px solid var(--tb-brand-100)'}}><Target className="size-3.5" aria-hidden="true" />Re Plan me</button></div></td><td className="border p-2 whitespace-nowrap">{formatDate(license.expiry_date) || '—'}</td><td className="border p-2 min-w-48 whitespace-normal">{license.exporter || '—'}</td>{['total_cif','debited_cif','allotted_cif','planned_cif','balance_cif'].map(key => <td key={key} className={cn('border p-2 text-right whitespace-nowrap', key === 'debited_cif' && 'text-orange-700', key === 'allotted_cif' && 'text-blue-700', key === 'balance_cif' && 'text-green-700')}>{pivotNumber(license[key], 2)}</td>)}<td className="border p-2 text-center">{license.issue_count ? <button type="button" onClick={() => onIssue(license)}><Badge variant="destructive">{license.issue_count} Issues</Badge></button> : <Badge variant="secondary" className="text-green-700">OK</Badge>}</td>{pivotCells}</tr>;
                })}<tr className="border-t-4 border-double border-slate-400 bg-slate-200 font-bold"><td className="sticky left-0 z-10 border bg-slate-200 p-2 text-right" colSpan={2}>TOTAL — {group.license_count} LICENCES</td><td className="border bg-slate-200 p-2">—</td><td className="border bg-slate-200 p-2">—</td>{['total_cif','debited_cif','allotted_cif','planned_cif','balance_cif'].map(key => <td key={key} className="border bg-slate-200 p-2 text-right whitespace-nowrap">{pivotNumber(group.totals?.[key], 2)}</td>)}<td className="border bg-slate-200 p-2">{group.issue_license_count || 'OK'}</td><PivotTotalCells group={group} /></tr></tbody></table></div></CardContent>
        </Card> : null})}
    </div>;
}

export default function ItemPivotReport() {
    const navigate = useNavigate();
    const [searchParams, setSearchParams] = useSearchParams();
    const [reportData, setReportData] = useState<Record<string, any> | null>(null);
    const [reportView] = useState<'summary' | 'matrix'>(searchParams.get('view') === 'license-matrix' ? 'matrix' : 'summary');
    const [activeNotification, setActiveNotification] = useState<string>('total');
    // Item Pivot is Classic Mode only (owner spec 2026-11-19): the Utilization intelligence mode was removed and
    // product mapping lives in the Mapping workspace (/mapping).
    const [loading, setLoading] = useState(false);
    const [downloading, setDownloading] = useState(false);

    // Filter states
    const [selectedCompanies, setSelectedCompanies] = useState([]);
    const [excludeCompanies, setExcludeCompanies] = useState([]);
    // Closed by default (compact report toolbar); "Show Filters" opens them.
    const [filtersCollapsed, setFiltersCollapsed] = useState(true);
    const [activeNormTab, setActiveNormTab] = useState(null);
    const [availableNorms, setAvailableNorms] = useState([]);
    const [minBalance, setMinBalance] = useState(200);
    // Debounced so rapid changes issue a single report request.
    const debouncedMinBalance = useDebouncedValue(minBalance, 400);
    const [licenseStatus, setLicenseStatus] = useState('active');
    const [expiryDateFrom, setExpiryDateFrom] = useState('');
    const [expiryDateTo, setExpiryDateTo] = useState('');
    // Purchase Status filter — options AND the default selection both come
    // from the Purchase Status master's `is_active` rows (never hardcoded —
    // see useMasterOptions.ts), applied once as soon as the master data
    // loads (matches the same one-time-default pattern the Item Report page
    // uses for its own Purchase Status filter).
    const { options: purchaseStatusOptions } = usePurchaseStatusOptions({ includeUnassigned: true });
    const [purchaseStatus, setPurchaseStatus] = useState<string[]>([]);
    // License Numbers filter: the textarea draft vs. the applied (parsed, de-duplicated) list sent to the API.
    const [licenseNumbersInput, setLicenseNumbersInput] = useState('');
    const [licenseNumbers, setLicenseNumbers] = useState<string[]>([]);
    const applyLicenseNumbers = () => setLicenseNumbers(parseLicenseNumbers(licenseNumbersInput));
    const clearLicenseNumbers = () => { setLicenseNumbersInput(''); setLicenseNumbers([]); };
    const purchaseStatusDefaultApplied = useRef(false);
    useEffect(() => {
        if (!purchaseStatusDefaultApplied.current && purchaseStatusOptions.length > 0) {
            purchaseStatusDefaultApplied.current = true;
            setPurchaseStatus(purchaseStatusOptions.map(o => o.value));
        }
    }, [purchaseStatusOptions]);
    const [conditionModal, setConditionModal] = useState(null); // { licenseNumber, content }
    const [transferModal, setTransferModal] = useState(null); // { licenseNumber, content }
    const [issueModal, setIssueModal] = useState(null);
    const [noteModal, setNoteModal] = useState(null); // { licenseNumber, content }
    // Utilization planning panel (same component the licenses page uses).
    const [showPlanModal, setShowPlanModal] = useState(false);
    const [planLicense, setPlanLicense] = useState(null); // { id, number, balance }

    // The horizontal table scroller must remain the scrolling ancestor for
    // columns, while the page scrolls vertically in #main-content.  Measure
    // the navigation, notification banner, and each real header row, then pin
    // the cells (not a cloned table or spacer) at cumulative offsets.  This
    // avoids the browser treating a multi-row <thead> as independently sticky
    // tiers, and keeps the stack correct when either banner wraps on mobile.
    useLayoutEffect(() => {
        const navigation = document.querySelector<HTMLElement>('.top-nav');
        const stacks = Array.from(document.querySelectorAll<HTMLElement>('[data-item-pivot-sticky-stack]'));
        if (!navigation || stacks.length === 0) return;

        const sync = () => stacks.forEach((stack) => {
            const banner = stack.querySelector<HTMLElement>('[data-item-pivot-notification]');
            const rows = Array.from(stack.querySelectorAll<HTMLTableRowElement>('[data-item-pivot-header-tier]'));
            if (!banner || rows.length === 0) return;
            const navigationHeight = navigation.getBoundingClientRect().height;
            const bannerHeight = banner.getBoundingClientRect().height;
            const scrollContainer = stack.querySelector<HTMLElement>('[data-item-pivot-scroll-container]');
            const scrollerTop = scrollContainer?.getBoundingClientRect().top ?? 0;
            let top = navigationHeight + bannerHeight - scrollerTop;
            stack.style.setProperty('--item-pivot-navigation-height', `${navigationHeight}px`);
            stack.style.setProperty('--item-pivot-notification-height', `${bannerHeight}px`);
            banner.style.top = `${navigationHeight}px`;
            rows.forEach((row, index) => {
                row.querySelectorAll<HTMLElement>('th').forEach((cell) => {
                    cell.style.position = 'sticky';
                    cell.style.top = `${top}px`;
                    cell.style.zIndex = String(40 - index);
                    // An opaque background prevents licence rows from
                    // bleeding through a tier while it is pinned.
                    // Only override background for rows without explicit color (item sub-headers).
                    if (!cell.style.backgroundColor || cell.style.backgroundColor === 'rgba(0, 0, 0, 0)') {
                        cell.style.backgroundColor = index === 0 ? '#f8fafc' : '#e2e8f0';
                    }
                });
                top += row.getBoundingClientRect().height;
            });
        });
        const observer = new ResizeObserver(sync);
        observer.observe(navigation);
        stacks.forEach(stack => stack.querySelectorAll<HTMLElement>('[data-item-pivot-notification], [data-item-pivot-header-tier]').forEach(el => observer.observe(el)));
        window.addEventListener('scroll', sync, true);
        sync();
        return () => { observer.disconnect(); window.removeEventListener('scroll', sync, true); };
    }, [reportData, activeNotification]);

    // Any overflow ancestor becomes the sticky containing block.  This page
    // uses the document for vertical scrolling, so allow this report's wide
    // table to use that same scrollport rather than trapping its headers in a
    // horizontal-only inner scroller.
    useLayoutEffect(() => {
        const main = document.getElementById('main-content');
        if (!main) return;
        const previousOverflowX = main.style.overflowX;
        const previousOverflowY = main.style.overflowY;
        main.style.overflowX = 'visible';
        main.style.overflowY = 'visible';
        return () => { main.style.overflowX = previousOverflowX; main.style.overflowY = previousOverflowY; };
    }, []);

    // AbortController ref — cancels the previous in-flight loadReport request
    // when a new one starts, preventing stale responses from overwriting fresh data.
    const reportAbortRef = useRef<AbortController | null>(null);

    // Compact Scroll Mode — one flag per notification-group table (each group
    // renders its own independently-scrollable pivot table), keyed by that
    // group's key. Derived live from each table's scrollLeft — never written
    // anywhere else, so it always reflects the table's actual scroll position
    // and needs no reset/cleanup of its own.
    const [compactScrollGroups, setCompactScrollGroups] = useState<Record<string, boolean>>({});
    const handlePivotTableScroll = useCallback((groupKey: string) => (e: React.UIEvent<HTMLDivElement>) => {
        const isScrolled = e.currentTarget.scrollLeft > 0;
        setCompactScrollGroups(prev => (prev[groupKey] === isScrolled ? prev : {...prev, [groupKey]: isScrolled}));
    }, []);
    const pivotGroupKeys = Object.keys(reportData?.licenses_by_norm_notification?.[activeNormTab] || {});
    const { makeRef: makeFrozenColRef, offsets: frozenColOffsets } = useFrozenColumnOffsets(pivotGroupKeys);

    useEffect(() => {
        loadAvailableNorms();
    }, []);

    const loadAvailableNorms = async () => {
        try {
            // Fetch only the list of norm classes (lightweight endpoint)
            let url = `item-pivot/available-norms/`;
            const response = await api.get(url);

            const norms = response.data || [];
            // Response is now array of {norm_class, description} objects
            setAvailableNorms(Array.isArray(norms) ? norms : []);

            // Don't automatically set first norm as active - wait for user click
        } catch (error) {
            setAvailableNorms([]);
        }
    };

    const loadReport = useCallback(async (normClass) => {
        if (!normClass) return;

        // Cancel any in-flight request for this report — prevents the classic
        // "stale response overwrites fresh data" race condition where a slow
        // first request resolves after a faster second one and resets the table.
        if (reportAbortRef.current) {
            reportAbortRef.current.abort();
        }
        const controller = new AbortController();
        reportAbortRef.current = controller;

        setLoading(true);
        try {
            const response = await api.get(buildItemPivotReportPath({
                format: "json",
                normClass,
                selectedCompanies,
                excludeCompanies,
                minBalance: debouncedMinBalance,
                licenseStatus,
                expiryDateFrom,
                expiryDateTo,
                purchaseStatus,
                licenseNumbers,
            }), { signal: controller.signal });

            // Only commit state if this request was not superseded
            if (!controller.signal.aborted) {
                setReportData(response.data);
                setActiveNotification('total');
            }
        } catch (error) {
            // Axios names aborted requests 'CanceledError'; ignore them silently
            if (
                error?.name === 'CanceledError' ||
                error?.code === 'ERR_CANCELED' ||
                controller.signal.aborted
            ) {
                return;
            }
            toast.error(error?.response?.data?.error || 'Failed to load report. Please try again.');
            setReportData(null);
        } finally {
            if (!controller.signal.aborted) {
                setLoading(false);
            }
        }
    }, [selectedCompanies, excludeCompanies, debouncedMinBalance, licenseStatus, expiryDateFrom, expiryDateTo, purchaseStatus, licenseNumbers]);

    // Load report when active norm tab changes or filters change
    useEffect(() => {
        if (activeNormTab) {
            loadReport(activeNormTab);
        }
    }, [activeNormTab, loadReport]);
    // The records dialog (UnattributedRecords) asks for a reload after it maps documents.
    useEffect(() => {
        const reload = () => { if (activeNormTab) loadReport(activeNormTab); };
        window.addEventListener('item-pivot-reload', reload);
        return () => window.removeEventListener('item-pivot-reload', reload);
    }, [activeNormTab, loadReport]);

    const handleUpdateBalance = async () => {
        const statusText = licenseStatus === 'active' ? 'active' : licenseStatus === 'inactive' ? 'inactive' : 'all';

        try {
            // Trigger the update task with current license status filter (no confirmation, runs in background)
            const response = await api.post('item-pivot/update-balance/', {
                license_status: licenseStatus
            });
            const taskId = response.data.task_id;
            if (!taskId) {
                toast.error('Balance update did not return a task id.');
                return;
            }

            // Show immediate toast notification
            toast.info(`Balance update started for ${statusText} licenses. You'll be notified when complete.`, {
                duration: 5000
            });

            // Start polling for status in background
            pollUpdateStatus(taskId);
        } catch (error) {
            toast.error('Failed to start balance update. Please try again.');
        }
    };

    const pollUpdateStatus = async (taskId) => {
        try {
            const response = await api.get(`item-pivot/task-status/${taskId}/`);
            const { state, result } = response.data;

            if (state === 'SUCCESS') {
                // Show success notification
                const updatedCount = toFiniteNumber(result?.updated, 0);
                const elapsedSeconds = toFiniteNumber(result?.elapsed_seconds, 0);
                toast.success(
                    `Balance update completed! Updated ${updatedCount} licenses in ${elapsedSeconds.toFixed(1)}s`,
                    { duration: 6000 }
                );

                // Reload the report if a norm is active
                if (activeNormTab) {
                    loadReport(activeNormTab);
                }
            } else if (state === 'FAILURE') {
                toast.error('Balance update failed. Please try again.');
            } else {
                // Continue polling every 2 seconds
                setTimeout(() => pollUpdateStatus(taskId), 2000);
            }
        } catch (error) {
            // Silently fail polling errors (task might still be running)
            console.error('Polling error:', error);
        }
    };

    const handleExport = async () => {
        setDownloading(true);
        try {
            await openAuthedFile(buildItemPivotReportPath({
                format: "excel",
                normClass: activeNormTab,
                selectedCompanies,
                excludeCompanies,
                minBalance: debouncedMinBalance,
                licenseStatus,
                expiryDateFrom,
                expiryDateTo,
                purchaseStatus,
                licenseNumbers,
            }), "item_pivot_report.xlsx");
        } catch (error) {
            toast.error(error?.response?.data?.error || 'Failed to download report. Please try again.');
        } finally {
            setDownloading(false);
        }
    };

    const handleCanonicalReplan = (license) => {
        // Reuse the established planning panel: it owns the corrected Auto
        // Plan mutation, loading state, cache refresh, and error handling.
        setPlanLicense({ id: license.license_id, number: license.license_number, balance: Number(license.balance_cif || 0) });
        setShowPlanModal(true);
    };
    const handleCanonicalCondition = (license) => setConditionModal({ licenseNumber: license.license_number, content: license.condition_sheet });
    const handleCanonicalTransfer = (license) => setTransferModal({ licenseNumber: license.license_number, content: license.latest_transfer });
    const handleCanonicalIssue = (license) => setIssueModal({
        ...license,
        issues: (license.issues || []).filter(isPositivePivotIssue),
    });
    const clearExceptionFilter = () => setSearchParams((current) => { const next = new URLSearchParams(current); ['item', 'exception', 'exceptions_only'].forEach(key => next.delete(key)); return next; });
    useEffect(() => {
        if (reportView === 'matrix' && searchParams.get('item')) document.getElementById(`pivot-item-${searchParams.get('item')}`)?.scrollIntoView({behavior: 'smooth', block: 'nearest', inline: 'center'});
    }, [reportView, searchParams]);

    const handleCompanyChange = (values) => {
        setSelectedCompanies(values || []);
    };

    const handleExcludeCompanyChange = (values) => {
        setExcludeCompanies(values || []);
    };

    const handleClearFilters = () => {
        setSelectedCompanies([]);
        setExcludeCompanies([]);
        setMinBalance(200);
        setLicenseStatus('active');
        setExpiryDateFrom('');
        setExpiryDateTo('');
        // Back to the master's active-status default, not a hardcoded list.
        setPurchaseStatus(purchaseStatusOptions.map(o => o.value));
        clearLicenseNumbers();
    };

    // Purchase Status is "active" only when it differs from the master's
    // full active-status default (order-independent).
    const isDefaultPurchaseStatus =
        purchaseStatus.length === purchaseStatusOptions.length &&
        purchaseStatusOptions.every(o => purchaseStatus.includes(o.value));
    const hasActiveFilters = selectedCompanies.length > 0 || excludeCompanies.length > 0 || minBalance !== 200 || licenseStatus !== 'active' || expiryDateFrom || expiryDateTo || !isDefaultPurchaseStatus || licenseNumbers.length > 0;

    const getTotalLicenseCount = () => {
        if (!reportData) return 0;
        let total = 0;
        Object.values(reportData.licenses_by_norm_notification || {}).forEach(notifications => {
            Object.values(notifications).forEach(licenses => {
                total += licenses.length;
            });
        });
        return total;
    };

    const getTotalNotificationCount = () => {
        if (!reportData) return 0;
        let total = 0;
        Object.values(reportData.licenses_by_norm_notification || {}).forEach(notifications => {
            total += Object.keys(notifications).length;
        });
        return total;
    };

    return (
        <div className="min-h-screen bg-background">
            {/* Sticky PageHeader wrapper for large report */}
            <div className="sticky top-0 z-10 border-b border-border bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/85">
                <PageHeader
                    pretitle={
                        <>
                            <a
                                href="/"
                                onClick={(e) => { e.preventDefault(); navigate('/'); }}
                                className="text-inherit no-underline hover:underline"
                            >
                                Home
                            </a>
                            <span className="mx-1.5 opacity-50">/</span>
                            <span>Reports</span>
                            <span className="mx-1.5 opacity-50">/</span>
                            <span>Item Pivot Report</span>
                        </>
                    }
                    title="Item Pivot Report"
                    description={
                        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
                            {reportData && (
                                <span className="inline-flex items-center gap-1">
                                    <CalendarDays className="size-3.5" aria-hidden="true" />
                                    {reportData.report_date}
                                </span>
                            )}
                            <span className="inline-flex items-center gap-1">
                                <Tag className="size-3.5" aria-hidden="true" />
                                Active Norm:
                                <span className="font-semibold text-foreground">{activeNormTab || 'None'}</span>
                            </span>
                            {reportData && (
                                <>
                                    <span className="inline-flex items-center gap-1">
                                        <Bell className="size-3.5" aria-hidden="true" />
                                        {getTotalNotificationCount()} Notifications
                                    </span>
                                    <span className="inline-flex items-center gap-1">
                                        <FileText className="size-3.5" aria-hidden="true" />
                                        {getTotalLicenseCount()} Licenses
                                    </span>
                                </>
                            )}
                        </div>
                    }
                    actions={
                        <>
                            <Button variant="ghost" size="sm" onClick={() => setFiltersCollapsed(!filtersCollapsed)} title={`${filtersCollapsed ? 'Show' : 'Hide'} filters`}>
                                <Filter className="size-4" />
                                <span className="hidden sm:inline">{filtersCollapsed ? 'Show' : 'Hide'} Filters</span>
                                {hasActiveFilters && <Badge variant="secondary" className="ml-1">Active</Badge>}
                            </Button>
                            <Button
                                variant="outline"
                                size="sm"
                                onClick={handleUpdateBalance}
                                title="Update balance_cif, is_active, is_expired, and restrictions. Runs in background."
                            >
                                <RefreshCw className="size-3.5" />
                                <span className="hidden sm:inline">Update Balance</span>
                                <span className="sm:hidden">Update</span>
                            </Button>
                            <Button variant="outline" size="sm" onClick={handleExport} disabled={downloading} title="Export to Excel">
                                {downloading ? <Loader2 className="size-3.5 animate-spin" /> : <FileSpreadsheet className="size-3.5" />}
                                <span className="hidden sm:inline">{downloading ? "Generating…" : "Excel"}</span>
                                <span className="sm:hidden">{downloading ? "…" : "Export"}</span>
                            </Button>
                        </>
                    }
                />
            </div>

            {/* Filters Section */}
            {!filtersCollapsed && (
                <ItemPivotFilters
                    minBalance={minBalance} setMinBalance={setMinBalance}
                    licenseStatus={licenseStatus} setLicenseStatus={setLicenseStatus}
                    purchaseStatus={purchaseStatus} setPurchaseStatus={setPurchaseStatus}
                    purchaseStatusOptions={purchaseStatusOptions}
                    expiryDateFrom={expiryDateFrom} setExpiryDateFrom={setExpiryDateFrom}
                    expiryDateTo={expiryDateTo} setExpiryDateTo={setExpiryDateTo}
                    selectedCompanies={selectedCompanies} handleCompanyChange={handleCompanyChange}
                    excludeCompanies={excludeCompanies} handleExcludeCompanyChange={handleExcludeCompanyChange}
                    hasActiveFilters={hasActiveFilters} handleClearFilters={handleClearFilters}
                    isDefaultPurchaseStatus={isDefaultPurchaseStatus}
                    licenseNumbersInput={licenseNumbersInput} setLicenseNumbersInput={setLicenseNumbersInput}
                    appliedLicenseNumbers={licenseNumbers}
                    onApplyLicenseNumbers={applyLicenseNumbers} onClearLicenseNumbers={clearLicenseNumbers}
                />
            )}

            {/* Active Filters Display */}
            <ItemPivotReportActiveFiltersDisplay
                filters={{
                    selectedCompanies,
                    excludeCompanies,
                    minBalance: debouncedMinBalance,
                    licenseStatus,
                    expiryDateFrom,
                    expiryDateTo,
                    purchaseStatus,
                    licenseNumbers,
                }}
                onRemoveFilter={(key) => {
                    switch (key) {
                        case 'selectedCompanies': setSelectedCompanies([]); break;
                        case 'excludeCompanies': setExcludeCompanies([]); break;
                        case 'minBalance': setMinBalance(200); break;
                        case 'licenseStatus': setLicenseStatus('active'); break;
                        case 'expiryDateFrom': setExpiryDateFrom(''); break;
                        case 'expiryDateTo': setExpiryDateTo(''); break;
                        case 'purchaseStatus': setPurchaseStatus(purchaseStatusOptions.map(o => o.value)); break;
                        case 'licenseNumbers': clearLicenseNumbers(); break;
                    }
                }}
                onClearAll={handleClearFilters}
                purchaseStatusOptions={purchaseStatusOptions}
            />
            <LicenseNumberFilterNotice summary={licenseNumbers.length ? reportData?.license_number_filter : null} />

            {/* Norm Tabs — redesigned */}
            <NormCardGrid
                availableNorms={availableNorms}
                activeNormTab={activeNormTab}
                setActiveNormTab={setActiveNormTab}
                setReportData={setReportData}
                loading={loading}
            />

            {/* Report Tables - Only show active norm (classic pivot) */}
            <div>
                    {/* Empty state: norms exist but none selected */}
                    {!activeNormTab && !loading && availableNorms.length > 0 && (
                        <div className="flex flex-col items-center justify-center gap-3 rounded-xl border border-dashed border-border py-8 text-center sm:gap-4 sm:py-12 md:py-16">
                            <div className="flex size-12 items-center justify-center rounded-2xl bg-primary/10 sm:size-14 md:size-16">
                                <Tag className="size-6 text-primary sm:size-7 md:size-8" />
                            </div>
                            <div>
                                <p className="text-sm font-bold text-foreground sm:text-base">Select a Norm to View Report</p>
                                <p className="mt-0.5 text-xs text-muted-foreground sm:mt-1 sm:text-[12.5px]">Click any norm card above to load license data for that SION norm class</p>
                            </div>
                            {availableNorms.length > 0 && (
                                <div className="flex flex-wrap justify-center gap-1.5 mt-1">
                                    {availableNorms.slice(0, 5).map((n) => (
                                        <button key={n.norm_class || n} type="button"
                                            onClick={() => { setReportData(null); setActiveNormTab(n.norm_class || n); }}
                                            className="rounded-lg px-2.5 py-1 text-xs font-bold transition-colors hover:opacity-90 sm:px-3"
                                            style={{ background: ['E1','E5','E126','E132'].includes(n.norm_class || n) ? 'var(--tb-success-soft)' : 'var(--tb-brand-50)', color: ['E1','E5','E126','E132'].includes(n.norm_class || n) ? 'var(--tb-success-text)' : 'var(--tb-brand)', border: '1px solid' }}>
                                            {n.norm_class || n}
                                        </button>
                                    ))}
                                    {availableNorms.length > 5 && <span className="self-center text-[10px] text-muted-foreground sm:text-[11px]">+{availableNorms.length - 5} more</span>}
                                </div>
                            )}
                        </div>
                    )}

                    {/* Loading state */}
                    {loading && activeNormTab && (
                        <div className="mb-4 flex flex-col items-center justify-center gap-3 rounded-xl border border-border bg-card py-8 text-center shadow-sm sm:py-10 md:py-14">
                            <div className="flex size-12 items-center justify-center rounded-full bg-primary/10 sm:size-13 md:size-14">
                                <Loader2 className="size-6 animate-spin text-primary sm:size-6.5 md:size-7" />
                            </div>
                            <div>
                                <p className="text-sm font-semibold text-foreground sm:text-base">Loading {activeNormTab} Report…</p>
                                <p className="mt-0.5 text-xs text-muted-foreground sm:text-[12.5px]">Fetching license data for this norm</p>
                            </div>
                        </div>
                    )}

                    {/* No data message after loading */}
                    {!loading && activeNormTab && reportData?.licenses_by_norm_notification && (!reportData?.licenses_by_norm_notification?.[activeNormTab] || Object.keys(reportData?.licenses_by_norm_notification?.[activeNormTab] || {}).length === 0) && (
                        <div className="mb-4 flex flex-col items-center justify-center gap-3 rounded-xl border border-border bg-card py-8 text-center shadow-sm sm:py-10 md:py-12">
                            <Inbox className="size-8 opacity-20 sm:size-9 md:size-10" aria-hidden="true" />
                            <div>
                                <p className="text-sm font-semibold text-foreground sm:text-base">No licenses found for <span className="text-primary">{activeNormTab}</span></p>
                                <p className="mt-0.5 text-xs text-muted-foreground sm:text-[12.5px]">Try adjusting your filters — e.g. increase minimum balance or change purchase status.</p>
                            </div>
                            {hasActiveFilters && (
                                <Button variant="outline" size="sm" onClick={handleClearFilters}>
                                    <XCircle className="size-4" />
                                    Clear Filters
                                </Button>
                            )}
                        </div>
                    )}

                    {!loading && activeNormTab && Array.isArray(reportData?.groups) && (
                        reportData.groups.length ? <>{/* Total first; each notification keeps its concise license, matrix, and item views together. */}<div className="mb-4 flex flex-wrap gap-1 border-b pb-2"><Button variant={activeNotification === 'total' ? 'default' : 'ghost'} size="sm" onClick={() => setActiveNotification('total')}>Total Summary</Button>{reportData.groups.map((group: any) => { const tabId = `${group.notification_number}:${group.purchase_status?.id ?? group.purchase_status?.name ?? ''}`; return <Button key={tabId} variant={activeNotification === tabId ? 'default' : 'ghost'} size="sm" onClick={() => setActiveNotification(tabId)}>Notification {group.notification_number} · {group.purchase_status?.name || 'UNASSIGNED'} ({group.license_count})</Button>; })}</div>{activeNotification === 'total' ? <><FioriSummary summary={reportData.global_summary || reportData.summary} groups={[]} grandTotal={reportData.grand_total?.license_count ? reportData.grand_total : null} />{activeNormTab === 'C969' && reportData.c969_entitlement && <C969EntitlementTable data={reportData.c969_entitlement} licenceCount={reportData.grand_total?.license_count} />}</> : reportData.groups.filter((group: any) => `${group.notification_number}:${group.purchase_status?.id ?? group.purchase_status?.name ?? ''}` === activeNotification).map((group: any) => <div key={activeNotification} className="space-y-4"><NotificationLicenseSummary group={group} /><CanonicalPivot groups={[group]} onCondition={handleCanonicalCondition} onTransfer={handleCanonicalTransfer} onReplan={handleCanonicalReplan} onIssue={handleCanonicalIssue} selectedItem={searchParams.get('item')} exceptionOnly={searchParams.get('exceptions_only') === '1'} /><ItemPivotGroups licences={group.licenses} norm={activeNormTab} /><FioriSummary summary={{}} groups={[group]} grandTotal={null} showCards={false} showGrandTotal={false} /></div>)}{searchParams.get('exceptions_only') && <Button className="mt-3" variant="outline" size="sm" onClick={clearExceptionFilter}>Clear Exception Filter</Button>}</> : (
                            <div className="rounded-xl border border-border bg-card py-8 text-center text-muted-foreground sm:py-10 md:py-12">No licences match the selected filters.</div>
                        )
                    )}

                    {/* Show report data */}
                    {!loading && activeNormTab && !Array.isArray(reportData?.groups) && reportData?.licenses_by_norm_notification?.[activeNormTab] && Object.keys(reportData?.licenses_by_norm_notification?.[activeNormTab] || {}).length > 0 && (
                        <div>
                            {/* Notifications within active norm */}
                            {(Object.entries(reportData?.licenses_by_norm_notification?.[activeNormTab] || {}) as [string, any][]).sort().map(([groupKey, licenses]: [string, any]) => {
                                // Backend-computed grand totals for this (norm, notification)
                                // group — the footer TOTAL row reads these directly instead of
                                // reducing `licenses` itself (Phase 2B.2A; see
                                // docs/architecture/ITEM_PIVOT_DISPLAY_DATASET_DESIGN.md).
                                const groupTotals = reportData?.notification_totals?.[activeNormTab]?.[groupKey] || {};
                                // Group key is "<Purchase Status> — <notification>" (see backend).
                                // Split it so the table header shows purchase status as a chip
                                // and the notification on its own.
                                const emIdx = groupKey.indexOf(' — ');
                                const psLabel = emIdx >= 0 ? groupKey.slice(0, emIdx) : (licenses[0]?.purchase_status_label || '');
                                const notification = emIdx >= 0 ? groupKey.slice(emIdx + 3) : groupKey;
                                // Per-group item filter: only render columns for items that have
                                // actual data (import qty, balance, or plan) in THIS notification
                                // group. Using the global reportData.items list would cause every
                                // possible E1/E5 item to appear as an empty column even when no
                                // license in this group planned or imported it.
                                const groupItems = (reportData.items as any[]).filter((item: any) => {
                                    if (!item.name) return false;
                                    return (licenses as any[]).some((license: any) => {
                                        const d = license.items?.[item.name] || {};
                                        return (
                                            (d.quantity ?? 0) > 0 ||
                                            (d.available_quantity ?? 0) > 0 ||
                                            (d.plan_quantity ?? 0) > 0 ||
                                            (d.plan_cif ?? 0) > 0
                                        );
                                    });
                                });
                                const isCompact = !!compactScrollGroups[groupKey];
                                // Fallback offsets (used only for the very first paint, before
                                // the ref-measured real widths land) — approximate, never relied
                                // on once `useFrozenColumnOffsets` has measured actual layout.
                                const frozenOffsets = frozenColOffsets[groupKey] || {dfia: 60, expiry: 210, balance: 310};
                                const dfiaLeft = `${frozenOffsets.dfia}px`;
                                const expiryLeft = `${frozenOffsets.expiry}px`;
                                const balanceLeft = `${frozenOffsets.balance}px`;
                                return (
                                <div key={`${activeNormTab}-${groupKey}`} className="mb-4">
                                    <Card data-item-pivot-sticky-stack>
                                        <CardHeader data-item-pivot-notification
                                            className="sticky top-0 z-30 flex flex-col gap-3 text-primary-foreground shadow-sm sm:flex-row sm:items-center sm:justify-between"
                                            style={{background: 'linear-gradient(135deg, var(--tb-brand), var(--tb-brand-hover))'}}>
                                            <div className="min-w-0 flex-1">
                                                <h5 className="mb-1 flex flex-wrap items-center gap-2 font-semibold">
                                                    <Bell className="size-4 shrink-0" aria-hidden="true" />
                                                    <span className="truncate">Notification {notification}</span>
                                                    {notification === 'Unknown' && (
                                                        <span className="chip chip-warning ml-0"
                                                              title="Notification number is blank or missing">
                                                            <TriangleAlert className="size-3.5" aria-hidden="true" />
                                                            <span className="hidden xs:inline">Missing</span>
                                                        </span>
                                                    )}
                                                    {psLabel && (
                                                        <span className="chip chip-info ml-0 whitespace-nowrap" title="Purchase status">
                                                            {psLabel}
                                                        </span>
                                                    )}
                                                </h5>
                                                <small className="opacity-75">
                                                    {licenses.length} License{licenses.length !== 1 ? 's' : ''}
                                                </small>
                                            </div>
                                            <span className="chip chip-neutral shrink-0">{licenses.length}</span>
                                        </CardHeader>
                                        <CardContent className="p-0">
                                            <div className="overflow-x-auto" onScroll={handlePivotTableScroll(groupKey)} data-testid="pivot-scroll-container" data-item-pivot-scroll-container>
                                                <table className="table table-hover table-sm table-bordered mb-0"
                                                       style={{tableLayout: 'auto', minWidth: '960px'}}>
                                                    <thead style={{ position: 'sticky', top: 0, zIndex: 10 }}>
                                                    <tr data-item-pivot-header-tier className="table-light">
                                                        <th ref={makeFrozenColRef(groupKey, 'srNo')} scope="col" className="text-center" style={{
                                                            position: 'sticky',
                                                            left: 0,
                                                            zIndex: 11,
                                                            backgroundColor: 'var(--tb-sunken)',
                                                            minWidth: '60px'
                                                        }}>Sr No
                                                        </th>
                                                        <th ref={makeFrozenColRef(groupKey, 'dfia')} scope="col" style={{
                                                            position: 'sticky',
                                                            left: dfiaLeft,
                                                            zIndex: 11,
                                                            backgroundColor: 'var(--tb-sunken)',
                                                            minWidth: '120px'
                                                        }}>DFIA No
                                                        </th>
                                                        <th ref={makeFrozenColRef(groupKey, 'expiry')} scope="col" style={{
                                                            position: 'sticky',
                                                            left: expiryLeft,
                                                            zIndex: 11,
                                                            backgroundColor: 'var(--tb-sunken)',
                                                            minWidth: '100px'
                                                        }}>Expiry Dt
                                                        </th>
                                                        {!isCompact && (<>
                                                        <th scope="col" style={{minWidth: '150px'}}>Exporter
                                                        </th>
                                                        <th scope="col" className="text-right" style={{minWidth: '100px'}}>Total CIF
                                                        </th>
                                                        <th scope="col" className="text-right" style={{minWidth: '100px'}}>Debited CIF
                                                        </th>
                                                        <th scope="col" className="text-right" style={{minWidth: '100px'}}>Alloted CIF
                                                        </th>
                                                        <th scope="col" className="text-right" style={{minWidth: '100px'}}>Remaining CIF
                                                        </th>
                                                        </>)}
                                                        <th scope="col" className="text-right" style={{
                                                            position: 'sticky',
                                                            left: balanceLeft,
                                                            zIndex: 11,
                                                            backgroundColor: 'var(--tb-sunken)',
                                                            minWidth: '110px',
                                                            boxShadow: '3px 0 8px rgba(0,0,0,0.15)',
                                                            borderRight: '2px solid var(--tb-border)'
                                                        }}>Balance CIF
                                                        </th>
                                                        {/* DFIA Dt / Notif No temporarily hidden
                                                        <th style={{ minWidth: '100px' }}>DFIA Dt</th>
                                                        <th style={{ minWidth: '120px' }}>Notif No</th>
                                                        */}
                                                        {groupItems.map((item, itemIdx) => {
                                                            // Sub-cols per item: HSN, Description, Total, Allotted,
                                                            // Debited, Balance, Plan Qty, Plan CIF
                                                            // + 2 optional restriction cols when applicable
                                                            // + 1 optional RUTILE-specific Unit Price.
                                                            const isRutile = item.name === 'RUTILE - A3627';
                                                            const colSpan = 8
                                                                + (item.has_restriction ? 2 : 0)
                                                                + (isRutile ? 1 : 0);
                                                            return (
                                                                <th scope="col" key={`${item.id}-qty`} colSpan={colSpan}
                                                                    className="text-center"
                                                                    style={{minWidth: '200px', backgroundColor: itemBgColor(itemIdx)}}>
                                                                    <Package className="size-4" aria-hidden="true" />
                                                                    {item.name}
                                                                </th>
                                                            );
                                                        })}
                                                    </tr>
                                                    <tr data-item-pivot-header-tier className="table-secondary">
                                                        <th scope="col" style={{
                                                            position: 'sticky',
                                                            left: 0,
                                                            zIndex: 11,
                                                            backgroundColor: 'var(--tb-border)'
                                                        }}></th>
                                                        <th scope="col" style={{
                                                            position: 'sticky',
                                                            left: dfiaLeft,
                                                            zIndex: 11,
                                                            backgroundColor: 'var(--tb-border)'
                                                        }}></th>
                                                        <th scope="col" style={{
                                                            position: 'sticky',
                                                            left: expiryLeft,
                                                            zIndex: 11,
                                                            backgroundColor: 'var(--tb-border)'
                                                        }}></th>
                                                        {!isCompact && (<>
                                                        <th scope="col" style={{backgroundColor: 'var(--tb-border)'}}></th>
                                                        <th scope="col" style={{backgroundColor: 'var(--tb-border)'}}></th>
                                                        <th scope="col" style={{backgroundColor: 'var(--tb-border)'}}></th>
                                                        <th scope="col" style={{backgroundColor: 'var(--tb-border)'}}></th>
                                                        <th scope="col" style={{backgroundColor: 'var(--tb-border)'}}></th>
                                                        </>)}
                                                        <th scope="col" style={{
                                                            position: 'sticky',
                                                            left: balanceLeft,
                                                            zIndex: 11,
                                                            backgroundColor: 'var(--tb-border)',
                                                            boxShadow: '3px 0 8px rgba(0,0,0,0.15)',
                                                            borderRight: '2px solid var(--tb-border)'
                                                        }}></th>
                                                        {/* DFIA Dt / Notif No spacers temporarily hidden */}
                                                        {groupItems.map(item => (
                                                            <React.Fragment key={`${item.id}-headers`}>
                                                                <th scope="col" style={{minWidth: '90px', fontSize: 13.5}}>HSN
                                                                    Code
                                                                </th>
                                                                <th scope="col" style={{
                                                                    minWidth: '150px',
                                                                    fontSize: 13.5
                                                                }}>Description
                                                                </th>
                                                                <th scope="col" className="text-right" style={{
                                                                    minWidth: '90px',
                                                                    fontSize: 13.5
                                                                }}>Total QTY
                                                                </th>
                                                                <th scope="col" className="text-right" style={{
                                                                    minWidth: '100px',
                                                                    fontSize: 13.5
                                                                }}>Allotted QTY
                                                                </th>
                                                                <th scope="col" className="text-right" style={{
                                                                    minWidth: '100px',
                                                                    fontSize: 13.5
                                                                }}>Debited QTY
                                                                </th>
                                                                <th scope="col" className="text-right" style={{
                                                                    minWidth: '110px',
                                                                    fontSize: 13.5
                                                                }}>Balance QTY
                                                                </th>
                                                                {item.has_restriction && (
                                                                    <>
                                                                        <th scope="col" className="text-center" style={{
                                                                            minWidth: '90px',
                                                                            fontSize: 13.5
                                                                        }}>Restriction %
                                                                        </th>
                                                                        <th scope="col" className="text-right" style={{
                                                                            minWidth: '120px',
                                                                            fontSize: 13.5
                                                                        }}>Restriction Val
                                                                        </th>
                                                                    </>
                                                                )}
                                                                {/* Manual plan when present, else norm unit price / planned CIF */}
                                                                <th scope="col" className="text-right" style={{ minWidth: '110px', fontSize: 13.5 }}>Plan Qty</th>
                                                                <th scope="col" className="text-right" style={{ minWidth: '110px', fontSize: 13.5 }}>Remaining CIF</th>
                                                                {item.name === 'RUTILE - A3627' && (
                                                                    <th scope="col" className="text-right" style={{
                                                                        minWidth: '100px',
                                                                        fontSize: 13.5
                                                                    }}>Unit Price (RUTILE)
                                                                    </th>
                                                                )}
                                                            </React.Fragment>
                                                        ))}
                                                    </tr>
                                                    </thead>
                                                    <tbody>
                                                    {licenses.map((license, idx) => (
                                                        <React.Fragment key={license.license_number}>
                                                        <tr className="align-middle">
                                                            <td className="text-center font-bold" style={{
                                                                position: 'sticky',
                                                                left: 0,
                                                                zIndex: 1,
                                                                backgroundColor: 'var(--tb-card-bg)'
                                                            }}>{idx + 1}</td>
                                                            <td className="text-nowrap" style={{
                                                                position: 'sticky',
                                                                left: dfiaLeft,
                                                                zIndex: 1,
                                                                backgroundColor: 'var(--tb-card-bg)'
                                                            }}>
                                                                <div className="flex items-center gap-2" style={{ flexWrap: 'nowrap' }}>
                                                                    <div>
                                                                        {(license.has_tl || license.has_copy) ? (
                                                                            <a
                                                                                href="#"
                                                                                title="Open DFIA documents in a new tab"
                                                                                onClick={async (e) => {
                                                                                    e.preventDefault();
                                                                                    e.stopPropagation();
                                                                                    try {
                                                                                        await openAuthedFile(`licenses/${license.id}/merged-documents/`);
                                                                                    } catch {
                                                                                        toast.error('Failed to open DFIA documents');
                                                                                    }
                                                                                }}
                                                                                className="cursor-pointer whitespace-nowrap font-semibold text-primary underline"
                                                                            >
                                                                                {license.license_number}
                                                                            </a>
                                                                        ) : (
                                                                            <span className="font-semibold">{license.license_number}</span>
                                                                        )}
                                                                        <div className="mt-1">
                                                                            <PurchaseStatusBadge
                                                                                code={license.purchase_status_code}
                                                                                label={license.purchase_status_label}
                                                                            />
                                                                        </div>
                                                                    </div>
                                                                    {/* Condition / Transfer / Note — one vertical, centered column of
                                                                        buttons that open their content in a modal (saves row width). */}
                                                                    {(
                                                                        <div className="flex flex-col items-stretch justify-center gap-1" style={{ minWidth: 96 }}>
                                                                            {license.condition_sheet && (
                                                                                <button
                                                                                    type="button"
                                                                                    title="View condition sheet"
                                                                                    onClick={(e) => { e.preventDefault(); e.stopPropagation(); setConditionModal({ licenseNumber: license.license_number, content: license.condition_sheet }); }}
                                                                                    style={{ ...ACTION_PILL_BASE, color: 'var(--tb-warning-text)', backgroundColor: 'var(--tb-warning-soft)', border: '1px solid var(--tb-warning-border, #FAC9A8)' }}
                                                                                >
                                                                                    <FileText className="size-3.5 shrink-0" aria-hidden="true" />
                                                                                    Condition
                                                                                </button>
                                                                            )}
                                                                            {license.latest_transfer && (
                                                                                <button
                                                                                    type="button"
                                                                                    title="View transfer status"
                                                                                    onClick={(e) => { e.preventDefault(); e.stopPropagation(); setTransferModal({ licenseNumber: license.license_number, content: license.latest_transfer }); }}
                                                                                    style={{ ...ACTION_PILL_BASE, color: 'var(--tb-info-text)', backgroundColor: 'var(--tb-info-soft)', border: '1px solid var(--tb-info-border, #BBD4ED)' }}
                                                                                >
                                                                                    <ArrowLeftRight className="size-3.5 shrink-0" aria-hidden="true" />
                                                                                    Transfer
                                                                                </button>
                                                                            )}
                                                                            {license.balance_report_notes && (
                                                                                <button
                                                                                    type="button"
                                                                                    title="View notes"
                                                                                    onClick={(e) => { e.preventDefault(); e.stopPropagation(); setNoteModal({ licenseNumber: license.license_number, content: license.balance_report_notes }); }}
                                                                                    style={{ ...ACTION_PILL_BASE, color: 'var(--tb-danger-text)', backgroundColor: 'var(--tb-danger-soft)', border: '1px solid var(--tb-danger-border, #F0B8B8)' }}
                                                                                >
                                                                                    <StickyNote className="size-3.5 shrink-0" aria-hidden="true" />
                                                                                    Note
                                                                                </button>
                                                                            )}
                                                                            <button
                                                                                type="button"
                                                                                title={license.plan_source === 'manual' ? 'Re-plan utilization (already planned)' : 'Plan utilization'}
                                                                                onClick={(e) => { e.preventDefault(); e.stopPropagation(); setPlanLicense({ id: license.id, number: license.license_number, balance: Number(license.balance_cif || 0) }); setShowPlanModal(true); }}
                                                                                style={{ ...ACTION_PILL_BASE, color: 'var(--tb-brand-active)', backgroundColor: 'var(--tb-brand-50)', border: '1px solid var(--tb-brand-100)' }}
                                                                            >
                                                                                <Target className="size-3.5 shrink-0" aria-hidden="true" />
                                                                                {license.plan_source === 'manual' ? 'Re Plan me' : 'Plan me'}
                                                                            </button>
                                                                        </div>)}
                                                                </div>
                                                            </td>
                                                            <td className="text-nowrap" style={{
                                                                position: 'sticky',
                                                                left: expiryLeft,
                                                                zIndex: 1,
                                                                backgroundColor: 'var(--tb-card-bg)'
                                                            }}>{formatDate(license.license_expiry_date)}</td>
                                                            {!isCompact && (<>
                                                            <td className="text-truncate" style={{maxWidth: '150px'}} title={license.exporter}>
                                                                {license.exporter}
                                                            </td>
                                                            <td className="text-right font-semibold">{license.total_cif.toFixed(2)}</td>
                                                            <td className="text-right font-semibold text-warning">{(license.debited_cif || 0).toFixed(2)}</td>
                                                            <td className="text-right font-semibold text-info">{(license.alloted_cif || 0).toFixed(2)}</td>
                                                            <td className="text-right font-semibold text-secondary">
                                                                {/* Planned CIF for this license — backend-computed sum of
                                                                    every item column's own effective planned CIF (manual
                                                                    plan when the product was manually planned, else
                                                                    norm-derived). See `total_effective_planned_cif` in
                                                                    item_pivot_report.py's `_build_license_row`. */}
                                                                {(license.total_effective_planned_cif || 0).toFixed(2)}
                                                            </td>
                                                            </>)}
                                                            <td className="text-right font-semibold text-success" style={{
                                                                position: 'sticky',
                                                                left: balanceLeft,
                                                                zIndex: 1,
                                                                backgroundColor: 'var(--tb-card-bg)',
                                                                boxShadow: '3px 0 8px rgba(0,0,0,0.15)',
                                                                borderRight: '2px solid var(--tb-border)'
                                                            }}>{license.balance_cif.toFixed(2)}</td>
                                                            {/* DFIA Dt / Notif No temporarily hidden
                                                            <td className="text-nowrap">{formatDate(license.license_date)}</td>
                                                            <td className="text-nowrap">{license.notification_number}</td>
                                                            */}
                                                            {groupItems.map((item, itemIdx) => {
                                                                const itemData = license.items[item.name] || {};
                                                                const hasData = itemData.quantity > 0;
                                                                // Verification data: the exact import item(s) behind this
                                                                // cell's plan lines (see item_pivot_report.py). The backend
                                                                // already merges every import item that's the SAME physical
                                                                // product (same HSN + normalized description) into one
                                                                // `planned_import_items` entry before this ever reaches the
                                                                // UI — so `plannedItems.length` is 1 in the overwhelming
                                                                // common case, rendered identically to before via
                                                                // `itemData.hs_code`/`description`/`*_quantity` (which
                                                                // resolve to that one merged entry). More than one entry
                                                                // here means genuinely DIFFERENT products share this
                                                                // item-name column (different HSN or description) — that
                                                                // is never merged into one value; each is listed
                                                                // separately, one aligned line per column, below.
                                                                const plannedItems = itemData.planned_import_items || [];
                                                                const hasMultiplePlannedItems = plannedItems.length > 1;
                                                                // Per-product: whether THIS product was manually planned
                                                                // (independent of every other product on this license).
                                                                // A product was manually planned when its plan_quantity or
                                                                // plan_cif is non-zero; otherwise show norm-derived values.
                                                                // Each item's cells share one background tint so the item's
                                                                // column group is visually distinct from its neighbours.
                                                                const itemBg = itemBgColor(itemIdx);
                                                                return (
                                                                    <React.Fragment
                                                                        key={`${license.license_number}-${item.id}`}>
                                                                        <td style={{backgroundColor: itemBg}}>
                                                                            {hasMultiplePlannedItems ? (
                                                                                <div className="d-flex flex-column gap-1">
                                                                                    <span
                                                                                        className="chip chip-neutral text-nowrap"
                                                                                        title={`${plannedItems.length} distinct products share this item — different HSN/description, so they couldn't be merged into one row`}
                                                                                    >
                                                                                        {plannedItems.length} items
                                                                                    </span>
                                                                                    <span className="text-nowrap">
                                                                                        {plannedItems.map((pit) => pit.hs_code || '-').join(', ')}
                                                                                    </span>
                                                                                </div>
                                                                            ) : (itemData.hs_code || '-')}
                                                                            {itemData.condition_type && (
                                                                                <ConditionBadge type={itemData.condition_type} size="xs" />
                                                                            )}
                                                                        </td>
                                                                        <td className="text-truncate"
                                                                            style={{maxWidth: '180px', backgroundColor: itemBg}}
                                                                            title={hasMultiplePlannedItems
                                                                                ? plannedItems.map((pit) => pit.description || '-').join(', ')
                                                                                : (itemData.description || '')}>
                                                                            {hasMultiplePlannedItems
                                                                                ? plannedItems.map((pit) => pit.description || '-').join(', ')
                                                                                : (itemData.description || '-')}
                                                                        </td>
                                                                        {/* Quantity/Allotted/Debited/Available are already
                                                                            summed across every distinct product sharing this
                                                                            cell by the backend (see _build_license_row in
                                                                            item_pivot_report.py) — unlike HSN/Description
                                                                            (strings, never merged), these numeric totals are
                                                                            unambiguous, so `itemData.*` is rendered as-is here
                                                                            with no per-product branching. */}
                                                                        <td className="text-right" style={{backgroundColor: itemBg}}>
                                                                            {itemData.quantity ? itemData.quantity.toFixed(3) : '-'}
                                                                        </td>
                                                                        <td className={cn('text-right', hasData && 'font-semibold text-primary')} style={{backgroundColor: itemBg}}>
                                                                            {itemData.allotted_quantity ? itemData.allotted_quantity.toFixed(3) : '-'}
                                                                        </td>
                                                                        <td className="text-right" style={{backgroundColor: itemBg, ...(hasData ? {color: 'var(--warning-color)'} : {})}}>
                                                                            {itemData.debited_quantity ? itemData.debited_quantity.toFixed(3) : '-'}
                                                                        </td>
                                                                        <td className={cn('text-right', hasData && 'text-success font-semibold')} style={{backgroundColor: itemBg}}>
                                                                            {itemData.available_quantity ? itemData.available_quantity.toFixed(3) : '-'}
                                                                        </td>
                                                                        {item.has_restriction && (
                                                                            <>
                                                                                <td className="text-center" style={{backgroundColor: itemBg}}>
                                                                                    {itemData.restriction !== null && itemData.restriction !== undefined ? (
                                                                                        <span
                                                                                            className="chip chip-info">{itemData.restriction}%</span>
                                                                                    ) : '-'}
                                                                                </td>
                                                                                <td className={cn('text-right', hasData && 'font-semibold')} style={{backgroundColor: itemBg}}>
                                                                                    {itemData.restriction_value ? itemData.restriction_value.toFixed(2) : '-'}
                                                                                </td>
                                                                            </>
                                                                        )}
                                                                        {/* Per-product plan: manual plan takes priority when
                                                                            this product was manually planned; fall back to
                                                                            norm-derived values otherwise. `plan_quantity`/
                                                                            `plan_cif`/`unit_price`/`planned_cif` are already
                                                                            cell-level totals for the WHOLE item-name column
                                                                            (see `row_data['items'][item_name]` in
                                                                            item_pivot_report.py — sourced independently of
                                                                            `planned_import_items`), so — exactly like the
                                                                            Excel export's equivalent column — there is no
                                                                            per-product branching here even when the cell
                                                                            has several genuinely distinct merged products. */}
                                                                        <td className="text-right" style={{backgroundColor: itemBg}}>
                                                                            {(Number(itemData.plan_quantity || 0) > 0 || Number(itemData.plan_cif || 0) > 0)
                                                                                ? Number(itemData.plan_quantity || 0).toFixed(3)
                                                                                : (itemData.unit_price != null ? Number(itemData.unit_price).toFixed(2) : '-')}
                                                                        </td>
                                                                        <td className={cn('text-right', hasData && 'font-semibold')} style={{backgroundColor: itemBg}}>
                                                                            {/* Value is the backend's single manual-vs-norm
                                                                                selection (`effective_planned_cif`) — the
                                                                                manual/hasManual check here is display-only
                                                                                (a manually-planned $0 CIF still shows "0.00",
                                                                                a norm-derived $0 shows "-"), not a re-derivation
                                                                                of which figure is authoritative. */}
                                                                            {(Number(itemData.plan_quantity || 0) > 0 || Number(itemData.plan_cif || 0) > 0)
                                                                                ? Number(itemData.effective_planned_cif || 0).toFixed(2)
                                                                                : (itemData.effective_planned_cif ? Number(itemData.effective_planned_cif).toFixed(2) : '-')}
                                                                        </td>
                                                                        {item.name === 'RUTILE - A3627' && (
                                                                            <td className={cn('text-right', hasData && 'font-semibold text-warning')} style={{backgroundColor: itemBg}}>
                                                                                {itemData.unit_price ? itemData.unit_price.toFixed(4) : '-'}
                                                                            </td>
                                                                        )}
                                                                    </React.Fragment>
                                                                );
                                                            })}
                                                        </tr>
                                                        {/* Notes & Latest Transfer now open from the Note / Transfer buttons
                                                            in the DFIA cell (see above) — bottom detail row removed. */}
                                                        </React.Fragment>
                                                    ))}
                                                    <tr className="table-warning font-bold" style={{
                                                        position: 'sticky',
                                                        bottom: 0,
                                                        backgroundColor: 'var(--warning-bg)'
                                                    }}>
                                                        <td className="text-uppercase" style={{
                                                            position: 'sticky',
                                                            left: 0,
                                                            zIndex: 1,
                                                            backgroundColor: 'var(--warning-bg)'
                                                        }} colSpan={3}>
                                                            <Calculator className="size-4" aria-hidden="true" />
                                                            TOTAL
                                                        </td>
                                                        {!isCompact && (<>
                                                        <td style={{backgroundColor: 'var(--warning-bg)'}}></td>
                                                        <td className="text-right text-primary" style={{backgroundColor: 'var(--warning-bg)'}}>
                                                            {(groupTotals.total_cif || 0).toFixed(2)}
                                                        </td>
                                                        <td className="text-right text-warning" style={{backgroundColor: 'var(--warning-bg)'}}>
                                                            {(groupTotals.debited_cif || 0).toFixed(2)}
                                                        </td>
                                                        <td className="text-right text-info" style={{backgroundColor: 'var(--warning-bg)'}}>
                                                            {(groupTotals.alloted_cif || 0).toFixed(2)}
                                                        </td>
                                                        <td className="text-right text-secondary" style={{backgroundColor: 'var(--warning-bg)'}}>
                                                            {(groupTotals.total_effective_planned_cif || 0).toFixed(2)}
                                                        </td>
                                                        </>)}
                                                        <td className="text-right text-success" style={{
                                                            position: 'sticky',
                                                            left: balanceLeft,
                                                            zIndex: 1,
                                                            backgroundColor: 'var(--warning-bg)',
                                                            boxShadow: '3px 0 8px rgba(0,0,0,0.15)',
                                                            borderRight: '2px solid var(--tb-border)'
                                                        }}>
                                                            {(groupTotals.balance_cif || 0).toFixed(2)}
                                                        </td>
                                                        {/* DFIA Dt / Notif No totals temporarily hidden */}
                                                        {groupItems.map(item => {
                                                            // Backend-computed per-item totals for this group — see
                                                            // `notification_totals[...].items` in item_pivot_report.py.
                                                            // React only reads and formats them (Phase 2B.2A).
                                                            const itemTotals = groupTotals.items?.[item.name] || {};
                                                            const totalQty = itemTotals.quantity || 0;
                                                            const totalAllotted = itemTotals.allotted_quantity || 0;
                                                            const totalDebited = itemTotals.debited_quantity || 0;
                                                            const totalAvail = itemTotals.available_quantity || 0;
                                                            const totalRestrictionVal = itemTotals.restriction_value || 0;
                                                            // Planned CIF: the backend's single manual-vs-norm selection
                                                            // rule (`effective_planned_cif`), already resolved and summed.
                                                            const totalPlanned = itemTotals.effective_planned_cif || 0;
                                                            // Total Plan Qty: sum of the manually-planned quantity only —
                                                            // mirrors exactly what the per-row "Plan Qty" cell shows (it
                                                            // never falls back to available_quantity/unit_price), so a
                                                            // norm-driven row with no manual plan contributes 0 here
                                                            // rather than being folded into a blended rate.
                                                            const totalPlanQty = itemTotals.plan_quantity || 0;
                                                            return (
                                                                <React.Fragment key={`total-${item.id}`}>
                                                                    <td className="text-muted-foreground">-</td>
                                                                    <td className="text-muted-foreground">-</td>
                                                                    <td className="text-right">
                                                                        {totalQty > 0 ? totalQty.toFixed(3) : '-'}
                                                                    </td>
                                                                    <td className="text-right text-primary">
                                                                        {totalAllotted > 0 ? totalAllotted.toFixed(3) : '-'}
                                                                    </td>
                                                                    <td className="text-right text-warning">
                                                                        {totalDebited > 0 ? totalDebited.toFixed(3) : '-'}
                                                                    </td>
                                                                    <td className="text-right text-success">
                                                                        {totalAvail > 0 ? totalAvail.toFixed(3) : '-'}
                                                                    </td>
                                                                    {item.has_restriction && (
                                                                        <>
                                                                            <td className="text-muted-foreground">-</td>
                                                                            <td className="text-right font-bold">
                                                                                {totalRestrictionVal > 0 ? totalRestrictionVal.toFixed(2) : '-'}
                                                                            </td>
                                                                        </>
                                                                    )}
                                                                    {/* Plan Qty total. Must be exactly one <td> here — an
                                                                        extra placeholder cell shifts this and every later
                                                                        item's totals out from under their headers (this
                                                                        column previously rendered blank "-" under
                                                                        "Plan Qty / Unit Price" while the real number
                                                                        landed one column over). */}
                                                                    <td className="text-right">
                                                                        {totalPlanQty > 0 ? totalPlanQty.toFixed(3) : '-'}
                                                                    </td>
                                                                    <td className="text-right font-bold">
                                                                        {totalPlanned > 0 ? totalPlanned.toFixed(2) : '-'}
                                                                    </td>
                                                                    {item.name === 'RUTILE - A3627' && (
                                                                        <td className="text-muted-foreground">-</td>
                                                                    )}
                                                                </React.Fragment>
                                                            );
                                                        })}
                                                    </tr>
                                                    </tbody>
                                                </table>
                                            </div>

                                            {/* Summary Table */}
                                            {(() => {
                                                // Backend-computed Notification Summary (Phase 2B.2B) — pure
                                                // rendering layer, no local aggregation. See
                                                // docs/architecture/ITEM_PIVOT_NOTIFICATION_SUMMARY_DESIGN.md.
                                                const summary = reportData?.notification_summary?.[activeNormTab]?.[groupKey] || {};
                                                return (
                                                    <div className="mt-4 px-3 pb-3">
                                                        <h6 className="mb-3 text-primary">
                                                            <Calculator className="size-4" aria-hidden="true" />
                                                            Summary
                                                        </h6>
                                                        <div style={{maxWidth: '1400px'}}>
                                                            <table className="table table-bordered table-sm" style={{tableLayout: 'fixed', width: '1400px'}}>
                                                                <thead className="table-light">
                                                                <tr>
                                                                    <th scope="col" style={{width: '70px'}}>Sr No</th>
                                                                    <th scope="col" style={{width: '460px'}}>Item Name</th>
                                                                    <th scope="col" className="text-right" style={{width: '220px'}}>Available Balance QTY</th>
                                                                    <th scope="col" className="text-right" style={{width: '150px'}}>Remaining Qty</th>
                                                                    <th scope="col" className="text-right" style={{width: '170px'}}>Unit Price</th>
                                                                    <th scope="col" className="text-right" style={{width: '300px'}}>Total Remaining CIF ($)</th>
                                                                </tr>
                                                                </thead>
                                                                <tbody>
                                                                {/* Opening Balance */}
                                                                <tr className="table-info">
                                                                    <td colSpan={2} className="text-center font-bold">OPENING BALANCE</td>
                                                                    <td className="text-right font-bold">
                                                                        {formatIndianNumber(summary.opening_balance || 0, 2)}
                                                                    </td>
                                                                    <td className="text-right font-bold">-</td>
                                                                    <td className="text-right font-bold">-</td>
                                                                    <td className="text-right font-bold">-</td>
                                                                </tr>

                                                                {/* Regular Items */}
                                                                {(Object.entries(summary.regular_items || {}) as [string, any][]).map(([itemName, itemData]: [string, any], idx) => (
                                                                    <tr key={itemName}>
                                                                        <td className="text-center">{idx + 1}</td>
                                                                        <td className="font-bold">{itemName}</td>
                                                                        <td className="text-right">
                                                                            {formatIndianNumber(itemData.available, 2)}
                                                                        </td>
                                                                        <td className="text-right">
                                                                            {itemData.planned_qty ? formatIndianNumber(itemData.planned_qty, 3) : '-'}
                                                                        </td>
                                                                        <td className="text-right">
                                                                            {itemData.unit_price ? itemData.unit_price.toFixed(2) : '-'}
                                                                        </td>
                                                                        <td className="text-right font-semibold">
                                                                            {itemData.planned_cif ? formatIndianNumber(itemData.planned_cif, 2) : '-'}
                                                                        </td>
                                                                    </tr>
                                                                ))}

                                                                {/* Restricted Items Grouped by Percentage */}
                                                                {Object.keys(summary.restricted_items_by_percentage || {}).length > 0 && (
                                                                    <>
                                                                        {Object.entries(summary.restricted_items_by_percentage || {})
                                                                            .sort(([pctA], [pctB]) => parseFloat(pctA) - parseFloat(pctB))
                                                                            .map(([percentage, groupData], groupIdx) => {
                                                                                const startIdx = Object.keys(summary.regular_items || {}).length +
                                                                                    Object.entries(summary.restricted_items_by_percentage || {})
                                                                                        .slice(0, groupIdx)
                                                                                        .reduce((acc: number, [, data]: [string, any]) => acc + Object.keys((data as any).items || {}).length, 0);

                                                                                return (
                                                                                    <React.Fragment key={percentage}>
                                                                                        <tr className="table-warning">
                                                                                            <td colSpan={6} className="text-center font-bold">
                                                                                                <TriangleAlert className="size-4" aria-hidden="true" />
                                                                                                RESTRICTED ITEMS - {parseFloat(percentage)}%
                                                                                            </td>
                                                                                        </tr>
                                                                                        {(Object.entries((groupData as any).items || {}) as [string, any][]).map(([itemName, itemData]: [string, any], idx) => (
                                                                                            <tr key={itemName} className="table-light">
                                                                                                <td className="text-center">{startIdx + idx + 1}</td>
                                                                                                <td className="font-bold">{itemName}</td>
                                                                                                <td className="text-right">
                                                                                                    {formatIndianNumber(itemData.available, 2)}
                                                                                                </td>
                                                                                                <td className="text-right">
                                                                                                    {itemData.planned_qty ? formatIndianNumber(itemData.planned_qty, 3) : '-'}
                                                                                                </td>
                                                                                                <td className="text-right">
                                                                                                    {itemData.unit_price ? itemData.unit_price.toFixed(2) : '-'}
                                                                                                </td>
                                                                                                <td className="text-right font-semibold">
                                                                                                    {itemData.planned_cif ? formatIndianNumber(itemData.planned_cif, 2) : '-'}
                                                                                                </td>
                                                                                            </tr>
                                                                                        ))}
                                                                                        {/* Balance for this restriction percentage (shared across all items) */}
                                                                                        <tr className="table-warning">
                                                                                            <td colSpan={2} className="text-center font-bold">Balance {parseFloat(percentage)}%</td>
                                                                                            <td className="text-right font-bold">
                                                                                                {formatIndianNumber((groupData as any).shared_restriction_value, 2)}
                                                                                            </td>
                                                                                            <td className="text-right font-bold">-</td>
                                                                                            <td className="text-right font-bold">-</td>
                                                                                            <td className="text-right font-bold">-</td>
                                                                                        </tr>
                                                                                    </React.Fragment>
                                                                                );
                                                                            })}
                                                                    </>
                                                                )}
                                                                {/* Grand-total row for the Summary table. */}
                                                                <tr className="table-success">
                                                                    <td colSpan={2} className="text-center font-bold">TOTAL REMAINING CIF ($)</td>
                                                                    <td className="text-right font-bold">
                                                                        {formatIndianNumber(summary.total_available || 0, 2)}
                                                                    </td>
                                                                    <td className="text-right font-bold">
                                                                        {formatIndianNumber(summary.total_planned_qty || 0, 3)}
                                                                    </td>
                                                                    <td className="text-right font-bold">
                                                                        {summary.total_planned_qty > 0
                                                                            ? summary.blended_unit_price.toFixed(2)
                                                                            : '-'}
                                                                    </td>
                                                                    <td className="text-right font-bold">
                                                                        {formatIndianNumber(summary.total_planned_cif || 0, 2)}
                                                                    </td>
                                                                </tr>
                                                                </tbody>
                                                            </table>
                                                        </div>
                                                    </div>
                                                );
                                            })()}
                                        </CardContent>
                                    </Card>
                                </div>
                                );
                            })}

                            {/* ── Norms Total Summary ────────────────────────── */}
                            {(() => {
                                // Flatten all licenses across every notification group
                                // for the active norm — used only to gate rendering and
                                // show the license count; the summary numbers themselves
                                // come from the backend-owned norm_summary (Phase 2B.2B).
                                const allNormLicenses: any[] = Object.values(
                                    reportData?.licenses_by_norm_notification?.[activeNormTab] || {}
                                ).flat();
                                if (allNormLicenses.length === 0) return null;
                                const totalLicenses = allNormLicenses.length;
                                const ns = reportData?.norm_summary?.[activeNormTab] || {};
                                const itemRows = [
                                    ...Object.entries((ns.regular_items || {}) as Record<string, any>),
                                    ...Object.values((ns.restricted_items_by_percentage || {}) as Record<string, any>)
                                        .flatMap((g: any) => Object.entries(g.items || {})),
                                ] as [string, any][];

                                return (
                                    <Card className="mb-4 border-primary/30">
                                        <CardHeader
                                            className="flex-row items-center gap-3 text-primary-foreground"
                                            style={{ background: 'linear-gradient(135deg, var(--tb-brand), var(--tb-brand-hover))' }}>
                                            <Calculator className="size-4" aria-hidden="true" />
                                            <h5 className="mb-0 font-semibold">
                                                {activeNormTab} — Norms Total Summary
                                            </h5>
                                            <span className="chip chip-neutral ml-auto">{totalLicenses} Licenses</span>
                                        </CardHeader>
                                        <CardContent className="p-0">
                                            <div style={{ maxWidth: '1400px', overflowX: 'auto' }}>
                                                <table className="table table-bordered table-sm mb-0" style={{ tableLayout: 'fixed', width: '1400px' }}>
                                                    <thead className="table-light">
                                                        <tr>
                                                            <th scope="col" style={{ width: '50px' }}>Sr No</th>
                                                            <th scope="col" style={{ width: '400px' }}>Item Name</th>
                                                            <th scope="col" className="text-right" style={{ width: '220px' }}>Available Balance QTY</th>
                                                            <th scope="col" className="text-right" style={{ width: '150px' }}>Remaining Qty</th>
                                                            <th scope="col" className="text-right" style={{ width: '170px' }}>Unit Price</th>
                                                            <th scope="col" className="text-right" style={{ width: '300px' }}>Total Remaining CIF ($)</th>
                                                        </tr>
                                                    </thead>
                                                    <tbody>
                                                        {/* Opening Balance */}
                                                        <tr className="table-info">
                                                            <td colSpan={2} className="text-center font-bold">OPENING BALANCE</td>
                                                            <td className="text-right font-bold">{formatIndianNumber(ns.opening_balance || 0, 2)}</td>
                                                            <td className="text-right font-bold">-</td>
                                                            <td className="text-right font-bold">-</td>
                                                            <td className="text-right font-bold">-</td>
                                                        </tr>

                                                        {/* Item rows */}
                                                        {itemRows.map(([itemName, itemData], idx) => (
                                                            <tr key={itemName}>
                                                                <td className="text-center">{idx + 1}</td>
                                                                <td className="font-bold">{itemName}</td>
                                                                <td className="text-right">
                                                                    {formatIndianNumber(itemData.available, 2)}
                                                                </td>
                                                                <td className="text-right">
                                                                    {itemData.planned_qty ? formatIndianNumber(itemData.planned_qty, 3) : '-'}
                                                                </td>
                                                                <td className="text-right">
                                                                    {itemData.unit_price ? itemData.unit_price.toFixed(2) : '-'}
                                                                </td>
                                                                <td className="text-right font-semibold">
                                                                    {itemData.planned_cif ? formatIndianNumber(itemData.planned_cif, 2) : '-'}
                                                                </td>
                                                            </tr>
                                                        ))}

                                                        {/* Grand total */}
                                                        <tr className="table-primary font-bold">
                                                            <td colSpan={2} className="text-center font-bold">TOTAL REMAINING CIF ($)</td>
                                                            <td className="text-right font-bold">
                                                                {formatIndianNumber(ns.total_available || 0, 2)}
                                                            </td>
                                                            <td className="text-right font-bold">
                                                                {formatIndianNumber(ns.total_planned_qty || 0, 3)}
                                                            </td>
                                                            <td className="text-right font-bold">
                                                                {(ns.total_planned_qty || 0) > 0
                                                                    ? (ns.blended_unit_price || 0).toFixed(2)
                                                                    : '-'}
                                                            </td>
                                                            <td className="text-right font-bold">
                                                                {formatIndianNumber(ns.total_planned_cif || 0, 2)}
                                                            </td>
                                                        </tr>
                                                    </tbody>
                                                </table>
                                            </div>
                                        </CardContent>
                                    </Card>
                                );
                            })()}

                            {/* Notes and Conditions Section */}
                            {activeNormTab && reportData?.norm_notes_conditions?.[activeNormTab] && (
                                reportData?.norm_notes_conditions?.[activeNormTab]?.notes?.length > 0 || reportData?.norm_notes_conditions?.[activeNormTab]?.conditions?.length > 0
                            ) && (
                                <Card className="mb-4">
                                    <CardHeader>
                                        <h5 className="flex items-center gap-2 font-semibold">
                                            <Info className="size-4" aria-hidden="true" />
                                            SION Norm {activeNormTab} - Notes & Conditions
                                        </h5>
                                    </CardHeader>
                                    <CardContent>
                                        <div className="space-y-4">
                                            {/* Notes Section */}
                                            {reportData?.norm_notes_conditions?.[activeNormTab]?.notes?.length > 0 && (
                                                <div>
                                                    <h6 className="mb-3 flex items-center gap-2 text-primary">
                                                        <StickyNote className="size-4" aria-hidden="true" />
                                                        Notes
                                                    </h6>
                                                    <div className="list-group">
                                                        {reportData?.norm_notes_conditions?.[activeNormTab]?.notes
                                                            .sort((a, b) => a.display_order - b.display_order)
                                                            .map((note, index) => (
                                                                <div key={index} className="list-group-item border-start border-primary border-3">
                                                                    <div className="flex w-full justify-between items-start">
                                                                        <span className="chip chip-primary mr-2">{index + 1}</span>
                                                                        <p className="mb-0 flex-grow whitespace-pre-wrap">
                                                                            {note.note_text}
                                                                        </p>
                                                                    </div>
                                                                </div>
                                                            ))}
                                                    </div>
                                                </div>
                                            )}

                                            {/* Conditions Section */}
                                            {reportData?.norm_notes_conditions?.[activeNormTab]?.conditions?.length > 0 && (
                                                <div>
                                                    <h6 className="mb-3 flex items-center gap-2 text-warning">
                                                        <TriangleAlert className="size-4" aria-hidden="true" />
                                                        Conditions
                                                    </h6>
                                                    <div className="list-group">
                                                        {reportData?.norm_notes_conditions?.[activeNormTab]?.conditions
                                                            .sort((a, b) => a.display_order - b.display_order)
                                                            .map((condition, index) => (
                                                                <div key={index} className="list-group-item border-start border-warning border-3">
                                                                    <div className="flex w-full justify-between items-start">
                                                                        <span className="chip chip-warning mr-2">{index + 1}</span>
                                                                        <p className="mb-0 flex-grow whitespace-pre-wrap">
                                                                            {condition.condition_text}
                                                                        </p>
                                                                    </div>
                                                                </div>
                                                            ))}
                                                    </div>
                                                </div>
                                            )}
                                        </div>
                                    </CardContent>
                                </Card>
                            )}
                        </div>
                    )}

            </div>

            {conditionModal && (
                <Dialog open={!!conditionModal} onOpenChange={(o) => !o && setConditionModal(null)}>
                    <DialogContent className="max-h-[85vh] max-w-4xl overflow-hidden">
                        <DialogHeader>
                            <DialogTitle className="flex items-center gap-2">
                                <FileText className="size-4" />
                                Condition Sheet — {conditionModal.licenseNumber}
                            </DialogTitle>
                        </DialogHeader>
                        <div className="max-h-[65vh] overflow-y-auto">
                            <pre className="m-0 whitespace-pre-wrap break-words font-[inherit] text-[14.5px] text-foreground">
                                {conditionModal.content}
                            </pre>
                        </div>
                        <DialogFooter>
                            <Button variant="outline" onClick={() => setConditionModal(null)}>Close</Button>
                        </DialogFooter>
                    </DialogContent>
                </Dialog>
            )}

            {transferModal && (
                <Dialog open={!!transferModal} onOpenChange={(o) => !o && setTransferModal(null)}>
                    <DialogContent className="max-h-[85vh] max-w-2xl overflow-hidden">
                        <DialogHeader>
                            <DialogTitle className="flex items-center gap-2">
                                <ArrowLeftRight className="size-4" />
                                Transfer Status — {transferModal.licenseNumber}
                            </DialogTitle>
                        </DialogHeader>
                        <div className="max-h-[65vh] overflow-y-auto">
                            <pre className="m-0 whitespace-pre-wrap break-words font-[inherit] text-[14.5px] text-foreground">
                                {transferModal.content}
                            </pre>
                        </div>
                        <DialogFooter>
                            <Button variant="outline" onClick={() => setTransferModal(null)}>Close</Button>
                        </DialogFooter>
                    </DialogContent>
                </Dialog>
            )}

            {issueModal && (
                <Dialog open={!!issueModal} onOpenChange={(open) => !open && setIssueModal(null)}>
                    <DialogContent className="max-w-3xl"><DialogHeader><DialogTitle>Issues — {issueModal.license_number}</DialogTitle></DialogHeader>
                        <div className="space-y-2">{(issueModal.issues || []).filter(isPositivePivotIssue).length ? (issueModal.issues || []).filter(isPositivePivotIssue).map((issue) => { const type = String(issue.type); const isCif = type.includes("_cif_"); const planned = type.includes("over_planned"); const excessQty = planned ? issue.planned_excess_qty : issue.actual_excess_qty; const excessCif = planned ? issue.planned_excess_cif : issue.actual_excess_cif; const label = ({ item_cif_over_utilized: "Item CIF Over-Utilized", item_cif_over_planned: "Item CIF Over-Planned", item_qty_over_utilized: "Item Quantity Over-Utilized", item_qty_over_planned: "Item Quantity Over-Planned" } as Record<string, string>)[type] ?? type.replace(/_/g, ' '); return <div key={`${issue.item_key}-${type}`} className="rounded border border-red-200 bg-red-50 p-3 text-sm"><div className="font-semibold text-red-800">{label}</div><div>{issue.item_key}{issue.sion ? ` · ${issue.sion}` : ''}</div>{isCif ? <div className="mt-1 space-y-0.5"><div>Item CIF Cap: {pivotNumber(issue.item_cif_cap, 2)} · BOE-Used CIF: {pivotNumber(issue.boe_used_cif, 2)} · Allotment CIF: {pivotNumber(issue.allotted_cif, 2)}</div><div>Total Actual Used CIF: {pivotNumber(issue.actual_used_cif, 2)} · Available CIF Before Plan: {pivotNumber(issue.available_cif, 2)}</div><div>Effective Planned CIF: {pivotNumber(issue.effective_planned_cif, 2)} · Balance CIF After Plan: {pivotNumber(issue.balance_cif_after_plan, 2)}</div><div>Positive Excess CIF: {pivotNumber(excessCif, 2)}</div></div> : <div className="mt-1"><div>Total Qty: {pivotNumber(issue.total_qty, 3)} · Total Utilized Qty: {pivotNumber(issue.total_utilized_qty, 3)}</div><div>Available Qty: {pivotNumber(issue.available_qty, 3)} · Effective Planned Qty: {pivotNumber(issue.planned_qty, 3)} · Positive Excess Qty: {pivotNumber(excessQty, 3)}</div></div>}</div>; }) : <p className="text-sm text-muted-foreground">No planning exceptions found.</p>}</div>
                        <DialogFooter><Button variant="outline" onClick={() => setIssueModal(null)}>Close</Button><Button onClick={() => handleCanonicalReplan(issueModal)}>Re Plan me</Button><Button onClick={() => navigate(`/licenses/${issueModal.license_id}/overview`)}>Open Licence</Button></DialogFooter>
                    </DialogContent>
                </Dialog>
            )}

            {noteModal && (
                <Dialog open={!!noteModal} onOpenChange={(o) => !o && setNoteModal(null)}>
                    <DialogContent className="max-h-[85vh] max-w-2xl overflow-hidden">
                        <DialogHeader>
                            <DialogTitle className="flex items-center gap-2">
                                <StickyNote className="size-4" />
                                Notes — {noteModal.licenseNumber}
                            </DialogTitle>
                        </DialogHeader>
                        <div className="max-h-[65vh] overflow-y-auto">
                            <pre className="m-0 whitespace-pre-wrap break-words font-[inherit] text-[14.5px] text-foreground">
                                {noteModal.content}
                            </pre>
                        </div>
                        <DialogFooter>
                            <Button variant="outline" onClick={() => setNoteModal(null)}>Close</Button>
                        </DialogFooter>
                    </DialogContent>
                </Dialog>
            )}

            {/* Utilization planning — same panel the licenses page uses. */}
            <LicensePlanningPanel
                show={showPlanModal}
                onHide={() => { setShowPlanModal(false); setPlanLicense(null); }}
                licenseId={planLicense?.id}
                licenseNumber={planLicense?.number}
                balanceCif={planLicense?.balance || 0}
                onSaved={() => { if (activeNormTab) loadReport(activeNormTab); }}
            />
        </div>
    );
}

/**
 * ItemPivotReportActiveFiltersDisplay — shows all active filters with individual remove buttons
 */
function ItemPivotReportActiveFiltersDisplay({
    filters,
    onRemoveFilter,
    onClearAll,
    purchaseStatusOptions,
}: {
    filters: {
        selectedCompanies: unknown[];
        excludeCompanies: unknown[];
        minBalance: number;
        licenseStatus: string;
        expiryDateFrom: string;
        expiryDateTo: string;
        purchaseStatus: string[];
        licenseNumbers?: string[];
    };
    onRemoveFilter: (key: string) => void;
    onClearAll: () => void;
    purchaseStatusOptions: { value: string; label: string }[];
}) {
    const activeFilters: ActiveFilterItem[] = useMemo(() => {
        const items: ActiveFilterItem[] = [];

        // License Numbers
        if (filters.licenseNumbers?.length) {
            items.push({
                key: 'licenseNumbers',
                label: 'License Numbers',
                value: `${filters.licenseNumbers.length} entered`,
            });
        }

        // Companies
        if (filters.selectedCompanies.length > 0) {
            items.push({
                key: 'selectedCompanies',
                label: 'Companies',
                value: `${filters.selectedCompanies.length} selected`,
            });
        }

        // Exclude Companies
        if (filters.excludeCompanies.length > 0) {
            items.push({
                key: 'excludeCompanies',
                label: 'Exclude Companies',
                value: `${filters.excludeCompanies.length} excluded`,
            });
        }

        // Min Balance
        if (filters.minBalance !== 200) {
            items.push({
                key: 'minBalance',
                label: 'Min Balance (CIF)',
                value: `₹${filters.minBalance}`,
            });
        }

        // License Status
        if (filters.licenseStatus !== 'active') {
            items.push({
                key: 'licenseStatus',
                label: 'License Status',
                value: filters.licenseStatus,
            });
        }

        // Purchase Status
        const defaultPurchaseStatus = purchaseStatusOptions.map(o => o.value);
        const isDefaultPurchaseStatus = filters.purchaseStatus.length === defaultPurchaseStatus.length &&
            filters.purchaseStatus.every(ps => defaultPurchaseStatus.includes(ps));
        if (!isDefaultPurchaseStatus && filters.purchaseStatus.length > 0) {
            items.push({
                key: 'purchaseStatus',
                label: 'Purchase Status',
                value: `${filters.purchaseStatus.length} selected`,
            });
        }

        // Expiry Date Range
        if (filters.expiryDateFrom || filters.expiryDateTo) {
            const dateRange = [
                filters.expiryDateFrom || '—',
                filters.expiryDateTo || '—',
            ].join(' to ');
            items.push({
                key: 'expiryDateRange',
                label: 'Expiry Date Range',
                value: dateRange,
            });
        }

        return items;
    }, [filters, purchaseStatusOptions]);

    if (activeFilters.length === 0) {
        return null;
    }

    return (
        <div className="mb-4">
            <ActiveFilters
                filters={activeFilters}
                onRemove={onRemoveFilter}
                onClearAll={onClearAll}
                showCount={true}
            />
        </div>
    );
}

/** Requested licence numbers the current report does not show: unknown numbers, and licences that exist but are
 *  outside the other filters (another SION norm tab, status, balance, purchase status, company…). */
export function LicenseNumberFilterNotice({ summary }: { summary?: { requested_count?: number; matched?: string[]; not_found?: string[]; excluded_by_filters?: { license_number: string; sion_norms: string[] }[] } | null }) {
    if (!summary) return null;
    const notFound = summary.not_found || [];
    const excluded = summary.excluded_by_filters || [];
    const matched = summary.matched?.length ?? 0;
    return (
        <div className="mb-4 rounded-md border border-border bg-card px-3 py-2 text-xs" role="status" data-testid="license-number-filter-notice">
            <div className="font-medium text-foreground">
                License Numbers: {matched} of {summary.requested_count ?? matched} matched in this report
            </div>
            {excluded.length > 0 && (
                <div className="mt-1 text-muted-foreground">
                    <span className="font-medium text-amber-700 dark:text-amber-400">Outside the other filters ({excluded.length}):</span>{' '}
                    {excluded.map(e => e.sion_norms.length ? `${e.license_number} (${e.sion_norms.join('/')})` : e.license_number).join(', ')}
                </div>
            )}
            {notFound.length > 0 && (
                <div className="mt-1 text-muted-foreground">
                    <span className="font-medium text-destructive">Not found ({notFound.length}):</span> {notFound.join(', ')}
                </div>
            )}
        </div>
    );
}
