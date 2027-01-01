import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import PageHeader from "@/components/PageHeader";
import { useConfirmDialog } from "@/hooks/useConfirmDialog";
import { useState, useEffect, useCallback, useRef } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { toast } from "sonner";
import api from "../api/axios";
import HybridSelect from "../components/HybridSelect";
import ConditionBadge from "../components/ConditionBadge";
import DatePicker from "react-datepicker";
import "react-datepicker/dist/react-datepicker.css";
import {parseDate} from "../utils/dateFormatter";
import * as validateFormUtil from "../utils/formValidation";
import { ValidationRules } from "../utils/formValidation";
import TransferLetterModal from "../components/TransferLetterModal";
import {navigateToList} from "../utils/navigationUtils";
import { openDocument } from "../utils/documentDownload";
import {useBackButton} from "../hooks/useBackButton";
import { useSubmitLock } from "../hooks/useSubmitLock";
import { useUnsavedChanges } from "../hooks/useUnsavedChanges";
import TradeConfigCard from "./TradeConfigCard";
import { buildTradeJsonPayload, computeIncentiveAmount, computeLineAmount, cleanIncentiveLine, cleanTradeLine, cleanTradePayment, formatTradeDateForApi, getEntityId } from "./tradeFormHelpers";
import { AlertCircle, ArrowLeft, ArrowLeftRight, Award, Building2, Calculator, CheckCircle, FileText, IndianRupee, Link, List, Package, Percent, Plus, ShoppingCart, SlidersHorizontal, Store, Trash2, TrendingUp, Wand2, Weight, X, XCircle } from "lucide-react";
import { cn } from "@/lib/utils";
import { divRound, mulRound, sumRound } from "@/utils/money";

interface TradeFormProps {
    /** Workspace mode: record id (instead of the route param) plus callbacks that replace the full-page navigations. */
    recordId?: string;
    onClose?: () => void;
    onSaved?: () => void;
    onOpenTrade?: (id: number | string) => void;
    onDirtyChange?: (dirty: boolean) => void;
}

export default function TradeForm({ recordId, onClose, onSaved, onOpenTrade, onDirtyChange }: TradeFormProps = {}) {
    const { showConfirm, confirmDialog } = useConfirmDialog();
    const { id: routeId } = useParams();
    const id = recordId ?? routeId;
    const navigate = useNavigate();
    const submitLock = useSubmitLock();
    const openTrade = (tradeId: number | string) => (onOpenTrade ? onOpenTrade(tradeId) : navigate(`/trades/${tradeId}/edit`));
    const isEdit = Boolean(id);

    const [formData, setFormData] = useState<Record<string, any>>({
        direction: "PURCHASE",
        license_type: "DFIA",
        incentive_license: null,
        from_company: null,
        to_company: null,
        boes: [],
        invoice_number: "",
        invoice_date: new Date(),
        remarks: "",
        purchase_invoice_copy: null,
        lines: [],
        payments: [],
        incentive_lines: [] // New field for incentive license lines
    });

    const [billingMode, setBillingMode] = useState("CIF_INR");
    const [autoCreatePaired, setAutoCreatePaired] = useState(false);
    const [saving, setSaving] = useState(false);
    const [copyingCounterpart, setCopyingCounterpart] = useState(false);
    const [error, setError] = useState("");
    const [fieldErrors, setFieldErrors] = useState<Record<string, any>>({});
    const [showTransferLetterModal, setShowTransferLetterModal] = useState(false);
    const isInitialLoadRef = useRef(true);
    // Tracks whether a BOE-triggered line prefill has fired at least once in this
    // session, so subsequent BOE adds keep appending lines even though `lines` is
    // no longer empty (accumulate), while still never prefilling if the user had
    // already populated lines manually before adding any BOE.
    const hasAutoPrefilledRef = useRef(false);
    const [initialFormData, setInitialFormData] = useState(null);
    const [hasUnsavedChanges, setHasUnsavedChanges] = useState(false);

    const handleCopyToCounterpart = async () => {
        const target = formData.direction === 'SALE' ? 'Purchase' : 'Sale';
        const sourceParty = formData.from_company?.name || 'the source company';
        const destinationParty = formData.to_company?.name || 'the destination company';
        if (!(await showConfirm({ title: `Create linked ${target}?`, message: `${sourceParty} → ${destinationParty}\nAll licence lines and commercial amounts will be copied.`, severity: 'info', confirmText: 'Create' }))) return;
        setCopyingCounterpart(true);
        try {
            const action = formData.direction === 'SALE' ? 'copy-to-purchase' : 'copy-to-sale';
            const { data } = await api.post(`trades/${id}/${action}/`);
            toast.success(data.created ? `Linked ${target} created` : `Existing linked ${target} opened`);
            setFormData((current) => ({ ...current, counterpart_info: data.counterpart }));
            openTrade(data.counterpart.id);
        } catch (err: any) {
            toast.error(err?.response?.data?.error || `Unable to create linked ${target}`);
        } finally {
            setCopyingCounterpart(false);
        }
    };

    // Enable browser back button support with filter preservation
    useBackButton('trades');

    // Track unsaved changes
    useEffect(() => {
        if (initialFormData) {
            const hasChanges = JSON.stringify(formData) !== JSON.stringify(initialFormData);
            setHasUnsavedChanges(hasChanges);
        }
    }, [formData, initialFormData]);
    useEffect(() => { onDirtyChange?.(hasUnsavedChanges); }, [hasUnsavedChanges, onDirtyChange]);
    useUnsavedChanges(hasUnsavedChanges); // arms beforeunload; the drawer's requestClose does the discard prompt
    useEffect(() => () => onDirtyChange?.(false), [onDirtyChange]);
    const leaveForm = () => (onClose ? onClose() : navigateToList(navigate, 'trades', { preserveFilters: true }));

    // Warn user before leaving page with unsaved changes
    useEffect(() => {
        const handleBeforeUnload = (e) => {
            if (hasUnsavedChanges) {
                e.preventDefault();
                e.returnValue = '';
            }
        };
        window.addEventListener('beforeunload', handleBeforeUnload);
        return () => window.removeEventListener('beforeunload', handleBeforeUnload);
    }, [hasUnsavedChanges]);

    // Fetches a single BOE's details and appends its lines to formData.lines
    // (rather than replacing them), so multiple BOEs can each contribute lines
    // without wiping out ones already pulled from a previously-added BOE.
    const handlePrefillFromBOE = useCallback(async (boeId: number | string) => {
        if (!boeId) {
            return;
        }

        // Show loading state
        const loadingToastId = toast.loading("Loading BOE details...");

        try {
            const { data } = await api.get(`bill-of-entries/${boeId}/`);

            // Create lines from BOE item_details
            const lines = data.item_details?.map(item => ({
                sr_number: item.sr_number || null,
                description: item.item_description || "",
                hsn_code: item.hs_code || "49070000",
                mode: billingMode,
                qty_kg: parseFloat(item.qty) || 0,
                rate_inr_per_kg: 0,
                cif_fc: parseFloat(item.cif_fc) || 0,
                exc_rate: parseFloat(data.exchange_rate) || 0,
                cif_inr: parseFloat(item.cif_inr) || 0,
                fob_inr: 0, // BOE doesn't have FOB, calculate if needed
                pct: billingMode === "CIF_INR" ? 7.9 : billingMode === "FOB_INR" ? 7.9 : 0,
                amount_inr: 0
            })) || [];

            setFormData(prev => ({
                ...prev,
                lines: [...prev.lines, ...lines]
            }));

            toast.success("BOE details loaded successfully", {
                id: loadingToastId,
                duration: 2000,
            });
        } catch (err) {
            toast.error("Failed to fetch BOE details", {
                id: loadingToastId,
                duration: 3000,
            });
        }
    }, [billingMode]);

    const formDataRef = useRef(formData);
    formDataRef.current = formData;

    // ---------------------------------------------------------------------------
    // Fetch existing trade (edit mode) with useQuery
    // ---------------------------------------------------------------------------

    const { data: tradeData, isError: tradeLoadFailed } = useQuery({
        queryKey: ['trades', id],
        queryFn: async () => {
            const { data } = await api.get(`trades/${id}/`);

            // Parse date fields using centralized date parser
            if (data.invoice_date) {
                data.invoice_date = parseDate(data.invoice_date) || new Date();
            }

            // Parse payment dates
            if (data.payments) {
                data.payments = data.payments.map((payment: Record<string, unknown>) => ({
                    ...payment,
                    date: payment.date ? parseDate(payment.date as string) || new Date() : new Date(),
                }));
            }

            // Ensure incentive_lines is initialized
            if (!data.incentive_lines) {
                data.incentive_lines = [];
            }

            // For edit mode: if incentive_lines exist and have incentive_license IDs,
            // fetch the full license objects so HybridSelect can display them.
            // Gracefully handle deleted/missing licenses.
            if (data.incentive_lines && data.incentive_lines.length > 0) {
                const enrichedLines = await Promise.all(
                    data.incentive_lines.map(async (line: Record<string, unknown>) => {
                        if (line.incentive_license && typeof line.incentive_license === 'number') {
                            try {
                                const { data: licenseData } = await api.get(`incentive-licenses/${line.incentive_license}/`);
                                return { ...line, incentive_license: licenseData.id };
                            } catch {
                                console.warn(`Incentive license ${line.incentive_license} not found (may have been deleted)`);
                                return {
                                    ...line,
                                    incentive_license: null,
                                    _deletedLicenseNote: `Previously linked to license ID ${line.incentive_license} (deleted)`,
                                };
                            }
                        }
                        return line;
                    })
                );
                data.incentive_lines = enrichedLines;
            }

            return data;
        },
        enabled: isEdit && Boolean(id),
        // Don't re-fetch automatically — the user is editing the form
        staleTime: Infinity,
        gcTime: 0,
    });

    // Seed local form state once trade data arrives (edit mode only)
    useEffect(() => {
        if (tradeData) {
            setFormData(tradeData);
            setInitialFormData(JSON.parse(JSON.stringify(tradeData)));
            if (tradeData.lines && tradeData.lines.length > 0) {
                setBillingMode(tradeData.lines[0].mode);
            }
            isInitialLoadRef.current = false;
        }
    }, [tradeData]);

    // Surface trade load failure
    useEffect(() => {
        if (tradeLoadFailed) {
            setError("Failed to load trade");
        }
    }, [tradeLoadFailed]);

    // For create mode, mark initial load complete immediately
    useEffect(() => {
        if (!isEdit) {
            isInitialLoadRef.current = false;
            setInitialFormData(JSON.parse(JSON.stringify(formDataRef.current)));
        }
    }, [isEdit]);

    const handleAddBoe = () => {
        setFormData(prev => ({
            ...prev,
            boes: [...(prev.boes || []), null]
        }));
    };

    const handleRemoveBoe = (index: number) => {
        setFormData(prev => ({
            ...prev,
            boes: (prev.boes || []).filter((_, i) => i !== index)
        }));
    };

    const handleBoeChange = (index: number, val: unknown) => {
        setFormData(prev => {
            const boes = [...(prev.boes || [])];
            boes[index] = val;
            return { ...prev, boes };
        });

        // Auto-prefill lines from the newly-selected BOE, but only while we
        // haven't yet diverged from the "auto" flow: either lines are still
        // empty (first BOE ever added in this session), or a previous BOE add
        // already prefilled successfully (accumulate across multiple adds).
        const boeId = getEntityId(val);
        if (boeId) {
            const linesEmpty = !formDataRef.current.lines || formDataRef.current.lines.length === 0;
            if (linesEmpty || hasAutoPrefilledRef.current) {
                hasAutoPrefilledRef.current = true;
                handlePrefillFromBOE(boeId);
            }
        }
    };

    const handleFromCompanyChange = async (val) => {
        setFormData(prev => ({ ...prev, from_company: val }));

        // Auto-fetch company details
        if (val) {
            try {
                const companyId = typeof val === 'object' ? val.id : val;
                const { data } = await api.get(`masters/companies/${companyId}/`);
                setFormData(prev => ({
                    ...prev,
                    from_company: val,
                    from_pan: data.pan || "",
                    from_gst: data.gst_number || "",
                    from_addr_line_1: data.address_line_1 || "",
                    from_addr_line_2: data.address_line_2 || ""
                }));
            } catch (err) {
                toast.error("Failed to fetch company details");
            }
        }
    };

    const handleToCompanyChange = async (val) => {
        setFormData(prev => ({ ...prev, to_company: val }));

        // Auto-fetch company details
        if (val) {
            try {
                const companyId = typeof val === 'object' ? val.id : val;
                const { data } = await api.get(`masters/companies/${companyId}/`);
                setFormData(prev => ({
                    ...prev,
                    to_company: val,
                    to_pan: data.pan || "",
                    to_gst: data.gst_number || "",
                    to_addr_line_1: data.address_line_1 || "",
                    to_addr_line_2: data.address_line_2 || ""
                }));
            } catch (err) {
                toast.error("Failed to fetch company details");
            }
        }
    };

    const handlePrefillInvoiceNumber = async () => {
        // For PURCHASE/COMMISSION_PURCHASE, use to_company (buyer); for SALE/COMMISSION_SALE, use from_company (seller)
        const isPurchaseType = formData.direction === 'PURCHASE' || formData.direction === 'COMMISSION_PURCHASE';
        const relevantCompany = isPurchaseType ? formData.to_company : formData.from_company;

        if (!relevantCompany) {
            const companyField = isPurchaseType ? 'To Company' : 'From Company';
            toast.warning(`Please select ${companyField} first`);
            return;
        }

        if (!formData.direction) {
            toast.warning("Please select transaction type first");
            return;
        }

        try {
            // Company can be either ID or object with id
            const companyId = typeof relevantCompany === 'object' ? relevantCompany.id : relevantCompany;
            const { data } = await api.get(`trades/prefill-invoice-number/`, {
                params: {
                    direction: formData.direction,
                    company_id: companyId,
                    invoice_date: formatTradeDateForApi(formData.invoice_date)
                }
            });
            setFormData(prev => ({
                ...prev,
                invoice_number: data.invoice_number || ""
            }));
            toast.success(`Invoice number generated: ${data.invoice_number}`);
        } catch (err) {
            toast.error(err.response?.data?.error || "Failed to generate invoice number");
        }
    };


    const handleAddLine = () => {
        setFormData(prev => ({
            ...prev,
            lines: [...prev.lines, {
                sr_number: null,
                description: "",
                hsn_code: "49070000",
                mode: billingMode,
                qty_kg: 0,
                rate_inr_per_kg: 0,
                cif_fc: 0,
                exc_rate: 0,
                cif_inr: 0,
                fob_inr: 0,
                pct: billingMode === "CIF_INR" ? 7.9 : billingMode === "FOB_INR" ? 7.9 : 0,
                amount_inr: 0
            }]
        }));
    };

    const handleAddIncentiveLine = () => {
        setFormData(prev => ({
            ...prev,
            incentive_lines: [...prev.incentive_lines, {
                incentive_license: null,
                license_value: 0,
                rate_pct: 0,
                amount_inr: 0
            }]
        }));
    };

    const handleRemoveIncentiveLine = (index) => {
        setFormData(prev => ({
            ...prev,
            incentive_lines: prev.incentive_lines.filter((_, i) => i !== index)
        }));
    };

    const handleIncentiveLineChange = async (index, field, value) => {
        const updatedLines = [...formData.incentive_lines];
        updatedLines[index][field] = value;

        const line = updatedLines[index];

        // If incentive license is selected, fetch full details and auto-fill license_value
        if (field === 'incentive_license' && value) {
            try {
                const { data } = await api.get(`incentive-licenses/${value}/`);
                line.license_value = parseFloat(data.license_value) || 0;

                // Trigger recalculation of amount if rate is already set
                if (line.rate_pct > 0) {
                    line.amount_inr = Number(computeIncentiveAmount(line.license_value, line.rate_pct));
                }
            } catch (err) {
                console.error('Failed to fetch incentive license details:', err);
                toast.error('Failed to fetch license details');
            }
        }

        // Auto-calculate amount from license_value and rate_pct
        if (field === 'license_value' || field === 'rate_pct') {
            line.amount_inr = Number(computeIncentiveAmount(line.license_value, line.rate_pct));
        }

        // If amount is changed, reverse calculate rate_pct
        if (field === 'amount_inr') {
            const licenseValue = parseFloat(line.license_value) || 0;
            const amount = parseFloat(line.amount_inr) || 0;
            if (licenseValue > 0) {
                line.rate_pct = Math.round((amount / licenseValue * 100) * 1000) / 1000;
            }
        }

        setFormData(prev => ({
            ...prev,
            incentive_lines: updatedLines
        }));
    };

    const handleRemoveLine = (index) => {
        setFormData(prev => ({
            ...prev,
            lines: prev.lines.filter((_, i) => i !== index)
        }));
    };

    const handleLineChange = (index, field, value) => {
        const updatedLines = [...formData.lines];
        updatedLines[index][field] = value;

        // Auto-calculate derived fields
        const line = updatedLines[index];
        line.mode = billingMode; // Update mode to current billing mode

        // Calculate CIF_INR from CIF_FC and Exchange Rate if available (only in CIF_INR mode)
        if (line.mode === "CIF_INR" && (field === 'cif_fc' || field === 'exc_rate') && line.cif_fc && line.exc_rate) {
            line.cif_inr = parseFloat((parseFloat(line.cif_fc) * parseFloat(line.exc_rate)).toFixed(2));
        }

        // Auto-calculate Exchange Rate from CIF INR and CIF $ if both exist (only in CIF_INR mode)
        if (line.mode === "CIF_INR" && (field === 'cif_inr' || field === 'cif_fc') && line.cif_inr && line.cif_fc) {
            const cifInr = parseFloat(line.cif_inr) || 0;
            const cifFc = parseFloat(line.cif_fc) || 0;
            if (cifFc > 0) {
                line.exc_rate = Math.round((cifInr / cifFc) * 100) / 100;
            }
        }

        // If license item (sr_number) is selected and we're in CIF/FOB mode, get quantity from license item
        if (field === 'sr_number' && value && (line.mode === "CIF_INR" || line.mode === "FOB_INR")) {
            // The sr_number is the license import item object with quantity
            if (value.quantity) {
                line.qty_kg = parseFloat(value.quantity);
            }
        }

        // Auto-calculate amount or rate based on mode
        // If amount_inr is being changed, calculate rate (reverse calculation)
        // Otherwise, calculate amount from rate

        if (field === 'amount_inr') {
            // Reverse calculation: calculate rate from amount (exact decimal, round to 3 decimals HALF_UP)
            if (line.mode === "QTY") {
                const qty = parseFloat(line.qty_kg) || 0;
                if (qty > 0) {
                    line.rate_inr_per_kg = Number(divRound(line.amount_inr, line.qty_kg, 3, "HALF_UP"));
                }
            } else if (line.mode === "CIF_INR") {
                const cif = parseFloat(line.cif_inr) || 0;
                if (cif > 0) {
                    line.pct = Number(divRound(mulRound(line.amount_inr, 100, 12), line.cif_inr, 3, "HALF_UP"));
                }
            } else if (line.mode === "FOB_INR") {
                const fob = parseFloat(line.fob_inr) || 0;
                if (fob > 0) {
                    line.pct = Number(divRound(mulRound(line.amount_inr, 100, 12), line.fob_inr, 3, "HALF_UP"));
                }
            }
        } else {
            line.amount_inr = Number(computeLineAmount(line));
        }

        setFormData(prev => ({
            ...prev,
            lines: updatedLines
        }));
    };

    const calculateTotal = () => {
        if (formData.license_type === "INCENTIVE") {
            return Number(sumRound(formData.incentive_lines.map((line) => line.amount_inr), 2));
        }
        return Number(sumRound(formData.lines.map((line) => line.amount_inr), 2));
    };

    // Validation function for trade form
    const validateTradeForm = () => {
        const errors: Record<string, any> = {};

        // Basic field validation
        const basicSchema: Record<string, any> = {
            direction: { rules: [ValidationRules.REQUIRED], label: 'Direction' },
            invoice_date: { rules: [ValidationRules.REQUIRED, ValidationRules.DATE], label: 'Invoice Date' }
        };

        // Validate based on direction
        if (formData.direction === 'PURCHASE') {
            basicSchema.from_company = { rules: [ValidationRules.REQUIRED], label: 'From Company' };
        } else if (formData.direction === 'SALE') {
            basicSchema.to_company = { rules: [ValidationRules.REQUIRED], label: 'To Company' };
        }

        // Validate basic fields
        Object.keys(basicSchema).forEach(field => {
            const config = basicSchema[field];
            const value = formData[field];
            const fieldErrors = validateFormUtil.validateField(value, config.rules, config.label);
            if (fieldErrors.length > 0) {
                errors[field] = fieldErrors;
            }
        });

        const isIncentiveTrade = formData.license_type === "INCENTIVE";
        const activeLines = isIncentiveTrade ? formData.incentive_lines : formData.lines;

        // A trade uses one line model only: DFIA uses SR-number lines, while an
        // Incentive trade uses incentive-license lines. Hidden rows from the
        // other type must not be treated as required input.
        if (activeLines.length === 0) {
            errors[isIncentiveTrade ? 'incentive_lines' : 'lines'] = ['At least one trade line must be added'];
        }

        // SR numbers belong only to DFIA trade lines.
        if (!isIncentiveTrade && formData.lines.length > 0) {
            const lineSchema = {
                sr_number: { rules: [ValidationRules.REQUIRED], label: 'License Item' },
                amount_inr: { rules: [ValidationRules.REQUIRED, ValidationRules.NON_NEGATIVE], label: 'Amount (INR)' }
            };
            const lineErrors = validateFormUtil.validateNestedArray(formData.lines, lineSchema);
            if (lineErrors.length > 0) {
                errors.lines = lineErrors;
            }
        }

        // Validate payments
        if (formData.payments && formData.payments.length > 0) {
            const paymentSchema = {
                amount: { rules: [ValidationRules.REQUIRED, ValidationRules.POSITIVE_NUMBER], label: 'Payment Amount' },
                mode: { rules: [ValidationRules.REQUIRED], label: 'Payment Mode' },
                date: { rules: [ValidationRules.REQUIRED, ValidationRules.DATE], label: 'Payment Date' }
            };
            const paymentErrors = validateFormUtil.validateNestedArray(formData.payments, paymentSchema);
            if (paymentErrors.length > 0) {
                errors.payments = paymentErrors;
            }
        }

        return errors;
    };

    const handleSubmit = (e) => {
        e.preventDefault();
        return submitLock.run(submitTrade);
    };

    const submitTrade = async () => {
        setSaving(true);
        setError("");
        setFieldErrors({});

        // Frontend validation
        const validationErrors = validateTradeForm();
        if (Object.keys(validationErrors).length > 0) {
            setFieldErrors(validationErrors);

            // Create detailed error message
            const errorDetails = [];
            Object.entries(validationErrors).forEach(([field, errors]) => {
                if (Array.isArray(errors)) {
                    if (typeof errors[0] === 'string') {
                        errorDetails.push(`${field}: ${errors.join(', ')}`);
                    } else {
                        // Nested array errors (like line items)
                        errors.forEach((lineError, index) => {
                            if (lineError && typeof lineError === 'object') {
                                Object.entries(lineError).forEach(([lineField, lineErrors]) => {
                                    errorDetails.push(`Line ${index + 1} - ${lineField}: ${(lineErrors as string[]).join(', ')}`);
                                });
                            }
                        });
                    }
                } else if (typeof errors === 'object') {
                    Object.entries(errors).forEach(([subField, subErrors]) => {
                        errorDetails.push(`${field}.${subField}: ${subErrors}`);
                    });
                }
            });

            const detailedErrorMsg = "Validation errors:\n" + errorDetails.join('\n');
            setError(detailedErrorMsg);

            // Show first few errors in toast
            errorDetails.slice(0, 3).forEach(err => toast.error(err));
            if (errorDetails.length > 3) {
                toast.error(`And ${errorDetails.length - 3} more errors...`);
            }

            // Scroll to first error
            setTimeout(() => {
                const firstErrorField = document.querySelector('.is-invalid');
                if (firstErrorField) {
                    firstErrorField.scrollIntoView({ behavior: 'smooth', block: 'center' });
                    (firstErrorField as HTMLElement).focus();
                }
            }, 100);

            setSaving(false);
            return;
        }

        try {

            // Check if we have file upload
            const hasFile = formData.purchase_invoice_copy instanceof File;

            let payload;
            let headers = {};

            if (hasFile) {
                // Use FormData for file upload
                const formDataObj = new FormData();

                // Add regular fields - extract IDs from FK objects
                const fromCompanyId = getEntityId(formData.from_company);
                const toCompanyId = getEntityId(formData.to_company);

                formDataObj.append('direction', formData.direction);
                formDataObj.append('license_type', formData.license_type);
                if (fromCompanyId) formDataObj.append('from_company', fromCompanyId);
                if (toCompanyId) formDataObj.append('to_company', toCompanyId);
                formDataObj.append('boes', JSON.stringify((formData.boes || []).filter(Boolean).map(getEntityId)));
                formDataObj.append('invoice_number', formData.invoice_number?.trim() || '');
                formDataObj.append('invoice_date', formatTradeDateForApi(formData.invoice_date));
                formDataObj.append('remarks', formData.remarks || '');

                // Add company snapshot fields
                if (formData.from_pan) formDataObj.append('from_pan', formData.from_pan);
                if (formData.from_gst) formDataObj.append('from_gst', formData.from_gst);
                if (formData.from_addr_line_1) formDataObj.append('from_addr_line_1', formData.from_addr_line_1);
                if (formData.from_addr_line_2) formDataObj.append('from_addr_line_2', formData.from_addr_line_2);
                if (formData.to_pan) formDataObj.append('to_pan', formData.to_pan);
                if (formData.to_gst) formDataObj.append('to_gst', formData.to_gst);
                if (formData.to_addr_line_1) formDataObj.append('to_addr_line_1', formData.to_addr_line_1);
                if (formData.to_addr_line_2) formDataObj.append('to_addr_line_2', formData.to_addr_line_2);

                // Add file
                formDataObj.append('purchase_invoice_copy', formData.purchase_invoice_copy);

                // Add lines as JSON string (clean up empty id fields and extract sr_number ID)
                const cleanedLines = formData.license_type === "INCENTIVE"
                    ? []
                    : formData.lines.map(cleanTradeLine);
                formDataObj.append('lines', JSON.stringify(cleanedLines));

                // Add incentive_lines as JSON string (clean up empty id fields)
                const cleanedIncentiveLines = formData.license_type === "INCENTIVE"
                    ? formData.incentive_lines.map(cleanIncentiveLine)
                    : [];
                formDataObj.append('incentive_lines', JSON.stringify(cleanedIncentiveLines));

                // Add payments as JSON string (clean up empty id fields)
                const paymentsData = formData.payments.map(cleanTradePayment);
                formDataObj.append('payments', JSON.stringify(paymentsData));

                payload = formDataObj;
                headers = { 'Content-Type': 'multipart/form-data' };
            } else {
                payload = buildTradeJsonPayload(formData, autoCreatePaired);
            }

            if (isEdit) {
                await api.patch(`trades/${id}/`, payload, { headers });
            } else {
                await api.post(`trades/`, payload, { headers });
            }

            const successMsg = isEdit
                ? "Trade updated successfully"
                : autoCreatePaired
                    ? `Trade created! Linked ${formData.direction === 'PURCHASE' ? 'Sale' : 'Purchase'} trade also created automatically.`
                    : "Trade created successfully";
            toast.success(successMsg);
            setHasUnsavedChanges(false); // Clear unsaved changes flag
            if (onSaved) onSaved(); else navigate("/trades");
        } catch (err) {
            console.error('Save error:', err.response?.data);

            // Handle field-level errors with improved formatting
            if (err.response?.data && typeof err.response.data === 'object') {
                const formattedErrors = validateFormUtil.formatBackendErrors(err.response.data);
                setFieldErrors(formattedErrors);

                // Create user-friendly error message
                const errorMessages = [];
                Object.entries(err.response.data).forEach(([field, errors]) => {
                    if (Array.isArray(errors)) {
                        errors.forEach(error => {
                            // Make field name more readable
                            const fieldLabel = field === 'non_field_errors'
                                ? 'Error'
                                : field.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
                            errorMessages.push(`${fieldLabel}: ${error}`);
                        });
                    } else {
                        const fieldLabel = field === 'non_field_errors'
                            ? 'Error'
                            : field.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
                        errorMessages.push(`${fieldLabel}: ${errors}`);
                    }
                });

                const errorMsg = errorMessages.join('\n') || "Validation errors occurred";
                setError(errorMsg);
                toast.error(errorMsg);
            } else {
                const errorMsg = err.response?.data?.detail || "Failed to save trade";
                setError(errorMsg);
                toast.error(errorMsg);
            }
        } finally {
            setSaving(false);
        }
    };

    const handleDownloadPDF = async (includeSignature = true) => {
        if (!id) {
            toast.warning("Please save the trade first");
            return;
        }

        // Check if this is a SALE transaction
        if (formData.direction !== 'SALE') {
            toast.warning("Bill of Supply can only be generated for SALE transactions");
            return;
        }

        try {
            const response = await api.get(`trades/${id}/generate-bill-of-supply/`, {
                params: {
                    include_signature: includeSignature
                },
                responseType: 'blob'
            });

            // Create blob link to download
            const url = window.URL.createObjectURL(new Blob([response.data], { type: 'application/pdf' }));
            const link = document.createElement('a');
            link.href = url;
            const signSuffix = includeSignature ? '_with_sign' : '_without_sign';
            const filename = `Bill_of_Supply_${formData.invoice_number || id}_${new Date().toISOString().split('T')[0]}${signSuffix}.pdf`;
            link.setAttribute('download', filename);
            document.body.appendChild(link);
            link.click();
            link.remove();
            window.URL.revokeObjectURL(url);
            toast.success(`Bill of Supply downloaded ${includeSignature ? 'with' : 'without'} signature`);
        } catch (err) {
            toast.error('Failed to download Bill of Supply. Please try again.');
        }
    };

    const handleDownloadPurchaseInvoice = async (includeSignature = true) => {
        if (!id) {
            toast.warning("Please save the trade first");
            return;
        }

        // Check if this is a PURCHASE transaction
        if (formData.direction !== 'PURCHASE') {
            toast.warning("Purchase Invoice can only be generated for PURCHASE transactions");
            return;
        }

        try {
            const response = await api.get(`trades/${id}/generate-purchase-invoice/`, {
                params: {
                    include_signature: includeSignature
                },
                responseType: 'blob'
            });

            // Create blob link to download
            const url = window.URL.createObjectURL(new Blob([response.data], { type: 'application/pdf' }));
            const link = document.createElement('a');
            link.href = url;
            const signSuffix = includeSignature ? '_with_sign' : '_without_sign';
            const filename = `Purchase_Invoice_${formData.invoice_number || id}_${new Date().toISOString().split('T')[0]}${signSuffix}.pdf`;
            link.setAttribute('download', filename);
            document.body.appendChild(link);
            link.click();
            link.remove();
            window.URL.revokeObjectURL(url);
            toast.success(`Purchase Invoice downloaded ${includeSignature ? 'with' : 'without'} signature`);
        } catch (err) {
            toast.error('Failed to download Purchase Invoice. Please try again.');
        }
    };

    const directionMeta = {
        PURCHASE:           { label: 'Purchase',            icon: ShoppingCart, color: 'var(--tb-brand)',   soft: 'var(--tb-brand-50)' },
        SALE:               { label: 'Sale',                icon: Store,        color: 'var(--tb-success)', soft: 'var(--tb-success-soft)' },
        COMMISSION_PURCHASE:{ label: 'Commission Purchase', icon: Percent,      color: 'var(--tb-warning)', soft: 'var(--tb-warning-soft)' },
        COMMISSION_SALE:    { label: 'Commission Sale',     icon: TrendingUp,   color: 'var(--tb-brand)',   soft: 'var(--tb-brand-50)' },
    };

    return (
        <div className="trade-form-page min-h-screen bg-background">
            {confirmDialog}
            {!onClose && <PageHeader
                pretitle="Trades"
                title={<span className="flex items-center gap-2"><ArrowLeftRight className="size-5" aria-hidden="true" />{isEdit ? 'Edit Trade' : 'New Trade'}</span>}
                description={<span className="flex items-center gap-1.5">
                        {isEdit ? 'Update trade details' : 'Create a new trade transaction'}
                        {formData.direction && (() => {
                            const m = directionMeta[formData.direction];
                            const Icon = m?.icon;
                            return (
                                <span className="ml-2 inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-xs" style={{ background: m?.soft, color: m?.color }}>
                                    {Icon && <Icon className="size-3.5" aria-hidden="true" />}
                                    {m?.label}
                                </span>
                            );
                        })()}
                    </span>}
                actions={<>
                    {isEdit && (
                        <button type="button" className="flex items-center gap-1.5 rounded border border-border bg-card px-2.5 py-1.5 text-xs font-medium text-muted-foreground cursor-pointer hover:bg-muted"
                            onClick={() => setShowTransferLetterModal(true)}>
                            <FileText className="size-4" aria-hidden="true" />Transfer Letter
                        </button>
                    )}
                    <button type="button" className="flex items-center gap-1.5 rounded border border-border bg-card px-2.5 py-1.5 text-xs font-medium text-muted-foreground cursor-pointer hover:bg-muted"
                        onClick={leaveForm}>
                        <ArrowLeft className="size-4" aria-hidden="true" />Back to Trades
                    </button>
                </>}
            />}

            {error && (
                <div className="flex items-start gap-2 rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 mb-3">
                    <AlertCircle className="size-4 mt-0.5 shrink-0 text-destructive" aria-hidden="true" />
                    <pre className="flex-1 whitespace-pre-wrap m-0 text-sm text-destructive">{error}</pre>
                    <button
                        type="button"
                        className="shrink-0 rounded p-0.5 text-destructive hover:bg-destructive/20"
                        onClick={() => setError("")}
                        aria-label="Dismiss error"
                    >
                        <X className="size-4" aria-hidden="true" />
                    </button>
                </div>
            )}

            <form onSubmit={handleSubmit}>
                {/* Transaction Type + License Type — combined card */}
                <TradeConfigCard
                    formData={formData}
                    setFormData={setFormData}
                    id={id}
                    autoCreatePaired={autoCreatePaired}
                    setAutoCreatePaired={setAutoCreatePaired}
                    directionMeta={directionMeta}
                />

                {/* Company Snapshots */}
                <div className="mb-3 grid grid-cols-1 gap-3 xl:grid-cols-2">
                    {/* From Company */}
                    <div>
                        <section className="h-full overflow-hidden rounded-lg border border-border bg-card shadow-sm">
                            <div className="flex min-h-10 items-center gap-2 border-b border-border bg-muted/20 px-3 py-2">
                                <h2 className="m-0 flex items-center gap-2 text-sm font-semibold text-foreground">
                                    <Building2 className="size-4" aria-hidden="true" />
                                    From Company
                                </h2>
                            </div>
                            <div className="p-3">

                                <div className="mb-3">
                                    <label className="mb-1.5 block text-sm font-medium">From Company <span className="text-destructive">*</span></label>
                                    <HybridSelect ariaLabel="From Company"
                                        fieldMeta={{
                                            endpoint: "/masters/companies/",
                                            label_field: "name"
                                        }}
                                        value={formData.from_company}
                                        onChange={handleFromCompanyChange}
                                        isClearable={false}
                                        placeholder="Search and select company..."
                                    />
                                    {fieldErrors.from_company && (
                                        <div className="text-destructive text-sm mt-1">{fieldErrors.from_company}</div>
                                    )}
                                </div>

                                <div className="grid grid-cols-2 gap-3 mb-3">
                                    <div>
                                        <label className="mb-1 block text-xs font-medium text-muted-foreground">PAN</label>
                                        <input aria-label="From PAN"
                                            type="text"
                                            className="flex h-8 w-full rounded-md border border-input bg-card px-2 py-1 text-sm outline-none transition-[color,box-shadow] placeholder:text-muted-foreground focus-visible:border-ring"
                                            value={formData.from_pan || ""}
                                            onChange={(e) => setFormData(prev => ({ ...prev, from_pan: e.target.value }))}
                                        />
                                    </div>
                                    <div>
                                        <label className="mb-1 block text-xs font-medium text-muted-foreground">GST</label>
                                        <input aria-label="From GST"
                                            type="text"
                                            className="flex h-8 w-full rounded-md border border-input bg-card px-2 py-1 text-sm outline-none transition-[color,box-shadow] placeholder:text-muted-foreground focus-visible:border-ring"
                                            value={formData.from_gst || ""}
                                            onChange={(e) => setFormData(prev => ({ ...prev, from_gst: e.target.value }))}
                                        />
                                    </div>
                                </div>

                                <div className="grid grid-cols-2 gap-3">
                                    <div>
                                        <label className="mb-1 block text-xs font-medium text-muted-foreground">Address Line 1</label>
                                        <input aria-label="From Address Line 1"
                                            type="text"
                                            className="flex h-8 w-full rounded-md border border-input bg-card px-2 py-1 text-sm outline-none transition-[color,box-shadow] placeholder:text-muted-foreground focus-visible:border-ring"
                                            value={formData.from_addr_line_1 || ""}
                                            onChange={(e) => setFormData(prev => ({ ...prev, from_addr_line_1: e.target.value }))}
                                        />
                                    </div>
                                    <div>
                                        <label className="mb-1 block text-xs font-medium text-muted-foreground">Address Line 2</label>
                                        <input aria-label="From Address Line 2"
                                            type="text"
                                            className="flex h-8 w-full rounded-md border border-input bg-card px-2 py-1 text-sm outline-none transition-[color,box-shadow] placeholder:text-muted-foreground focus-visible:border-ring"
                                            value={formData.from_addr_line_2 || ""}
                                            onChange={(e) => setFormData(prev => ({ ...prev, from_addr_line_2: e.target.value }))}
                                        />
                                    </div>
                                </div>
                            </div>
                        </section>
                    </div>

                    {/* To Company */}
                    <div>
                        <section className="h-full overflow-hidden rounded-lg border border-border bg-card shadow-sm">
                            <div className="flex min-h-10 items-center gap-2 border-b border-border bg-muted/20 px-3 py-2">
                                <h2 className="m-0 flex items-center gap-2 text-sm font-semibold text-foreground">
                                    <Building2 className="size-4" aria-hidden="true" />
                                    To Company
                                </h2>
                            </div>
                            <div className="p-3">
                                <div className="mb-3">
                                    <label className="mb-1.5 block text-sm font-medium">To Company <span className="text-destructive">*</span></label>
                                    <HybridSelect ariaLabel="To Company"
                                        fieldMeta={{
                                            endpoint: "/masters/companies/",
                                            label_field: "name"
                                        }}
                                        value={formData.to_company}
                                        onChange={handleToCompanyChange}
                                        isClearable={false}
                                        placeholder="Search and select company..."
                                    />
                                    {fieldErrors.to_company && (
                                        <div className="text-destructive text-sm mt-1">{fieldErrors.to_company}</div>
                                    )}
                                </div>

                                <div className="grid grid-cols-2 gap-3 mb-3">
                                    <div>
                                        <label className="mb-1 block text-xs font-medium text-muted-foreground">PAN</label>
                                        <input aria-label="To PAN"
                                            type="text"
                                            className="flex h-8 w-full rounded-md border border-input bg-card px-2 py-1 text-sm outline-none transition-[color,box-shadow] placeholder:text-muted-foreground focus-visible:border-ring"
                                            value={formData.to_pan || ""}
                                            onChange={(e) => setFormData(prev => ({ ...prev, to_pan: e.target.value }))}
                                        />
                                    </div>
                                    <div>
                                        <label className="mb-1 block text-xs font-medium text-muted-foreground">GST</label>
                                        <input aria-label="To GST"
                                            type="text"
                                            className="flex h-8 w-full rounded-md border border-input bg-card px-2 py-1 text-sm outline-none transition-[color,box-shadow] placeholder:text-muted-foreground focus-visible:border-ring"
                                            value={formData.to_gst || ""}
                                            onChange={(e) => setFormData(prev => ({ ...prev, to_gst: e.target.value }))}
                                        />
                                    </div>
                                </div>

                                <div className="grid grid-cols-2 gap-3">
                                    <div>
                                        <label className="mb-1 block text-xs font-medium text-muted-foreground">Address Line 1</label>
                                        <input aria-label="To Address Line 1"
                                            type="text"
                                            className="flex h-8 w-full rounded-md border border-input bg-card px-2 py-1 text-sm outline-none transition-[color,box-shadow] placeholder:text-muted-foreground focus-visible:border-ring"
                                            value={formData.to_addr_line_1 || ""}
                                            onChange={(e) => setFormData(prev => ({ ...prev, to_addr_line_1: e.target.value }))}
                                        />
                                    </div>
                                    <div>
                                        <label className="mb-1 block text-xs font-medium text-muted-foreground">Address Line 2</label>
                                        <input aria-label="To Address Line 2"
                                            type="text"
                                            className="flex h-8 w-full rounded-md border border-input bg-card px-2 py-1 text-sm outline-none transition-[color,box-shadow] placeholder:text-muted-foreground focus-visible:border-ring"
                                            value={formData.to_addr_line_2 || ""}
                                            onChange={(e) => setFormData(prev => ({ ...prev, to_addr_line_2: e.target.value }))}
                                        />
                                    </div>
                                </div>
                            </div>
                        </section>
                    </div>
                </div>

                {/* Invoice Details + BOE/Remarks card */}
                <div className="rounded-xl border border-border bg-card mb-3">
                    <div className="flex items-center gap-2 border-b border-border px-4 py-3 rounded-t-[12px]">
                        <h2 className="m-0 flex items-center gap-2 text-sm font-semibold text-foreground">
                            <FileText className="size-4" aria-hidden="true" />
                            Invoice & Reference Details
                        </h2>
                    </div>
                    <div className="p-4">
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 mb-3">
                    <div>
                        <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
                            <label className="text-sm font-medium">Invoice Number (optional)</label>
                            <button
                                type="button"
                                className="flex items-center gap-1.5 whitespace-nowrap rounded border border-primary/30 bg-primary/5 px-2.5 py-1 text-xs font-medium text-primary cursor-pointer hover:bg-primary/10"
                                onClick={handlePrefillInvoiceNumber}
                                disabled={
                                    !formData.direction ||
                                    ((formData.direction === 'PURCHASE' || formData.direction === 'COMMISSION_PURCHASE') && !formData.to_company) ||
                                    ((formData.direction === 'SALE' || formData.direction === 'COMMISSION_SALE') && !formData.from_company)
                                }
                                title={
                                    !formData.direction
                                        ? "Select Transaction Type first"
                                        : ((formData.direction === 'PURCHASE' || formData.direction === 'COMMISSION_PURCHASE') && !formData.to_company)
                                            ? "Select To Company (buyer) for PURCHASE/COMMISSION_PURCHASE invoice"
                                            : ((formData.direction === 'SALE' || formData.direction === 'COMMISSION_SALE') && !formData.from_company)
                                                ? "Select From Company (seller) for SALE/COMMISSION_SALE invoice"
                                                : formData.direction === 'PURCHASE'
                                                    ? "Generate invoice number: P-PREFIX/FY/NNNN"
                                                    : formData.direction === 'SALE'
                                                        ? "Generate invoice number: PREFIX/FY/NNNN"
                                                        : formData.direction === 'COMMISSION_PURCHASE'
                                                            ? "Generate invoice number: COM-P-PREFIX/FY/NNNN"
                                                            : "Generate invoice number: COM-PREFIX/FY/NNNN"
                                }
                            >
                                <Wand2 className="size-4" aria-hidden="true" />
                                Prefill Invoice Number
                            </button>
                        </div>
                        <input aria-label="Invoice number"
                            type="text"
                            className="flex h-9 w-full rounded-md border border-input bg-card px-3 py-1 text-sm outline-none transition-[color,box-shadow] placeholder:text-muted-foreground focus-visible:border-ring "
                            value={formData.invoice_number || ""}
                            onChange={(e) => setFormData(prev => ({ ...prev, invoice_number: e.target.value }))}
                        />
                    </div>
                    <div>
                        <label id="trade-invoice-date-label" className="mb-1.5 block text-sm font-medium">Invoice Date</label>
                    <DatePicker
                            ariaLabelledBy="trade-invoice-date-label"
                            selected={formData.invoice_date instanceof Date ? formData.invoice_date : parseDate(formData.invoice_date)}
                            onChange={(date: Date | null) => setFormData(prev => ({ ...prev, invoice_date: date }))}
                            dateFormat="dd-MM-yyyy"
                            className="flex h-9 w-full rounded-md border border-input bg-card px-3 py-1 text-sm outline-none transition-[color,box-shadow] placeholder:text-muted-foreground focus-visible:border-ring "
                        />
                    </div>
                </div>

                {/* Purchase Invoice Copy Upload - Only for PURCHASE direction */}
                {formData.direction === "PURCHASE" && (
                    <div className="row mb-3">
                        <div>
                            <label className="mb-1.5 block text-sm font-medium">Purchase Invoice Copy (optional)</label>
                            <input aria-label="Purchase invoice copy"
                                type="file"
                                className="flex h-9 w-full rounded-md border border-input bg-card px-3 py-1 text-sm outline-none transition-[color,box-shadow] placeholder:text-muted-foreground focus-visible:border-ring "
                                accept=".pdf,.jpg,.jpeg,.png"
                                onChange={(e) => {
                                    const file = e.target.files?.[0];
                                    setFormData(prev => ({ ...prev, purchase_invoice_copy: file || null }));
                                }}
                            />
                            <span className="text-xs text-muted-foreground mt-1 block">Accepted formats: PDF, JPG, PNG (Max 10MB)</span>

                            {/* Show existing file if editing and file exists */}
                            {isEdit && formData.purchase_invoice_copy && typeof formData.purchase_invoice_copy === 'string' && (
                                <div className="mt-2">
                                    <button
                                        type="button"
                                        onClick={() => {
                                            void openDocument(formData.purchase_invoice_copy).catch(() => {
                                                toast.error("Unable to open the original invoice copy.");
                                            });
                                        }}
                                        className="flex items-center gap-1.5 rounded bg-primary px-2.5 py-1.5 text-xs font-medium text-primary-foreground cursor-pointer hover:bg-primary/90"
                                    >
                                        <FileText className="size-4" aria-hidden="true" />
                                        View Current Invoice Copy
                                    </button>
                                    <button
                                        type="button"
                                        className="ml-2 flex items-center gap-1.5 rounded border border-destructive/30 bg-destructive/10 px-2.5 py-1.5 text-xs font-medium text-destructive cursor-pointer hover:bg-destructive/20"
                                        onClick={() => setFormData(prev => ({ ...prev, purchase_invoice_copy: null }))}
                                    >
                                        <Trash2 className="size-4" aria-hidden="true" />
                                        Remove
                                    </button>
                                </div>
                            )}

                            {/* Show selected file name if new file selected */}
                            {formData.purchase_invoice_copy instanceof File && (
                                <div className="mt-2">
                                    <span className="inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium bg-success/10 text-success">
                                        <CheckCircle className="size-4" aria-hidden="true" />
                                        {formData.purchase_invoice_copy.name}
                                    </span>
                                </div>
                            )}
                        </div>
                    </div>
                )}


                {/* BOE and Remarks */}
                <div className={cn("grid gap-4", formData.direction !== 'PURCHASE' ? "grid-cols-1 sm:grid-cols-2" : "grid-cols-1")}>
                    {formData.direction !== 'PURCHASE' && (
                        <div>
                            <label className="mb-1.5 block text-xs font-semibold text-muted-foreground">BOE (optional)</label>
                            <div className="space-y-2">
                                {(formData.boes || []).map((boe, index) => {
                                    // A single physical BOE can legitimately be linked to
                                    // many invoices (many trades, e.g. one customs
                                    // document debiting several licences/items) — see the
                                    // Financial Ledger's BOE Invoice Status Consistency
                                    // rule, so the picker is never restricted to BOEs
                                    // without an invoice, in create or edit mode.
                                    const endpoint = "/bill-of-entries/?available_for_trade=true";

                                    return (
                                        <div key={index} className="flex items-center gap-2">
                                            <div className="flex-1">
                                                <HybridSelect
                                                    ariaLabel={`BOE ${index + 1}`}
                                                    fieldMeta={{
                                                        endpoint,
                                                        label_field: "bill_of_entry_number"
                                                    }}
                                                    value={boe}
                                                    onChange={(val) => handleBoeChange(index, val)}
                                                    isClearable={true}
                                                    placeholder="Search and select BOE..."
                                                />
                                            </div>
                                            <button
                                                type="button"
                                                className="flex items-center gap-1.5 rounded bg-destructive px-2.5 py-1.5 text-xs font-medium text-destructive-foreground cursor-pointer hover:bg-destructive/90"
                                                onClick={() => handleRemoveBoe(index)}
                                                aria-label={`Remove BOE ${index + 1}`}
                                                title="Remove BOE"
                                            >
                                                <Trash2 className="size-4" aria-hidden="true" />
                                            </button>
                                        </div>
                                    );
                                })}
                            </div>
                            <button type="button" className="mt-2 flex items-center gap-1.5 rounded-xl border border-success/30 bg-success/10 px-2.5 py-1.5 text-xs font-medium text-success cursor-pointer hover:bg-success/20"
                                onClick={handleAddBoe}>
                                <Plus className="size-4" aria-hidden="true" />Add BOE
                            </button>
                        </div>
                    )}
                    <div>
                        <label className="mb-1.5 block text-xs font-semibold text-muted-foreground">Remarks</label>
                        <textarea
                            className="flex h-9 w-full rounded-md border border-input bg-card px-3 py-1 text-sm outline-none transition-[color,box-shadow] placeholder:text-muted-foreground focus-visible:border-ring "
                            rows={2}
                            value={formData.remarks || ""}
                            onChange={(e) => setFormData(prev => ({ ...prev, remarks: e.target.value }))}
                            placeholder="Enter any remarks..."
                        />
                    </div>
                </div>
                    </div>
                </div>

                {/* Conditional rendering based on license type */}
                {formData.license_type === "DFIA" && (
                    <>
                        {/* Billing Mode card */}
                        <div className="rounded-xl border border-border bg-card mb-3">
                            <div className="flex items-center gap-2 border-b border-border px-4 py-3 rounded-t-[12px]">
                                <h6 className="font-semibold m-0">
                                    <Calculator className="size-4" aria-hidden="true" />
                                    Billing Mode
                                </h6>
                            </div>
                            <div className="p-4">
                                <div className="flex gap-2 flex-wrap">
                                    {[{ val:'QTY', label:'By Quantity (KG × Rate)', icon: Weight },
                                      { val:'CIF_INR', label:'By CIF INR (%)', icon: IndianRupee },
                                      { val:'FOB_INR', label:'By FOB INR (%)', icon: Package }].map(m => {
                                        const Icon = m.icon;
                                        const active = billingMode === m.val;
                                        return (
                                            <button key={m.val} type="button"
                                                onClick={() => {
                                                    setBillingMode(m.val);
                                                    setFormData(prev => ({ ...prev, lines: prev.lines.map(line => ({ ...line, mode: m.val })) }));
                                                }}
                                                className={cn(
                                                    "inline-flex cursor-pointer items-center gap-1.5 rounded-md border-2 px-[18px] py-2 text-sm transition-all",
                                                    active ? "border-[var(--tb-brand)] bg-[var(--tb-brand-50)] font-semibold text-[var(--tb-brand)]" : "border-[var(--tb-border-soft)] bg-[var(--tb-card-bg)] font-medium text-[var(--tb-text-secondary)]",
                                                )}>
                                                <Icon className="size-3.5" aria-hidden="true" />{m.label}
                                            </button>
                                        );
                                    })}
                                </div>
                            </div>
                        </div>

                        {/* Trade Lines */}
                        <div className="rounded-xl border border-border bg-card mb-3">
                            <div className="flex justify-between items-center border-b border-border px-4 py-3 rounded-t-[12px]">
                                <h6 className="font-semibold m-0">
                                    <List className="size-4" aria-hidden="true" />
                                    Trade Lines
                                    {formData.lines.length > 0 && (
                                        <span className="ml-2 inline-flex items-center rounded-full bg-primary/10 px-2 py-0.5 text-xs font-medium text-primary">
                                            {formData.lines.length}
                                        </span>
                                    )}
                                </h6>
                                <button type="button" className="flex items-center gap-1.5 rounded-xl border border-success/30 bg-success/10 px-2.5 py-1.5 text-xs font-medium text-success cursor-pointer hover:bg-success/20"
                                    onClick={handleAddLine}>
                                    <Plus className="size-4" aria-hidden="true" />Add Row
                                </button>
                            </div>
                            <div className="p-0 overflow-x-auto focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-ring/40" tabIndex={0} role="region" aria-label="Trade lines (scrollable)">
                    <Table label="Trade line items" className="min-w-[1000px]" containerClassName="overflow-visible rounded-none border-0" focusable={false}>
                        <TableHeader className="bg-muted/40 border-b-2 border-border">
                            <TableRow>
                                <TableHead scope="col" className="px-3 py-2 text-muted-foreground font-semibold w-[3%]">#</TableHead>
                                <TableHead scope="col" className="px-3 py-2 text-muted-foreground font-semibold w-[22%]">License (SR)</TableHead>
                                <TableHead scope="col" className="px-3 py-2 text-muted-foreground font-semibold w-[9%]">HSN</TableHead>
                                <TableHead scope="col" className="px-3 py-2 text-muted-foreground font-semibold w-[9%]">CIF $</TableHead>
                                {billingMode === "CIF_INR" && (
                                    <>
                                        <TableHead scope="col" className="px-3 py-2 text-muted-foreground font-semibold w-[8%]">Exch Rate</TableHead>
                                        <TableHead scope="col" className="px-3 py-2 text-muted-foreground font-semibold w-[10%]">CIF INR</TableHead>
                                    </>
                                )}
                                {billingMode === "FOB_INR" && (
                                    <TableHead scope="col" className="px-3 py-2 text-muted-foreground font-semibold w-[10%]">FOB INR</TableHead>
                                )}
                                {billingMode === "QTY" && (
                                    <>
                                        <TableHead scope="col" className="px-3 py-2 text-muted-foreground font-semibold w-[10%]">Qty (KG)</TableHead>
                                        <TableHead scope="col" className="px-3 py-2 text-muted-foreground font-semibold w-[10%]">Rate (INR/KG)</TableHead>
                                    </>
                                )}
                                {billingMode !== "QTY" && <TableHead scope="col" className="px-3 py-2 text-muted-foreground font-semibold w-[8%]">Billing %</TableHead>}
                                <TableHead scope="col" className="px-3 py-2 text-muted-foreground font-semibold w-[12%]">Amount</TableHead>
                                <TableHead scope="col" className="w-[3%]"></TableHead>
                            </TableRow>
                        </TableHeader>
                        <TableBody>
                            {formData.lines.map((line, index) => (
                                <TableRow key={index}>
                                    <TableCell className="text-center">
                                        {index + 1}
                                        <ConditionBadge type={line.condition_type} size="xs" />
                                    </TableCell>
                                    <TableCell>
                                        <HybridSelect
                                            ariaLabel={`Line ${index + 1} licence item`}
                                            fieldMeta={{
                                                endpoint: "/license-items/",
                                                label_field: "label"
                                            }}
                                            value={line.sr_number}
                                            onChange={(val) => handleLineChange(index, 'sr_number', val)}
                                            isClearable={true}
                                            placeholder="Select License SR..."
                                            formatLabel={(option) => (
                                                <>
                                                    {option.label || `SR ${option.sr_number || option.id}`}
                                                    {option.condition_type && (
                                                        <ConditionBadge type={option.condition_type} size="xs" />
                                                    )}
                                                </>
                                            ) as unknown as string}
                                        />
                                    </TableCell>
                                    <TableCell>
                                        <input
                                            type="text"
                                            className="flex h-8 w-full rounded-md border border-input bg-card px-2 py-1 text-sm outline-none transition-[color,box-shadow] placeholder:text-muted-foreground focus-visible:border-ring "
                                            aria-label={`Line ${index + 1} HSN code`}
                                            value="49070000"
                                            readOnly
                                        />
                                    </TableCell>
                                    <TableCell>
                                        <input
                                            type="number"
                                            className="flex h-8 w-full rounded-md border border-input bg-card px-2 py-1 text-sm outline-none transition-[color,box-shadow] placeholder:text-muted-foreground focus-visible:border-ring  text-right"
                                            aria-label={`Line ${index + 1} CIF FC`}
                                            value={line.cif_fc || ""}
                                            onChange={(e) => handleLineChange(index, 'cif_fc', parseFloat(e.target.value) || 0)}
                                            step="0.01"
                                        />
                                    </TableCell>
                                    {billingMode === "CIF_INR" && (
                                        <>
                                            <TableCell>
                                                <input
                                                    type="number"
                                                    className="flex h-8 w-full rounded-md border border-input bg-card px-2 py-1 text-sm outline-none transition-[color,box-shadow] placeholder:text-muted-foreground focus-visible:border-ring  text-right"
                                                    aria-label={`Line ${index + 1} exchange rate`}
                                                    value={line.exc_rate || ""}
                                                    onChange={(e) => handleLineChange(index, 'exc_rate', parseFloat(e.target.value) || 0)}
                                                    step="0.01"
                                                />
                                            </TableCell>
                                            <TableCell>
                                                <input
                                                    type="number"
                                                    className="flex h-8 w-full rounded-md border border-input bg-card px-2 py-1 text-sm outline-none transition-[color,box-shadow] placeholder:text-muted-foreground focus-visible:border-ring  text-right"
                                                    aria-label={`Line ${index + 1} CIF INR`}
                                                    value={line.cif_inr || ""}
                                                    onChange={(e) => handleLineChange(index, 'cif_inr', parseFloat(e.target.value) || 0)}
                                                    step="0.01"
                                                />
                                            </TableCell>
                                        </>
                                    )}
                                    {billingMode === "FOB_INR" && (
                                        <TableCell>
                                            <input
                                                type="number"
                                                className="flex h-8 w-full rounded-md border border-input bg-card px-2 py-1 text-sm outline-none transition-[color,box-shadow] placeholder:text-muted-foreground focus-visible:border-ring  text-right"
                                                aria-label={`Line ${index + 1} FOB INR`}
                                                value={line.fob_inr || ""}
                                                onChange={(e) => handleLineChange(index, 'fob_inr', parseFloat(e.target.value) || 0)}
                                                step="0.01"
                                            />
                                        </TableCell>
                                    )}
                                    {billingMode === "QTY" && (
                                        <>
                                            <TableCell>
                                                <input
                                                    type="number"
                                                    className="flex h-8 w-full rounded-md border border-input bg-card px-2 py-1 text-sm outline-none transition-[color,box-shadow] placeholder:text-muted-foreground focus-visible:border-ring  text-right"
                                                    aria-label={`Line ${index + 1} quantity kg`}
                                                    value={line.qty_kg || ""}
                                                    onChange={(e) => handleLineChange(index, 'qty_kg', parseFloat(e.target.value) || 0)}
                                                    step="0.0001"
                                                />
                                            </TableCell>
                                            <TableCell>
                                                <input
                                                    type="number"
                                                    className="flex h-8 w-full rounded-md border border-input bg-card px-2 py-1 text-sm outline-none transition-[color,box-shadow] placeholder:text-muted-foreground focus-visible:border-ring  text-right"
                                                    aria-label={`Line ${index + 1} rate INR per kg`}
                                                    value={line.rate_inr_per_kg || ""}
                                                    onChange={(e) => handleLineChange(index, 'rate_inr_per_kg', parseFloat(e.target.value) || 0)}
                                                    step="0.001"
                                                />
                                            </TableCell>
                                        </>
                                    )}
                                    {billingMode !== "QTY" && (
                                        <TableCell>
                                            <input
                                                type="number"
                                                className="flex h-8 w-full rounded-md border border-input bg-card px-2 py-1 text-sm outline-none transition-[color,box-shadow] placeholder:text-muted-foreground focus-visible:border-ring  text-right"
                                                aria-label={`Line ${index + 1} percentage`}
                                                value={line.pct || ""}
                                                onChange={(e) => handleLineChange(index, 'pct', parseFloat(e.target.value) || 0)}
                                                step="0.001"
                                                placeholder="0.000"
                                            />
                                        </TableCell>
                                    )}
                                    <TableCell>
                                        <input
                                            type="number"
                                            step="0.01"
                                            className="flex h-8 w-full rounded-md border border-input bg-card px-2 py-1 text-right text-sm font-bold outline-none focus-visible:border-ring "
                                            aria-label={`Line ${index + 1} amount INR (computed)`}
                                            value={line.amount_inr || ""}
                                            readOnly
                                            title="Computed from the mode formula"
                                            placeholder="0.00"
                                        />
                                    </TableCell>
                                    <TableCell className="text-center px-2">
                                        <button type="button" className="inline-flex items-center justify-center rounded border border-destructive/30 bg-destructive/10 px-2 py-0.5 text-xs font-medium text-destructive cursor-pointer hover:bg-destructive/20"
                                            onClick={() => handleRemoveLine(index)}
                                            aria-label={`Remove trade line ${index + 1}`} title="Remove trade line">
                                            <Trash2 className="size-4" aria-hidden="true" />
                                        </button>
                                    </TableCell>
                                </TableRow>
                            ))}
                            {formData.lines.length > 0 && (
                                <TableRow className="bg-success/10 border-t-2 border-success/30">
                                    <TableCell colSpan={billingMode === "QTY" ? 6 : (billingMode === "CIF_INR" ? 6 : 5)} className="text-right font-semibold px-3 py-2 text-success">Total Amount</TableCell>
                                    <TableCell className="text-right font-bold px-3 py-2 text-success">₹{calculateTotal().toFixed(2)}</TableCell>
                                    <TableCell></TableCell>
                                </TableRow>
                            )}
                        </TableBody>
                    </Table>
                </div>
                </div>
                {fieldErrors.lines && formData.lines.length === 0 && (
                    <div className="flex items-center gap-2 rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 mt-2 text-sm text-destructive">
                        <AlertCircle className="size-4 shrink-0" aria-hidden="true" />
                        {Array.isArray(fieldErrors.lines) ? fieldErrors.lines[0] : fieldErrors.lines}
                    </div>
                )}
                    </>
                )}

                {/* Incentive License Lines */}
                {formData.license_type === "INCENTIVE" && (
                    <>
                        <div className="rounded-xl border border-border bg-card mb-3">
                            <div className="flex justify-between items-center border-b border-border px-4 py-3 rounded-t-[12px]">
                                <h6 className="font-semibold m-0">
                                    <Award className="size-4" aria-hidden="true" />
                                    Incentive Lines
                                    {formData.incentive_lines.length > 0 && (
                                        <span className="ml-2 inline-flex items-center rounded-full bg-warning/10 px-2 py-0.5 text-xs font-medium text-warning">
                                            {formData.incentive_lines.length}
                                        </span>
                                    )}
                                </h6>
                                <button type="button" className="flex items-center gap-1.5 rounded-xl border border-success/30 bg-success/10 px-2.5 py-1.5 text-xs font-medium text-success cursor-pointer hover:bg-success/20"
                                    onClick={handleAddIncentiveLine}>
                                    <Plus className="size-4" aria-hidden="true" />Add Row
                                </button>
                            </div>
                            <div className="p-0 overflow-x-auto focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-ring/40" tabIndex={0} role="region" aria-label="Incentive lines (scrollable)">
                        <div>
                            <Table label="Trade line items">
                                <TableHeader className="bg-muted/40 border-b-2 border-border">
                                    <TableRow>
                                        <TableHead scope="col" className="px-3 py-2 text-muted-foreground font-semibold w-[5%]">#</TableHead>
                                        <TableHead scope="col" className="px-3 py-2 text-muted-foreground font-semibold w-[40%]">Incentive License</TableHead>
                                        <TableHead scope="col" className="px-3 py-2 text-muted-foreground font-semibold w-[20%]">License Value (INR)</TableHead>
                                        <TableHead scope="col" className="px-3 py-2 text-muted-foreground font-semibold w-[15%]">Rate (%)</TableHead>
                                        <TableHead scope="col" className="px-3 py-2 text-muted-foreground font-semibold w-[15%]">Amount</TableHead>
                                        <TableHead scope="col" className="w-[5%]"></TableHead>
                                    </TableRow>
                                </TableHeader>
                                <TableBody>
                                    {formData.incentive_lines.map((line, index) => (
                                        <TableRow key={index}>
                                            <TableCell className="text-center">{index + 1}</TableCell>
                                            <TableCell>
                                                <HybridSelect
                                                    ariaLabel={`Incentive line ${index + 1} licence`}
                                                    fieldMeta={{
                                                        endpoint: "/incentive-licenses/",
                                                        label_field: "license_number"
                                                    }}
                                                    value={line.incentive_license}
                                                    onChange={(val) => handleIncentiveLineChange(index, 'incentive_license', val)}
                                                    isClearable={true}
                                                    placeholder="Select Incentive License..."
                                                    formatLabel={(option) =>
                                                        `${option.license_type} - ${option.license_number} (${option.exporter_name || 'N/A'})`
                                                    }
                                                />
                                            </TableCell>
                                            <TableCell>
                                                <input
                                                    type="number"
                                                    className="flex h-8 w-full rounded-md border border-input bg-card px-2 py-1 text-sm outline-none transition-[color,box-shadow] placeholder:text-muted-foreground focus-visible:border-ring  text-right"
                                                    aria-label={`Incentive line ${index + 1} licence value`}
                                                    value={line.license_value || ""}
                                                    onChange={(e) => handleIncentiveLineChange(index, 'license_value', parseFloat(e.target.value) || 0)}
                                                    step="0.01"
                                                    placeholder="0.00"
                                                />
                                            </TableCell>
                                            <TableCell>
                                                <input
                                                    type="number"
                                                    className="flex h-8 w-full rounded-md border border-input bg-card px-2 py-1 text-sm outline-none transition-[color,box-shadow] placeholder:text-muted-foreground focus-visible:border-ring  text-right"
                                                    aria-label={`Incentive line ${index + 1} rate percent`}
                                                    value={line.rate_pct || ""}
                                                    onChange={(e) => handleIncentiveLineChange(index, 'rate_pct', parseFloat(e.target.value) || 0)}
                                                    step="0.001"
                                                    placeholder="0.000"
                                                />
                                            </TableCell>
                                            <TableCell>
                                                <input
                                                    type="number"
                                                    step="0.01"
                                                    className="flex h-8 w-full rounded-md border border-input bg-card px-2 py-1 text-right text-sm font-bold outline-none focus-visible:border-ring "
                                                    aria-label={`Incentive line ${index + 1} amount INR (computed)`}
                                                    value={line.amount_inr || ""}
                                                    readOnly
                                                    title="Computed from the mode formula"
                                                    placeholder="0.00"
                                                />
                                            </TableCell>
                                            <TableCell className="text-center">
                                                <button
                                                    type="button"
                                                    className="flex items-center gap-1.5 rounded bg-destructive px-2.5 py-1.5 text-xs font-medium text-destructive-foreground cursor-pointer hover:bg-destructive/90"
                                                    onClick={() => handleRemoveIncentiveLine(index)}
                                                    aria-label={`Remove incentive line ${index + 1}`}
                                                    title="Remove incentive line"
                                                >
                                                    <Trash2 className="size-4" aria-hidden="true" />
                                                </button>
                                            </TableCell>
                                        </TableRow>
                                    ))}
                                    {formData.incentive_lines.length > 0 && (
                                        <TableRow className="bg-success/10 border-t-2 border-success/30">
                                            <TableCell colSpan={4} className="text-right font-semibold px-3 py-2 text-success">Total Amount</TableCell>
                                            <TableCell className="text-right font-bold px-3 py-2 text-success">₹{calculateTotal().toFixed(2)}</TableCell>
                                            <TableCell></TableCell>
                                        </TableRow>
                                    )}
                                </TableBody>
                            </Table>
                        </div>
                        </div>
                        </div>
                        {fieldErrors.incentive_lines && formData.incentive_lines.length === 0 && (
                            <div className="flex items-center gap-2 rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 mt-2 text-sm text-destructive">
                                <AlertCircle className="size-4 shrink-0" aria-hidden="true" />
                                {Array.isArray(fieldErrors.incentive_lines) ? fieldErrors.incentive_lines[0] : fieldErrors.incentive_lines}
                            </div>
                        )}
                    </>
                )}

                {/* Action Buttons */}
                <div className="flex items-center gap-2 mt-4 pt-3 mb-4 border-t border-border/50">
                    <button type="submit" className="flex items-center gap-1.5 rounded-xl bg-gradient-to-br from-primary to-primary/70 px-7 py-2.5 text-sm font-semibold text-primary-foreground cursor-pointer hover:opacity-90 disabled:opacity-50" disabled={saving}>
                        {saving ? <><span className="inline-block size-3.5 animate-spin rounded-full border-2 border-current border-t-transparent mr-2" aria-hidden="true" />Saving…</> : <><CheckCircle className="size-4" aria-hidden="true" />Save Trade</>}
                    </button>
                    <button type="button" className="flex items-center gap-1.5 rounded-xl border border-border bg-card px-5 py-2.5 text-sm font-medium text-muted-foreground cursor-pointer hover:bg-muted" onClick={leaveForm}>
                        <X className="size-4" aria-hidden="true" />Cancel
                    </button>
                    {isEdit && (
                        <>
                            <button type="button" className="flex items-center gap-1.5 rounded-xl border border-info/30 bg-info/10 px-4 py-2.5 text-xs font-medium text-info cursor-pointer hover:bg-info/20" onClick={() => setShowTransferLetterModal(true)}>
                                <FileText className="size-4" aria-hidden="true" />Transfer Letter
                            </button>
                            {formData.counterpart_info ? (
                                <button type="button" className="flex items-center gap-1.5 rounded-xl border border-success/30 bg-success/10 px-4 py-2.5 text-xs font-medium text-success cursor-pointer hover:bg-success/20" onClick={() => openTrade(formData.counterpart_info.id)}>
                                    <Link className="size-4" aria-hidden="true" />Linked · View {formData.counterpart_info.type === 'purchase' ? 'Purchase' : 'Sale'}
                                </button>
                            ) : (formData.direction === 'SALE' || formData.direction === 'PURCHASE') && (
                                <button type="button" disabled={copyingCounterpart || saving} className="flex items-center gap-1.5 rounded-xl border border-primary/30 bg-primary/10 px-4 py-2.5 text-xs font-medium text-primary cursor-pointer hover:bg-primary/20 disabled:opacity-50" onClick={handleCopyToCounterpart}>
                                    <ArrowLeftRight className="size-4" aria-hidden="true" />{copyingCounterpart ? 'Creating linked record…' : `Copy to ${formData.direction === 'SALE' ? 'Purchase' : 'Sale'}`}
                                </button>
                            )}
                            {formData.direction === 'SALE' && (
                                <div className="flex items-center gap-1">
                                    <button type="button" className="flex items-center gap-1.5 rounded-xl border border-border bg-card px-2.5 py-1.5 text-xs font-medium text-muted-foreground cursor-pointer hover:bg-muted" onClick={() => handleDownloadPDF(true)} title="Download Bill of Supply with signature & stamp">
                                        <FileText className="size-4" aria-hidden="true" />Bill of Supply
                                    </button>
                                    <button type="button" className="flex items-center gap-1.5 rounded-xl border border-border bg-card px-2.5 py-1.5 text-xs font-medium text-muted-foreground cursor-pointer hover:bg-muted" onClick={() => handleDownloadPDF(false)} title="Download without signature & stamp">
                                        <XCircle className="size-4" aria-hidden="true" />Unsigned
                                    </button>
                                </div>
                            )}
                            {formData.direction === 'PURCHASE' && (
                                <div className="flex items-center gap-1">
                                    <button type="button" className="flex items-center gap-1.5 rounded-xl border border-border bg-card px-2.5 py-1.5 text-xs font-medium text-muted-foreground cursor-pointer hover:bg-muted" onClick={() => handleDownloadPurchaseInvoice(true)} title="Download Purchase Invoice with signature & stamp">
                                        <FileText className="size-4" aria-hidden="true" />Purchase Invoice
                                    </button>
                                    {formData.purchase_invoice_copy && typeof formData.purchase_invoice_copy === 'string' && (
                                        <button
                                            type="button"
                                            onClick={() => {
                                                void openDocument(formData.purchase_invoice_copy).catch(() => {
                                                    toast.error("Unable to open the original invoice copy.");
                                                });
                                            }}
                                            className="flex items-center gap-1.5 rounded-xl border border-border bg-card px-2.5 py-1.5 text-xs font-medium text-muted-foreground no-underline cursor-pointer hover:bg-muted"
                                            title="Open the original uploaded invoice copy"
                                        >
                                            <FileText className="size-4" aria-hidden="true" />Original Copy
                                        </button>
                                    )}
                                </div>
                            )}
                        </>
                    )}
                </div>
            </form>

            {/* Transfer Letter Modal */}
            {isEdit && showTransferLetterModal && (
                <TransferLetterModal
                    show={showTransferLetterModal}
                    onHide={() => setShowTransferLetterModal(false)}
                    type="trade"
                    entityId={id}
                />
            )}
        </div>
    );
}
