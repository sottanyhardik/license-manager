import React, { useState, useEffect, useRef, useMemo } from 'react';
import { useLocation, useNavigate, useParams } from 'react-router-dom';
import { toast } from "sonner";
import api from '../api/axios';
import { formatIndianNumber } from '../utils/numberFormatter';
import {
    createLicenseLedgerPackage, downloadCustomLedgerPdf, downloadLicenseLedgerExcel, downloadLicenseLedgerPackage, licenseLedgerExportError, previewLicenseLedgerPdf, relativeApiUrl, retryLicenseLedgerPackage, type LicenseLedgerPackageJob,
} from '../services/licenseLedgerExport';
import { choosePackageDirectory, loadDownloadState, SequentialPackageDownloadManager, type DownloadState, type PackageLicence } from '../services/licenseLedgerPackageDownloads';
import { ActionMenu, EmptyState, InlineError, LoadingState, type ActionMenuItem } from '@/components/shared';
import { WorkspaceTitle, WorkspaceToolbar } from '@/components/workspace';
import AsyncSelectField from '../components/AsyncSelectField';
import DebouncedSearchInput from '../components/DebouncedSearchInput';
import DateRangeFilter from '@/components/DateRangeFilter';
import type { ActiveFilterItem } from '@/components/ActiveFilters';
import { getCurrentFinancialYearRange, getPreviousFinancialYearRange } from '../utils/dateRangePresets';
import { buildLicenseLedgerParams, defaultLicenseLedgerFilters, type LicenseLedgerFilters } from './licenseLedgerFilters';
import { normalizeLicenseWiseData, type LicenseWiseData } from './licenseLedgerData';
import LedgerLicenceWorkspace from './license-ledger/LedgerLicenceWorkspace';
import { cn } from '@/lib/utils';
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import {
    ArrowDownCircle, ArrowUpCircle, BookOpen, Building2, Calendar, ChevronDown,
    CalendarCheck, CalendarRange, Download, FileSpreadsheet, FileText, FolderDown,
    Globe, Inbox, ListChecks, Loader2, Trophy, X, XCircle,
} from "lucide-react";

// ─── Types ─────────────────────────────────────────────────────────────────────


// ─── Pure utilities ────────────────────────────────────────────────────────────

function isRecord(value: unknown): value is Record<string, unknown> {
    return typeof value === 'object' && value !== null;
}

function normalizeText(value: unknown, fallback = ''): string {
    const normalized = String(value ?? '').trim();
    return normalized || fallback;
}

function getApiErrorMessage(error: unknown, fallback: string): string {
    if (isRecord(error) && isRecord(error.response) && isRecord(error.response.data)) {
        const message = error.response.data.error ?? error.response.data.detail ?? error.response.data.message;
        if (message) return normalizeText(message, fallback);
    }
    if (error instanceof Error) return normalizeText(error.message, fallback);
    return fallback;
}

// ─── LicenseWiseLedger sub-component ─────────────────────────────────────────

/** The licence opened inline (from `/license-ledger/:licenseId/:itemId`). */
export interface OpenLedgerLicence {
    licenseId: string;
    companyId?: string;
}

interface LicenseWiseLedgerProps {
    data: LicenseWiseData;
    selectedLicenseIds: Set<string>;
    onToggleLicense: (licenseId: string) => void;
    onDownloadLicense: (licenseId: string) => void;
    onDownloadCustomLedger: (licenseId: string) => void;
    /** Licence expanded inline (one at a time). */
    open: OpenLedgerLicence | null;
    /** Opens (or, when already open, closes) a licence's inline workspace; `tab` picks its first tab. */
    onOpen: (licenseId: string, companyId: string | undefined, tab?: string) => void;
    onClose: () => void;
    /** First tab for the licence opened by the entry URL (`?tab=`). */
    initialTab?: string;
}

const isOpen = (open: OpenLedgerLicence | null, licenseId: unknown, companyId?: unknown) =>
    !!open && open.licenseId === String(licenseId) && (open.companyId === undefined || open.companyId === String(companyId ?? ""));

/**
 * One-page Licence Ledger: Category (summary cards, above) → Company accordion → SION accordion → licence row →
 * inline licence workspace (LedgerLicenceWorkspace). Figures are the API's (`license-wise`), shown as received.
 */
function LicenseWiseLedger({
    data,
    selectedLicenseIds,
    onToggleLicense,
    onDownloadLicense,
    onDownloadCustomLedger,
    open,
    onOpen,
    onClose,
    initialTab,
}: LicenseWiseLedgerProps) {
    const { licenses, company_groups = [], grand_total } = normalizeLicenseWiseData(data);
    const fmt = (v: number) => `₹${formatIndianNumber(v, 2)}`;
    // Groups start expanded (the familiar view); each company / SION collapses independently.
    const [collapsed, setCollapsed] = useState<Set<string>>(() => new Set());
    const toggleGroup = (key: string) => setCollapsed(prev => {
        const next = new Set(prev);
        if (next.has(key)) next.delete(key); else next.add(key);
        return next;
    });
    // The opened licence's company / SION are always shown (deep links, back/forward).
    const openedGroups = new Set<string>();
    if (open) {
        for (const company of company_groups) {
            for (const sion of company.sion_groups) {
                if (sion.licenses.some(l => isOpen(open, l.license_id, company.company_id))) {
                    openedGroups.add(`c:${company.company_id}`);
                    openedGroups.add(`s:${company.company_id}:${sion.sion_norm || '__empty__'}`);
                }
            }
        }
    }
    const isCollapsed = (key: string) => collapsed.has(key) && !openedGroups.has(key);

    if (company_groups.length > 0) {
        return (
        <div className="space-y-2 p-2 sm:p-3" data-testid="company-sion-ledger">
                {company_groups.map((company) => {
                    const companyKey = `c:${company.company_id}`;
                    const companyCollapsed = isCollapsed(companyKey);
                    const companyPanel = `ledger-company-${company.company_id}`;
                    const companyLicences = company.sion_groups.reduce((n, s) => n + (s.license_count ?? s.licenses.length), 0);
                    return (
                    <section key={company.company_id} aria-label={`Company ${company.company_name}`} className="overflow-hidden rounded-lg border border-border/70">
                        <h2 className="bg-primary text-xs font-bold text-primary-foreground">
                            <button
                                type="button"
                                aria-expanded={!companyCollapsed}
                                aria-controls={companyPanel}
                                onClick={() => toggleGroup(companyKey)}
                                className="flex w-full cursor-pointer flex-wrap items-center gap-x-3 gap-y-0.5 px-3 py-1.5 text-left text-xs leading-normal outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
                            >
                                <ChevronDown className={cn("size-4 shrink-0 transition-transform motion-reduce:transition-none", companyCollapsed && "-rotate-90")} aria-hidden="true" />
                                <Building2 className="size-4 shrink-0" aria-hidden="true" />
                                <span className="text-sm">{company.company_name}</span>
                                <span className="font-normal text-primary-foreground/80">{companyLicences} licence{companyLicences === 1 ? '' : 's'}</span>
                                <span className="ml-auto hidden font-normal tabular-nums sm:inline">Pur {fmt(company.total_purchase_bill_inr)}</span>
                                <span className="hidden font-normal tabular-nums sm:inline">Sale {fmt(company.total_sale_bill_inr)}</span>
                                <span className="tabular-nums">P/L {fmt(company.total_profit_loss_inr)}</span>
                            </button>
                        </h2>
                        <div id={companyPanel} hidden={companyCollapsed} className="space-y-2 p-2 sm:p-3">
                            {company.sion_groups.map((sion) => {
                                const sionKey = `s:${company.company_id}:${sion.sion_norm || '__empty__'}`;
                                const sionCollapsed = isCollapsed(sionKey);
                                const sionPanel = `ledger-sion-${company.company_id}-${(sion.sion_norm || 'none').replace(/[^A-Za-z0-9_-]/g, '_')}`;
                                return (
                                <section key={sion.sion_norm || '__empty__'} aria-label={`SION ${sion.label}`} className="overflow-hidden rounded-md border border-border/70">
                                    <h3 className="bg-muted text-xs">
                                        <button
                                            type="button"
                                            aria-expanded={!sionCollapsed}
                                            aria-controls={sionPanel}
                                            onClick={() => toggleGroup(sionKey)}
                                            className="flex w-full cursor-pointer flex-wrap items-center gap-x-3 gap-y-0.5 px-3 py-1.5 text-left text-xs leading-normal outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
                                        >
                                            <ChevronDown className={cn("size-3.5 shrink-0 text-muted-foreground transition-transform motion-reduce:transition-none", sionCollapsed && "-rotate-90")} aria-hidden="true" />
                                            <span className="font-bold text-foreground">SION: {sion.label}</span>
                                            <span className="text-muted-foreground">{sion.license_count} license{sion.license_count === 1 ? '' : 's'}</span>
                                            <span className="ml-auto hidden tabular-nums lg:inline">Pur: {fmt(sion.total_purchase_bill_inr)}</span>
                                            <span className="hidden tabular-nums lg:inline">Sale: {fmt(sion.total_sale_bill_inr)}</span>
                                            <span className={cn("font-semibold tabular-nums", sion.total_profit_loss_inr >= 0 ? "text-success" : "text-destructive")}>P/L {fmt(sion.total_profit_loss_inr)}</span>
                                        </button>
                                    </h3>
                                    <div id={sionPanel} hidden={sionCollapsed} className="overflow-x-auto">
                                        <table className="w-full border-collapse text-xs">
                                            <thead><tr className="border-y bg-primary/5 text-left">
                                                <th className="px-2.5 py-1"><span className="sr-only">Select</span></th>
                                                <th className="px-2.5 py-1 font-semibold">License</th>
                                                <th className="hidden px-2.5 py-1 font-semibold lg:table-cell">Type</th>
                                                <th className="hidden px-2.5 py-1 font-semibold sm:table-cell">Date</th>
                                                <th className="hidden px-2.5 py-1 font-semibold lg:table-cell">1st Pur</th>
                                                <th className="px-2.5 py-1 text-right font-semibold">Balance</th>
                                                <th className="px-2.5 py-1 text-right font-semibold">Purchase</th>
                                                <th className="hidden px-2.5 py-1 text-right font-semibold sm:table-cell">Sale</th>
                                                <th className="hidden px-2.5 py-1 text-right font-semibold sm:table-cell">P/L</th>
                                                <th className="px-2.5 py-1" />
                                            </tr></thead>
                                            <tbody>{sion.licenses.map((license) => {
                                                const expanded = isOpen(open, license.license_id, company.company_id);
                                                const workspaceId = `ledger-licence-${license.license_id}-${company.company_id}`;
                                                return (
                                                <React.Fragment key={license.license_id}>
                                                <tr
                                                    aria-expanded={expanded}
                                                    onClick={(e) => { if (!(e.target as HTMLElement).closest('a,button,input,label')) onOpen(String(license.license_id), String(company.company_id)); }}
                                                    className={cn("cursor-pointer border-b last:border-b-0", !license.has_purchase_bill && "bg-destructive/10 text-destructive", expanded && "bg-primary/10")}
                                                >
                                                    <td className="px-2.5 py-1"><input type="checkbox" checked={selectedLicenseIds.has(String(license.license_id))} onChange={() => onToggleLicense(String(license.license_id))} aria-label={`Select licence ${license.license_number}`} /></td>
                                                    <td className="px-2.5 py-1 text-xs font-semibold">
                                                        <button
                                                            type="button"
                                                            aria-expanded={expanded}
                                                            aria-controls={workspaceId}
                                                            onClick={() => onOpen(String(license.license_id), String(company.company_id))}
                                                            className="inline-flex cursor-pointer items-center gap-1 rounded-sm font-semibold hover:underline focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
                                                        >
                                                            <ChevronDown className={cn("size-3 shrink-0 transition-transform motion-reduce:transition-none", !expanded && "-rotate-90")} aria-hidden="true" />
                                                            {license.license_number}
                                                        </button>
                                                        {!license.has_purchase_bill && <span className="ml-1.5 rounded bg-destructive px-1 py-0.5 text-[9px] font-bold text-destructive-foreground">NO BILL</span>}
                                                    </td>
                                                    <td className="hidden px-2.5 py-1 text-xs lg:table-cell">{license.license_type}</td>
                                                    <td className="hidden px-2.5 py-1 text-xs sm:table-cell">{license.license_date}</td>
                                                    <td className="hidden px-2.5 py-1 text-xs lg:table-cell">{license.first_purchase_date}</td>
                                                    <td className="px-2.5 py-1 text-right tabular-nums text-xs">{formatIndianNumber(license.current_balance, 2)}</td>
                                                    <td className="px-2.5 py-1 text-right tabular-nums text-xs">{fmt(license.purchase_bill_inr)}</td>
                                                    <td className="hidden px-2.5 py-1 text-right tabular-nums text-xs sm:table-cell">{fmt(license.sale_bill_inr)}</td>
                                                    <td className={cn("hidden px-2.5 py-1 text-right font-semibold tabular-nums text-xs sm:table-cell", license.profit_loss_inr >= 0 ? "text-success" : "text-destructive")}>{fmt(license.profit_loss_inr)}</td>
                                                    <td className="px-2.5 py-1 text-right">
                                                        <button
                                                            type="button"
                                                            className="text-xs font-semibold text-primary hover:underline"
                                                            onClick={() => onOpen(String(license.license_id), String(company.company_id), 'ledger')}
                                                        >
                                                            Ledger
                                                        </button>
                                                        {license.license_type === 'DFIA' && <button type="button" className="ml-1.5 text-xs font-semibold text-primary hover:underline" onClick={() => onDownloadCustomLedger(String(license.license_id))}>PDF</button>}
                                                    </td>
                                                </tr>
                                                {expanded && (
                                                    <tr className="border-b bg-card">
                                                        <td colSpan={10} className="p-0">
                                                            <div id={workspaceId} role="region" aria-label={`Licence ${license.license_number} workspace`} className="min-w-0 border-l-2 border-primary px-3 pb-2 pt-1.5">
                                                                <div className="mb-1 flex items-center justify-end">
                                                                    <Button type="button" size="sm" variant="ghost" onClick={onClose} aria-label={`Collapse licence ${license.license_number}`}>
                                                                        <X className="size-3.5" aria-hidden="true" /> Close
                                                                    </Button>
                                                                </div>
                                                                <LedgerLicenceWorkspace
                                                                    licenseId={String(license.license_id)}
                                                                    companyId={String(company.company_id)}
                                                                    licenseNumber={String(license.license_number)}
                                                                    licenseType={String(license.license_type || 'DFIA')}
                                                                    initialTab={initialTab}
                                                                />
                                                            </div>
                                                        </td>
                                                    </tr>
                                                )}
                                                </React.Fragment>
                                                );
                                            })}</tbody>
                                        </table>
                                    </div>
                                </section>
                                );
                            })}
                            <div className="flex flex-wrap justify-end gap-3 border-t-2 border-primary px-3 py-1.5 text-xs font-bold">
                                <span>Total</span><span>Pur {fmt(company.total_purchase_bill_inr)}</span>
                                <span>Sale {fmt(company.total_sale_bill_inr)}</span><span>P/L {fmt(company.total_profit_loss_inr)}</span>
                            </div>
                        </div>
                    </section>
                    );
                })}
                {grand_total && company_groups.length > 1 && (
                    <div className="flex flex-wrap justify-end gap-3 rounded-md bg-primary px-3 py-1.5 text-xs font-bold text-primary-foreground">
                        <span>{grand_total.license_count} licenses</span>
                        <span>Pur {fmt(grand_total.total_purchase_bill_inr)}</span>
                        <span>Sale {fmt(grand_total.total_sale_bill_inr)}</span>
                        <span>P/L {fmt(grand_total.total_profit_loss_inr)}</span>
                    </div>
                )}
            </div>
        );
    }

    if (licenses.length === 0) {
        return (
            <EmptyState
                icon={Inbox}
                title="No trades found"
                description="No trades match the current filters"
            />
        );
    }

    return (
        <div className="p-2">
            {licenses.map((lic) => (
                <div key={lic.license_id} className="mb-4 overflow-hidden rounded-lg border border-border/70">
                    {/* ── License header bar ─────────────────────────── */}
                    <div className="flex flex-wrap items-center gap-2 bg-primary px-3 py-1.5 text-xs">
                        <label className="flex size-6 cursor-pointer items-center justify-center rounded bg-white/15" title={`Select ${lic.license_number}`}>
                            <input type="checkbox" className="size-4" checked={selectedLicenseIds.has(String(lic.license_id))} onChange={() => onToggleLicense(String(lic.license_id))} aria-label={`Select licence ${lic.license_number}`} />
                        </label>
                        <span className="flex items-center gap-1 font-bold text-primary-foreground">
                            <FileText className="size-3.5 shrink-0" aria-hidden="true" />
                            {lic.license_number}
                        </span>
                        <span className="flex items-center gap-1 text-primary-foreground/70">
                            <Calendar className="size-3.5 shrink-0" aria-hidden="true" />
                            <span className="text-xs">{lic.license_date}</span>
                        </span>
                        <Badge variant={lic.license_type === 'DFIA' ? 'default' : 'secondary'} className="py-0 text-[9px]">
                            {lic.license_type}
                        </Badge>
                        {lic.companies[0]?.company_id != null && (
                            <button
                                type="button"
                                onClick={() => onOpen(String(lic.license_id), String(lic.companies[0].company_id), 'ledger')}
                                aria-expanded={isOpen(open, lic.license_id, lic.companies[0].company_id)}
                                aria-label={`View ledger for ${lic.license_number}`}
                                className="ml-auto flex cursor-pointer items-center gap-1 rounded-md border border-white/30 bg-white/15 px-2 py-1 text-xs font-semibold text-white transition-colors hover:bg-white/25"
                            >
                                <BookOpen className="size-3.5" aria-hidden="true" />
                                <span className="hidden sm:inline">View</span>
                            </button>
                        )}
                        <button
                            type="button"
                            className="flex cursor-pointer items-center gap-1 rounded-md border border-white/30 bg-white/15 px-2 py-1 text-xs font-semibold text-white transition-colors hover:bg-white/25"
                            onClick={() => onDownloadLicense(String(lic.license_id))}
                            aria-label="Download license package"
                        >
                            <FileSpreadsheet className="size-3.5" aria-hidden="true" />
                            <span className="hidden sm:inline">Package</span>
                        </button>
                        {lic.license_type === 'DFIA' && <button
                            type="button"
                            className="flex cursor-pointer items-center gap-1 rounded-md border border-white/30 bg-white/15 px-2 py-1 text-xs font-semibold text-white transition-colors hover:bg-white/25"
                            onClick={() => onDownloadCustomLedger(String(lic.license_id))}
                            aria-label="Download custom ledger PDF"
                        >
                            <FileText className="size-3.5" aria-hidden="true" />
                            <span className="hidden sm:inline">PDF</span>
                        </button>}
                    </div>

                    {/* ── Companies table ────────────────────────────── */}
                    <div className="overflow-x-auto" role="region" aria-label={`Companies for ${lic.license_number}`} tabIndex={0}>
                    <table className="w-full border-collapse text-xs">
                        <thead>
                            <tr className="border-b-2 border-border bg-muted/50">
                                <th scope="col" className="px-2.5 py-1 text-left font-bold text-foreground">Company</th>
                                <th scope="col" className="hidden px-2.5 py-1 text-left font-bold text-foreground sm:table-cell">Type</th>
                                <th scope="col" className="hidden px-2.5 py-1 text-left font-bold text-foreground lg:table-cell">Date</th>
                                <th scope="col" className="px-2.5 py-1 text-right font-bold text-success">Purchase</th>
                                <th scope="col" className="px-2.5 py-1 text-right font-bold text-destructive">Sale</th>
                            </tr>
                        </thead>
                        <tbody>
                            {lic.companies.map((company, ci) => (
                                <React.Fragment key={company.company_id}>
                                    {/* Company grouping header */}
                                    <tr className={cn(
                                        ci > 0 ? "border-t-2 border-border" : "",
                                        ci % 2 === 0 ? "bg-primary/5" : "bg-muted/40",
                                    )}>
                                        <td colSpan={5} className="px-2.5 py-1 text-xs font-bold text-foreground">
                                            <span className="flex items-center gap-1">
                                                <Building2 className="size-3.5 shrink-0" aria-hidden="true" />
                                                {company.company_name}
                                            </span>
                                        </td>
                                    </tr>

                                    {/* Purchase rows */}
                                    {company.purchases.map((row) => (
                                        <tr key={`p-${row.trade_id}`} className="border-b border-success/20 bg-success/[0.06]">
                                            <td className="px-2.5 py-1 pl-5">
                                                <span className="flex items-center gap-1 text-foreground">
                                                    <ArrowDownCircle className="size-3 shrink-0" aria-hidden="true" />
                                                    <span className="text-xs">Purchase</span>
                                                </span>
                                            </td>
                                            <td className="hidden px-2.5 py-1 text-xs text-muted-foreground sm:table-cell">{lic.license_type}</td>
                                            <td className="hidden px-2.5 py-1 text-xs text-muted-foreground lg:table-cell">{row.invoice_date}</td>
                                            <td className="px-2.5 py-1 text-right text-xs font-semibold text-success">{fmt(row.amount)}</td>
                                            <td className="px-2.5 py-1" />
                                        </tr>
                                    ))}

                                    {/* Sale rows */}
                                    {company.sales.map((row) => (
                                        <tr key={`s-${row.trade_id}`} className="border-b border-destructive/20 bg-destructive/[0.06]">
                                            <td className="px-2.5 py-1 pl-5">
                                                <span className="flex items-center gap-1 text-foreground">
                                                    <ArrowUpCircle className="size-3 shrink-0" aria-hidden="true" />
                                                    <span className="text-xs">Sale</span>
                                                </span>
                                            </td>
                                            <td className="hidden px-2.5 py-1 text-xs text-muted-foreground sm:table-cell">{lic.license_type}</td>
                                            <td className="hidden px-2.5 py-1 text-xs text-muted-foreground lg:table-cell">{row.invoice_date}</td>
                                            <td className="px-2.5 py-1" />
                                            <td className="px-2.5 py-1 text-right text-xs font-semibold text-destructive">{fmt(row.amount)}</td>
                                        </tr>
                                    ))}

                                    {/* Company total row */}
                                    <tr className="bg-primary font-bold text-primary-foreground">
                                        <td colSpan={3} className="px-2.5 py-1 text-right text-xs">
                                            Total
                                        </td>
                                        <td className="px-2.5 py-1 text-right text-xs text-emerald-300">
                                            {fmt(company.purchase_total)}
                                        </td>
                                        <td className="px-2.5 py-1 text-right text-xs text-red-300">
                                            {fmt(company.sale_total)}
                                            <span className={cn(
                                                "ml-1 text-[9px]",
                                                company.profit_loss >= 0 ? "text-emerald-300" : "text-red-300",
                                            )}>
                                                {company.profit_loss >= 0 ? '+' : ''}{fmt(company.profit_loss)}
                                            </span>
                                        </td>
                                    </tr>
                                </React.Fragment>
                            ))}
                        </tbody>
                    </table>
                    </div>
                    {isOpen(open, lic.license_id, lic.companies[0]?.company_id) && (
                        <div role="region" aria-label={`Licence ${lic.license_number} workspace`} className="min-w-0 border-t border-border px-3 pb-2 pt-1.5">
                            <div className="mb-1 flex items-center justify-end">
                                <Button type="button" size="sm" variant="ghost" onClick={onClose} aria-label={`Collapse licence ${lic.license_number}`}>
                                    <X className="size-3.5" aria-hidden="true" /> Close
                                </Button>
                            </div>
                            <LedgerLicenceWorkspace
                                licenseId={String(lic.license_id)}
                                companyId={lic.companies[0]?.company_id != null ? String(lic.companies[0].company_id) : undefined}
                                licenseNumber={String(lic.license_number)}
                                licenseType={String(lic.license_type || 'DFIA')}
                                initialTab={initialTab}
                            />
                        </div>
                    )}
                </div>
            ))}
        </div>
    );
}

/** Is the URL-opened licence among the loaded rows (grouped or fallback view)? */
function ledgerHasLicence(data: LicenseWiseData | null, open: OpenLedgerLicence): boolean {
    const { licenses, company_groups = [] } = normalizeLicenseWiseData(data);
    if (company_groups.some(c => c.sion_groups.some(s => s.licenses.some(l => isOpen(open, l.license_id, c.company_id))))) return true;
    return licenses.some(l => isOpen(open, l.license_id, l.companies[0]?.company_id));
}

// ─── Summary stat item ─────────────────────────────────────────────────────────

function SummaryItem({ label, value, tone }: { label: string; value: string; tone?: "primary" | "success" | "warning" | "danger" }) {
    const toneClass = {
        primary: "text-primary",
        success: "text-success",
        warning: "text-warning",
        danger: "text-destructive",
    }[tone ?? "primary"] ?? "text-foreground";
    return (
        <div className="py-1.5 text-center">
            <div className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{label}</div>
            <div className={cn("text-sm font-bold tabular-nums", toneClass)}>{value}</div>
        </div>
    );
}

// ─── Main component ────────────────────────────────────────────────────────────

const LEDGER_DETAIL_CONCURRENCY = 4;

/** Runs the task factories with at most `limit` in flight; results keep input order (allSettled shape). */
async function settleWithConcurrency<T>(tasks: Array<() => Promise<T>>, limit: number): Promise<PromiseSettledResult<T>[]> {
    const results: PromiseSettledResult<T>[] = new Array(tasks.length);
    let next = 0;
    const worker = async () => {
        while (next < tasks.length) {
            const index = next++;
            try { results[index] = { status: 'fulfilled', value: await tasks[index]() }; }
            catch (reason) { results[index] = { status: 'rejected', reason }; }
        }
    };
    await Promise.all(Array.from({ length: Math.min(limit, tasks.length) }, worker));
    return results;
}

export default function LicenseLedger() {
    const navigate = useNavigate();
    const location = useLocation();
    // One-page ledger: `/license-ledger/:licenseId/:itemId` (old detail URL) is this page with that licence open.
    const { licenseId: openLicenseId, itemId: openCompanyId } = useParams();
    const openLicence = useMemo(
        () => (openLicenseId ? { licenseId: openLicenseId, companyId: openCompanyId } : null),
        [openLicenseId, openCompanyId],
    );
    const [entryQuery] = useState(() => new URLSearchParams(location.search));
    const [requestedTab, setRequestedTab] = useState<string | undefined>(() => entryQuery.get('tab') ?? undefined);
    const openLedgerLicence = (licenseId: string, companyId: string | undefined, tab?: string) => {
        if (openLicence && openLicence.licenseId === licenseId && (openLicence.companyId ?? '') === (companyId ?? '')) {
            if (!tab) { navigate('/license-ledger'); return; }
        }
        setRequestedTab(tab);
        // Push: back/forward walks opened/closed licences; the list state (filters) lives in this component.
        navigate(`/license-ledger/${encodeURIComponent(licenseId)}${companyId ? `/${encodeURIComponent(companyId)}` : ''}`);
    };
    const closeLedgerLicence = () => navigate('/license-ledger');
    const [summary, setSummary] = useState<Record<string, Record<string, number>> | null>(null);
    const [companyWiseData, setCompanyWiseData] = useState<LicenseWiseData | null>(null);
    const [companyWiseLoading, setCompanyWiseLoading] = useState(false);
    const [exporting, setExporting] = useState<'pdf' | 'xlsx' | null>(null);
    const [selectedLicenseIds, setSelectedLicenseIds] = useState<Set<string>>(() => new Set());
    const [packageDownloading, setPackageDownloading] = useState(false);
    const [packageJob, setPackageJob] = useState<LicenseLedgerPackageJob | null>(null);
    const [downloadState, setDownloadState] = useState<DownloadState | null>(null);
    const [packageFolder, setPackageFolder] = useState<{ selected: string; job: string } | null>(null);
    const [filters, setFilters] = useState<LicenseLedgerFilters>(() => defaultLicenseLedgerFilters());
    const [loadError, setLoadError] = useState<unknown>(null);
    const [reloadKey, setReloadKey] = useState(0);
    const requestVersion = useRef(0);
    const managerRef = useRef<SequentialPackageDownloadManager | null>(null);
    const params = buildLicenseLedgerParams(filters);
    const paramsKey = params.toString();

    useEffect(() => {
        if (!packageJob?.status_url || ["completed", "partial_failed", "failed"].includes(packageJob.status)) return;
        const timer = window.setTimeout(async () => {
            try { setPackageJob((await api.get(relativeApiUrl(packageJob.status_url))).data); } catch { /* retain last safe status */ }
        }, 1500);
        return () => window.clearTimeout(timer);
    }, [packageJob]);

    // Resume a server job after a refresh without retaining credentials in the
    // browser database. Directory handles are browser permission objects only.
    useEffect(() => {
        void loadDownloadState().then(async state => {
            if (!state?.jobId) return;
            if (state.selectedDirectoryName && state.jobDirectoryName) setPackageFolder({ selected: state.selectedDirectoryName, job: state.jobDirectoryName });
            if (state.directory?.queryPermission) state.directoryAuthorized = await state.directory.queryPermission({ mode: 'readwrite' }) === 'granted';
            const manager = new SequentialPackageDownloadManager(state);
            manager.onChange = setDownloadState;
            manager.onError = (_item, error) => toast.error(error.message);
            managerRef.current = manager; setDownloadState(manager.snapshot());
            try { setPackageJob((await api.get(`license-ledger/download-package/${state.jobId}/`)).data); } catch { /* job may be expired */ }
        }).catch(() => { /* IndexedDB is optional */ });
        return () => { managerRef.current = null; };
    }, []);

    useEffect(() => {
        if (packageJob?.licences?.length) managerRef.current?.enqueue(packageJob.licences as PackageLicence[]);
    }, [packageJob]);

    useEffect(() => {
        const version = ++requestVersion.current;
        setCompanyWiseLoading(true);
        setLoadError(null);
        Promise.all([
            api.get(`license-ledger/license-wise/?${paramsKey}`),
            api.get(`license-ledger/summary/?${paramsKey}`),
        ]).then(async ([ledgerResponse, summaryResponse]) => {
            if (version !== requestVersion.current) return;
            const rawLedger = ledgerResponse.data;
            const rawLicenses = isRecord(rawLedger) && Array.isArray(rawLedger.licenses) ? rawLedger.licenses : [];
            // A server that has not yet reloaded may still return the legacy
            // company-only collection payload (no `transactions` key at all).
            // Its detail endpoint contains the full canonical rows, so enrich
            // only those licenses. The current endpoint always sends
            // `transactions` + `summary` (an empty list is a real empty ledger),
            // so it needs no per-licence follow-up. Detail GETs are capped.
            const details = await settleWithConcurrency(rawLicenses.flatMap((license) => {
                if (!isRecord(license) || license.license_id == null || Array.isArray(license.transactions)) return [];
                const licenseType = encodeURIComponent(normalizeText(license.license_type, 'AUTO'));
                return [() => api.get(`license-ledger/${encodeURIComponent(String(license.license_id))}/?license_type=${licenseType}`)];
            }), LEDGER_DETAIL_CONCURRENCY);
            if (version !== requestVersion.current) return;
            const detailByLicense = new Map(details.flatMap((result) => {
                if (result.status !== 'fulfilled' || !isRecord(result.value.data) || result.value.data.license_id == null) return [];
                return [[String(result.value.data.license_id), result.value.data] as const];
            }));
            const enrichedLedger = isRecord(rawLedger) ? {
                ...rawLedger,
                licenses: rawLicenses.map((license) => {
                    if (!isRecord(license)) return license;
                    const detail = detailByLicense.get(String(license.license_id));
                    if (!detail) return license;
                    return {
                        ...license,
                        transactions: Array.isArray(detail.display_transactions) ? detail.display_transactions : detail.transactions,
                        summary: detail.summary,
                        sion_norms: license.sion_norms ?? detail.sion_norms,
                    };
                }),
            } : rawLedger;
            const normalized = normalizeLicenseWiseData(enrichedLedger);
            setCompanyWiseData(normalized);
            // Bulk package download is the primary ledger workflow.  Start
            // with every currently visible licence selected; changing a
            // filter intentionally creates a new visible selection.
            const visible = normalized.company_groups?.length
                ? normalized.company_groups.flatMap(company => company.sion_groups.flatMap(group => group.licenses))
                : normalized.licenses;
            setSelectedLicenseIds(new Set(visible.map(license => String(license.license_id))));
            setSummary(summaryResponse.data);
        }).catch(error => {
            if (version !== requestVersion.current) return;
            toast.error(getApiErrorMessage(error, 'Failed to load License Ledger.'));
            setCompanyWiseData(null);
            setLoadError(error);
        }).finally(() => {
            if (version === requestVersion.current) setCompanyWiseLoading(false);
        });
    }, [paramsKey, reloadKey]);

    const updateFilter = <K extends keyof LicenseLedgerFilters>(key: K, value: LicenseLedgerFilters[K]) =>
        setFilters(previous => ({ ...previous, [key]: value }));

    const clearCompany = () => updateFilter('company', null);
    const clearPurchaseDates = () => setFilters(previous => ({
        ...previous, purchaseDateFrom: '', purchaseDateTo: '',
    }));
    const clearAllFilters = () => setFilters(defaultLicenseLedgerFilters());

    const runExport = async (format: 'pdf' | 'xlsx') => {
        if (exporting) return;
        setExporting(format);
        try {
            const scope = { params: new URLSearchParams(paramsKey) };
            if (format === 'pdf') await previewLicenseLedgerPdf(scope);
            else await downloadLicenseLedgerExcel(scope);
        } catch (error) {
            toast.error(licenseLedgerExportError(error, `Failed to generate ${format === 'pdf' ? 'PDF' : 'Excel'}.`));
        } finally {
            setExporting(null);
        }
    };

    const downloadPackage = async (licenseIds: string[]) => {
        if (!licenseIds.length || packageDownloading) return;
        setPackageDownloading(true);
        try {
            // This runs inside the original click gesture.  Package work is
            // never submitted until Chromium grants a writable destination and
            // the deterministic job subfolder has been created.
            let directory;
            try { directory = await choosePackageDirectory(); } catch (error) {
                if (error instanceof DOMException && error.name === 'AbortError') return;
                throw error;
            }
            if (!directory) throw new Error('No destination folder was selected. Use an explicit individual download or final ZIP fallback.');
            const shortJobKey = (globalThis.crypto?.randomUUID?.().replace(/-/g, '').slice(0, 8) ?? Math.random().toString(16).slice(2, 10));
            const utcTimestamp = new Date().toISOString().replace(/[-:]/g, '').replace(/\.\d{3}Z$/, 'Z');
            const clientJobKey = `${utcTimestamp}_${shortJobKey}`;
            const selectedName = directory.name ?? 'selected-folder';
            directory = await directory.getDirectoryHandle(`license-ledger-${utcTimestamp}-${shortJobKey}`, { create: true });
            const jobFolderName = directory.name ?? `license-ledger-${utcTimestamp}-${shortJobKey}`;
            setPackageFolder({ selected: selectedName, job: jobFolderName });
            // State updates are asynchronous. Yield one paint so the chosen
            // directory is visibly confirmed before any server work begins.
            await new Promise<void>(resolve => requestAnimationFrame(() => resolve()));
            const idempotencyKey = clientJobKey;
            const job = await createLicenseLedgerPackage(licenseIds, idempotencyKey, clientJobKey);
            if (!job?.job_id || !job.status_url || typeof job.total !== 'number') {
                throw new Error('The package server has not loaded the asynchronous job endpoint. Restart the backend and try again.');
            }
            const manager = new SequentialPackageDownloadManager({ jobId: job.job_id, directory, queued: [], downloading: null, downloaded: [], failed: [], expected: {}, directoryAuthorized: true, selectedDirectoryName: selectedName, jobDirectoryName: jobFolderName });
            manager.onChange = setDownloadState;
            manager.onError = (item, error) => toast.error(`${item.licence_number}: ${error.message}`);
            managerRef.current = manager; setDownloadState(manager.snapshot());
            setPackageJob(job);
            toast.success(`Package queued for ${job.total ?? licenseIds.length} licence${(job.total ?? licenseIds.length) === 1 ? '' : 's'}.`);
        } catch (error) {
            toast.error(licenseLedgerExportError(error, 'Unable to generate the licence package. Please try again.'));
        } finally {
            setPackageDownloading(false);
        }
    };
    const toggleLicense = (licenseId: string) => setSelectedLicenseIds(previous => {
        const next = new Set(previous);
        if (next.has(licenseId)) next.delete(licenseId); else next.add(licenseId);
        return next;
    });

    const normalizedLedger = normalizeLicenseWiseData(companyWiseData);
    // The active API normally returns the company/SION hierarchy. Flatten it
    // here so bulk selection means every row the user can actually see.
    const visibleLicenses = normalizedLedger.company_groups?.length
        ? normalizedLedger.company_groups.flatMap(company => company.sion_groups.flatMap(group => group.licenses))
        : normalizedLedger.licenses;
    const visibleLicenseCount = normalizedLedger.company_groups?.reduce(
        (count, company) => count + company.sion_groups.reduce((subtotal, group) => subtotal + group.licenses.length, 0), 0,
    ) ?? visibleLicenses.length;

    const allVisibleSelected = visibleLicenses.every(license => selectedLicenseIds.has(String(license.license_id)));
    const toggleVisibleSelection = () => setSelectedLicenseIds(previous => {
        const next = new Set(previous);
        const visibleIds = visibleLicenses.map(license => String(license.license_id));
        const allSelected = visibleIds.every(id => next.has(id));
        visibleIds.forEach(id => allSelected ? next.delete(id) : next.add(id));
        return next;
    });
    const activeFilterItems = useMemo(() => buildActiveFilterItems(filters), [filters]);
    const removeActiveFilter = (key: string) => {
        const defaults = defaultLicenseLedgerFilters();
        if (key === 'purchaseDateRange') {
            setFilters(previous => ({ ...previous, purchaseDateFrom: defaults.purchaseDateFrom, purchaseDateTo: defaults.purchaseDateTo }));
        } else {
            const filterKey = key as keyof LicenseLedgerFilters;
            updateFilter(filterKey, defaults[filterKey]);
        }
    };

    const moreActions: ActionMenuItem[] = [
        { id: 'ledger-downloads', label: 'License Downloads', icon: Download, onSelect: () => navigate('/license-ledger/download-requests') },
        {
            id: 'ledger-select-visible',
            label: allVisibleSelected ? 'Clear Visible' : 'Select Visible',
            icon: ListChecks,
            disabled: visibleLicenses.length === 0,
            disabledReason: 'No licences are visible',
            onSelect: toggleVisibleSelection,
        },
        {
            id: 'ledger-start-package',
            label: 'Choose Folder & Start',
            icon: FolderDown,
            disabled: packageDownloading || selectedLicenseIds.size === 0,
            disabledReason: packageDownloading ? 'A package download is starting' : 'Select at least one licence',
            onSelect: () => { void downloadPackage([...selectedLicenseIds]); },
        },
    ];

    return (
        <>
            <WorkspaceToolbar
                start={<WorkspaceTitle title="License Ledger" breadcrumbs={[{ label: 'Home', to: '/' }]} count={visibleLicenseCount} countNoun="licence" />}
                search={
                    <DebouncedSearchInput value={filters.search} onChange={(value: string) => updateFilter('search', value)}
                        placeholder="License # or exporter..." className="!h-9" />
                }
                activeFilterCount={activeFilterItems.length}
                filterLayout="wide"
                filters={
                    <>
                        <div>
                            <label id="ledger-company-label" className="mb-1 block text-xs font-semibold text-muted-foreground">Company</label>
                            <AsyncSelectField endpoint="masters/companies/" labelField="name" valueField="id"
                                value={filters.company} onChange={(value: LicenseLedgerFilters['company']) => updateFilter('company', value)}
                                placeholder="All..." loadOnMount ariaLabel="Company Filter" />
                        </div>
                        <div>
                            <label htmlFor="ledger-min-balance" className="mb-1 block text-xs font-semibold text-muted-foreground">Min Balance</label>
                            <Input id="ledger-min-balance" type="number" min="0" step="0.01" value={filters.minBalance}
                                onChange={(event) => updateFilter('minBalance', event.target.value)} placeholder="0.00" className="h-9" />
                        </div>
                        <div>
                            <label htmlFor="ledger-license-type-filter" className="mb-1 block text-xs font-semibold text-muted-foreground">Type</label>
                            <Select value={filters.licenseType} onValueChange={(value) => updateFilter('licenseType', value)}>
                                <SelectTrigger id="ledger-license-type-filter" className="h-9" aria-label="License Type">
                                    <SelectValue placeholder="All" />
                                </SelectTrigger>
                                <SelectContent>
                                    <SelectItem value="ALL">All</SelectItem>
                                    <SelectItem value="DFIA">DFIA</SelectItem>
                                    <SelectItem value="ALL_INCENTIVE">Incentive</SelectItem>
                                    <SelectItem value="RODTEP">RODTEP</SelectItem>
                                    <SelectItem value="ROSTL">ROSTL</SelectItem>
                                    <SelectItem value="MEIS">MEIS</SelectItem>
                                    <SelectItem value="SEIS">SEIS</SelectItem>
                                </SelectContent>
                            </Select>
                        </div>
                        <div>
                            <label htmlFor="ledger-norm-filter" className="mb-1 block text-xs font-semibold text-muted-foreground">Norm</label>
                            <AsyncSelectField endpoint="masters/sion-classes/?is_active=true" labelField="norm_class" valueField="norm_class"
                                value={filters.norm} onChange={(value: LicenseLedgerFilters['norm']) => updateFilter('norm', value)}
                                placeholder="All..." ariaLabel="Norm" />
                            <p className="mt-0.5 text-xs text-muted-foreground">DFIA only</p>
                        </div>
                        <div>
                            <label htmlFor="ledger-status-filter" className="mb-1 block text-xs font-semibold text-muted-foreground">Status</label>
                            <AsyncSelectField endpoint="masters/purchase-statuses/?is_active=true" labelField="label" valueField="code"
                                value={filters.purchaseStatus} onChange={(value: LicenseLedgerFilters['purchaseStatus']) => updateFilter('purchaseStatus', value)}
                                placeholder="All..." ariaLabel="Status" />
                            <p className="mt-0.5 text-xs text-muted-foreground">DFIA only</p>
                        </div>
                        <div>
                            <label htmlFor="ledger-sort" className="mb-1 block text-xs font-semibold text-muted-foreground">Sort</label>
                            <select id="ledger-sort" value={filters.ordering} onChange={(event) => updateFilter('ordering', event.target.value)}
                                className="flex h-9 w-full rounded-md border border-input bg-card px-3 py-1 text-sm">
                                <option value="-license_date">Latest</option>
                                <option value="license_date">Oldest</option>
                                <option value="-balance_value">High Balance</option>
                                <option value="balance_value">Low Balance</option>
                            </select>
                        </div>
                        <div className="flex items-center gap-2 pt-5">
                            <Switch id="ledger-active-only" checked={filters.activeOnly} onCheckedChange={(value) => updateFilter('activeOnly', value)} />
                            <label htmlFor="ledger-active-only" className="text-sm font-medium">Active Only</label>
                        </div>
                        <fieldset>
                            <legend className="mb-1.5 text-xs font-semibold text-muted-foreground">Purchase Bill Status</legend>
                            <div className="flex flex-wrap gap-2">
                                {[
                                    ['ALL', 'All'], ['WITH_PURCHASE_BILL', 'With Bill'], ['NO_PURCHASE_BILL', 'No Bill'],
                                ].map(([value, label]) => (
                                    <Button key={value} type="button" size="sm" variant={filters.purchaseBill === value ? 'default' : 'outline'}
                                        onClick={() => updateFilter('purchaseBill', value)}>{label}</Button>
                                ))}
                            </div>
                        </fieldset>
                        <div className="sm:col-span-2">
                            <label htmlFor="ledger-license-numbers" className="mb-1 block text-xs font-semibold text-muted-foreground">Include License Numbers</label>
                            <Input id="ledger-license-numbers" value={filters.licenseNumbers}
                                onChange={(event) => updateFilter('licenseNumbers', event.target.value)}
                                placeholder="e.g., 3111004973, 3111004966" className="h-9 text-sm" />
                            <p className="mt-0.5 text-xs text-muted-foreground">Comma-separated; spaces and duplicates ignored</p>
                        </div>
                        <div className="sm:col-span-2">
                            <label htmlFor="ledger-exclude-license-numbers" className="mb-1 block text-xs font-semibold text-muted-foreground">Exclude License Numbers</label>
                            <Input id="ledger-exclude-license-numbers" value={filters.excludeLicenseNumbers}
                                onChange={(event) => updateFilter('excludeLicenseNumbers', event.target.value)}
                                placeholder="e.g., 3111004973, 3111004966" className="h-9 text-sm" />
                            <p className="mt-0.5 text-xs text-muted-foreground">Comma-separated; spaces and duplicates ignored</p>
                        </div>
                        <div className="border-t border-border/60 pt-3 sm:col-span-2 xl:col-span-4">
                            <DateRangeFilter label="Purchase Date Range" icon={CalendarRange} hint="(Defaults to current FY: Apr–Mar)"
                                fromId="ledger-purchase-from" toId="ledger-purchase-to"
                                fromValue={filters.purchaseDateFrom} toValue={filters.purchaseDateTo}
                                onFromChange={(value) => updateFilter('purchaseDateFrom', value)}
                                onToChange={(value) => updateFilter('purchaseDateTo', value)}
                                onClear={clearPurchaseDates}
                                presets={[
                                    { label: 'Current FY', icon: CalendarCheck, range: getCurrentFinancialYearRange },
                                    { label: 'Previous FY', icon: Calendar, range: getPreviousFinancialYearRange },
                                ]} />
                        </div>
                    </>
                }
                filterActions={
                    <div className="flex flex-wrap gap-2">
                        <Button type="button" size="sm" variant="outline" onClick={clearCompany} disabled={!filters.company}>
                            <Building2 className="size-3.5" aria-hidden="true" />Clear Company
                        </Button>
                        <Button type="button" size="sm" variant="outline" onClick={clearAllFilters}>
                            <XCircle className="size-3.5" aria-hidden="true" />Clear All
                        </Button>
                    </div>
                }
                actions={
                    <>
                        <Button
                            variant="outline"
                            size="sm"
                            disabled={exporting !== null || visibleLicenseCount === 0}
                            onClick={() => runExport('pdf')}
                            title="Preview as PDF"
                            aria-label="Preview license ledger as PDF"
                        >
                            {exporting === 'pdf' ? <Loader2 className="size-3.5 animate-spin" aria-hidden="true" /> : <FileText className="size-3.5" aria-hidden="true" />}
                            Preview PDF
                        </Button>
                        <Button
                            variant="outline"
                            size="sm"
                            disabled={exporting !== null || visibleLicenseCount === 0}
                            onClick={() => runExport('xlsx')}
                            title="Download as Excel"
                            aria-label="Download license ledger as Excel"
                        >
                            {exporting === 'xlsx' ? <Loader2 className="size-3.5 animate-spin" aria-hidden="true" /> : <FileSpreadsheet className="size-3.5" aria-hidden="true" />}
                            Download Excel
                        </Button>
                        <ActionMenu items={moreActions} label="More ledger actions" trigger="button" />
                    </>
                }
            />


            {activeFilterItems.length > 0 && (
                <div role="region" aria-label="Active filters" className="mb-3 flex flex-wrap items-center gap-1.5">
                    {activeFilterItems.map(item => (
                        <span key={item.key} className="inline-flex items-center gap-1 rounded-full border border-border/70 bg-muted/40 py-0.5 pl-2 pr-1 text-xs text-foreground">
                            {item.label}: {item.value}
                            <button type="button" onClick={() => removeActiveFilter(item.key)}
                                aria-label={`Remove ${item.label} filter: ${item.value}`}
                                className="inline-flex size-4 items-center justify-center rounded-full text-muted-foreground hover:bg-muted hover:text-foreground focus-visible:outline focus-visible:outline-2 focus-visible:outline-ring">
                                <X className="size-3" aria-hidden="true" />
                            </button>
                        </span>
                    ))}
                    <Button type="button" variant="ghost" size="sm" className="h-6 px-2 text-xs" onClick={clearAllFilters}>Reset filters</Button>
                </div>
            )}

                        {/* The persistent Download Requests screens supersede this progress block. */}
                        {packageJob && <div className="hidden text-xs text-muted-foreground" role="status" aria-hidden="true">
                            <div>Total: {packageJob.total} · Queued: {packageJob.queued} · Processing: {packageJob.running} · Ready to download: {Math.max(0, packageJob.completed - (downloadState?.downloaded.length ?? 0))} · Downloading: {downloadState?.downloading ? 1 : 0} · Downloaded: {downloadState?.downloaded.length ?? 0} · Failed: {packageJob.failed + (downloadState?.failed.length ?? 0)}</div>
                            {packageFolder && <div className="font-medium text-foreground">Selected folder: {packageFolder.selected}<br />Package folder: {packageFolder.job}</div>}
                            {packageJob.status} — {packageJob.completed} / {packageJob.total}
                            <div className="mt-1 h-1 w-24 overflow-hidden rounded bg-muted"><div className="h-full bg-primary" style={{ width: `${packageJob.percentage}%` }} /></div>
                            {packageJob.download_url && <Button size="sm" onClick={() => downloadLicenseLedgerPackage(packageJob.download_url!)}>Download all ZIP</Button>}
                            <Button size="sm" variant="outline" onClick={() => navigate(`/license-ledger/package-readiness/${packageJob.job_id}`)}>Data Readiness</Button>
                            {downloadState?.directory && downloadState.directoryAuthorized === false && <Button size="sm" variant="outline" onClick={async () => {
                                if (!await managerRef.current?.authorizeDirectory()) toast.error('Folder access was not granted.');
                            }}>Reconnect Folder</Button>}
                            {packageJob.failed > 0 && <Button size="sm" variant="outline" onClick={async () => setPackageJob(await retryLicenseLedgerPackage(packageJob.job_id))}>Retry failed</Button>}
                            {packageJob.licences?.map(item => <div key={item.id} className="mt-1 flex items-start gap-2">
                                <div><span>{downloadState?.downloaded.includes(String(item.license_id ?? item.id)) ? `Saved: ${packageFolder?.selected ?? downloadState?.selectedDirectoryName ?? 'selected-folder'}/${packageFolder?.job ?? downloadState?.jobDirectoryName ?? 'license-ledger-package'}/${item.licence_number}.pdf` : `${item.licence_number}: ${downloadState?.downloading === String(item.license_id ?? item.id) ? 'Downloading' : ["server_ready", "completed"].includes(item.status) ? 'Server ready' : item.status === 'running' ? 'Generating' : item.status === 'failed' ? `Failed — ${item.error ?? 'Unable to generate PDF.'}` : 'Queued'}`}</span>
                                {item.audit && <div className="text-xs text-muted-foreground">
                                    <div>Purchase invoices: {item.audit.expected_purchase_invoices ?? '—'} / {item.audit.included_purchase_invoices ?? '—'} · Final-party sales invoices: {item.audit.expected_final_party_sales_invoices ?? '—'} / {item.audit.included_final_party_sales_invoices ?? '—'} · Interlinked sales excluded: {item.audit.excluded_interlinked_sales_invoices ?? '—'}</div>
                                    <div>PDF pages: {item.audit.expected_pdf_pages ?? '—'} / {item.audit.actual_pdf_pages ?? '—'} · Server validation: {item.audit.server_validation ?? '—'} · Local save validation: {downloadState?.downloaded.includes(String(item.license_id ?? item.id)) ? 'passed' : 'pending'}</div>
                                    {item.audit.final_party_sales_invoice_numbers?.length ? <div>Final-party sales invoices included: {item.audit.final_party_sales_invoice_numbers.join(', ')}</div> : null}
                                    {item.audit.excluded_interlinked_sale_ids?.length ? <div>Interlinked sales excluded: {item.audit.excluded_interlinked_sale_ids.map(id => `Sale ${id}`).join(', ')}</div> : null}
                                </div>}</div>
                                {["server_ready", "completed"].includes(item.status) && item.download_url && !downloadState?.downloaded.includes(String(item.license_id ?? item.id)) && <Button size="sm" variant="outline" onClick={() => managerRef.current?.enqueue([item as PackageLicence])}>Download PDF</Button>}
                            </div>)}
                        </div>}

            {/* ── Summary cards ── */}
            {summary && (
                <div className="mb-3 grid grid-cols-1 gap-2 lg:grid-cols-2">
                    {/* DFIA card */}
                    <Card className="rounded-lg border-border/70 border-l-[3px] border-l-primary py-0 shadow-none">
                        <CardHeader className="border-b border-border/60 px-3 py-1.5">
                            <div className="flex items-center gap-2">
                                <Globe className="size-4 text-muted-foreground" aria-hidden="true" />
                                <span className="text-xs font-semibold">DFIA</span>
                                <Badge variant="default" className="ml-auto py-0 text-[9px]">
                                    {summary.dfia?.total_licenses} licenses
                                </Badge>
                            </div>
                        </CardHeader>
                        <CardContent className="px-3 py-1.5">
                            <div className="grid grid-cols-2 divide-x divide-y divide-border text-center sm:grid-cols-4 sm:divide-y-0">
                                <SummaryItem label="Value" value={`$${formatIndianNumber(summary.dfia?.total_value_usd, 2)}`} tone="primary" />
                                <SummaryItem label="Balance" value={`$${formatIndianNumber(summary.dfia?.balance_value_usd, 2)}`} tone="success" />
                                <SummaryItem label="Purchase" value={`₹${formatIndianNumber(summary.dfia?.purchase_amount_inr, 0)}`} tone="warning" />
                                <SummaryItem
                                    label="P/L"
                                    value={`${summary.dfia?.profit_loss_inr >= 0 ? '+' : ''}₹${formatIndianNumber(Math.abs(summary.dfia?.profit_loss_inr), 0)}`}
                                    tone={summary.dfia?.profit_loss_inr >= 0 ? "success" : "danger"}
                                />
                            </div>
                        </CardContent>
                    </Card>

                    {/* Incentive card */}
                    <Card className="rounded-lg border-border/70 border-l-[3px] border-l-info py-0 shadow-none">
                        <CardHeader className="border-b border-border/60 px-3 py-1.5">
                            <div className="flex items-center gap-2">
                                <Trophy className="size-4 text-muted-foreground" aria-hidden="true" />
                                <span className="text-xs font-semibold">Incentive</span>
                                <Badge variant="info" className="ml-auto py-0 text-[9px]">
                                    {summary.incentive?.total_licenses} licenses
                                </Badge>
                            </div>
                        </CardHeader>
                        <CardContent className="px-3 py-1.5">
                            <div className="grid grid-cols-2 divide-x divide-y divide-border text-center sm:grid-cols-4 sm:divide-y-0">
                                <SummaryItem label="Value" value={`₹${formatIndianNumber(summary.incentive?.total_value_inr, 2)}`} tone="primary" />
                                <SummaryItem label="Balance" value={`₹${formatIndianNumber(summary.incentive?.balance_value_inr, 2)}`} tone="success" />
                                <SummaryItem label="Purchase" value={`₹${formatIndianNumber(summary.incentive?.purchase_amount_inr, 0)}`} tone="warning" />
                                <SummaryItem
                                    label="P/L"
                                    value={`${summary.incentive?.profit_loss_inr >= 0 ? '+' : ''}₹${formatIndianNumber(Math.abs(summary.incentive?.profit_loss_inr), 0)}`}
                                    tone={summary.incentive?.profit_loss_inr >= 0 ? "success" : "danger"}
                                />
                            </div>
                        </CardContent>
                    </Card>
                </div>
            )}

            {/* ── Transaction ledger ───────────────────────────────── */}
            <div className="overflow-hidden rounded-lg border border-border/70 bg-card">
                {companyWiseLoading ? (
                    <LoadingState variant="spinner" label="Loading license-wise ledger…" />
                ) : loadError ? (
                    <div className="p-3">
                        <InlineError error={loadError} title="Failed to load License Ledger" onRetry={() => setReloadKey(key => key + 1)} />
                    </div>
                ) : companyWiseData ? (
                    <>
                    {openLicence && !ledgerHasLicence(companyWiseData, openLicence) && (
                        // Opened by URL but outside the current filters (e.g. a purchase-date range): shown pinned.
                        <section aria-label={`Licence ${openLicence.licenseId} workspace`} className="m-2 overflow-hidden rounded-lg border border-ring/40 sm:m-3">
                            <div className="flex items-center gap-3 bg-muted/40 px-3 py-1.5 text-xs">
                                <span className="font-semibold">Opened licence</span>
                                <span className="text-muted-foreground">Not in the current filtered results</span>
                                <Button type="button" size="sm" variant="ghost" className="ml-auto" onClick={closeLedgerLicence} aria-label="Close opened licence">
                                    <X className="size-3.5" aria-hidden="true" /> Close
                                </Button>
                            </div>
                            <div className="px-3 pb-2 pt-1.5">
                                <LedgerLicenceWorkspace
                                    licenseId={openLicence.licenseId}
                                    companyId={openLicence.companyId}
                                    licenseNumber={openLicence.licenseId}
                                    licenseType={entryQuery.get('license_type') || 'DFIA'}
                                    initialTab={requestedTab}
                                />
                            </div>
                        </section>
                    )}
                    <LicenseWiseLedger
                        data={companyWiseData}
                        open={openLicence}
                        onOpen={openLedgerLicence}
                        onClose={closeLedgerLicence}
                        initialTab={requestedTab}
                        selectedLicenseIds={selectedLicenseIds}
                        onToggleLicense={toggleLicense}
                        onDownloadLicense={(licenseId) => downloadPackage([licenseId])}
                        onDownloadCustomLedger={async (licenseId) => {
                            try { await downloadCustomLedgerPdf(licenseId); toast.success('Custom Ledger PDF download started.'); }
                            catch (error) { toast.error(licenseLedgerExportError(error, 'Unable to generate the Custom Ledger PDF.')); }
                        }}
                    />
                    </>
                ) : (
                    <EmptyState icon={Building2} title="No data" description="No trades found for the current filters" />
                )}
            </div>
        </>
    );
}

/** Applied (non-default) filters, shown as removable chips and counted on the Filters toggle. */
function buildActiveFilterItems(filters: LicenseLedgerFilters): ActiveFilterItem[] {
    const defaults = defaultLicenseLedgerFilters();
    const items: ActiveFilterItem[] = [];
    const isActive = (key: keyof LicenseLedgerFilters) => {
        const value = filters[key];
        if (typeof value === 'boolean') return value !== false;
        if (typeof value === 'object') return value !== null;
        return value !== defaults[key] && value !== '' && value !== undefined;
    };
    const licenceCount = (csv: string) => csv.split(',').filter(n => n.trim()).length;
    const plural = (count: number) => `${count} license${count !== 1 ? 's' : ''}`;

    if (isActive('company')) items.push({ key: 'company', label: 'Company', value: String(filters.company) });
    if (isActive('minBalance')) items.push({ key: 'minBalance', label: 'Min Balance', value: `₹${filters.minBalance}` });
    if (filters.licenseType && filters.licenseType !== 'ALL') items.push({ key: 'licenseType', label: 'License Type', value: filters.licenseType });
    if (isActive('norm')) items.push({ key: 'norm', label: 'Norm', value: String(filters.norm) });
    if (isActive('purchaseStatus')) items.push({ key: 'purchaseStatus', label: 'Purchase Status', value: String(filters.purchaseStatus) });
    if (filters.ordering && filters.ordering !== defaults.ordering) {
        const sortLabels: Record<string, string> = {
            '-license_date': 'Latest', 'license_date': 'Oldest', '-balance_value': 'High Balance', 'balance_value': 'Low Balance',
        };
        items.push({ key: 'ordering', label: 'Sort', value: sortLabels[filters.ordering] || filters.ordering });
    }
    if (isActive('search')) items.push({ key: 'search', label: 'Search', value: `"${filters.search}"` });
    if (filters.activeOnly === true) items.push({ key: 'activeOnly', label: 'Active Only', value: 'Yes' });
    if (isActive('licenseNumbers')) items.push({ key: 'licenseNumbers', label: 'Include Licenses', value: plural(licenceCount(filters.licenseNumbers)) });
    if (isActive('excludeLicenseNumbers')) items.push({ key: 'excludeLicenseNumbers', label: 'Exclude Licenses', value: plural(licenceCount(filters.excludeLicenseNumbers)) });
    if (filters.purchaseBill && filters.purchaseBill !== 'ALL') {
        const billLabels: Record<string, string> = { 'WITH_PURCHASE_BILL': 'With Bill', 'NO_PURCHASE_BILL': 'No Bill' };
        items.push({ key: 'purchaseBill', label: 'Purchase Bill Status', value: billLabels[filters.purchaseBill] || filters.purchaseBill });
    }
    if (filters.purchaseDateFrom !== defaults.purchaseDateFrom || filters.purchaseDateTo !== defaults.purchaseDateTo) {
        items.push({
            key: 'purchaseDateRange', label: 'Purchase Date Range',
            value: `${filters.purchaseDateFrom || '—'} to ${filters.purchaseDateTo || '—'}`,
        });
    }
    return items;
}
