import {useState, Fragment} from "react";
import { Table as UiTable, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import {Link} from "react-router-dom";
import {toast} from "sonner";
import api from "../api/axios";
import {formatDate} from "../utils/dateFormatter";
import {openAuthedFile} from "../utils/documentDownload";
import {
    AlertCircle, ArrowLeftRight, Award, BarChart3, BookOpen, Building2,
    Calendar, CalendarCheck, CalendarX, CalendarRange, Check, CheckCircle,
    CheckSquare, ChevronDown, ChevronRight, ClipboardCheck, CloudDownload,
    Copy, Download, Eye, FileText, FileSpreadsheet, Filter, Fingerprint,
    Globe, Hash, Inbox, Info, Layers, Link as LinkIcon, List, ListChecks,
    Loader2, LogIn, MapPin, MinusCircle, MoreHorizontal, Network, OctagonX,
    Package, Paperclip, Pencil, PenSquare, Plus, PlusCircle, QrCode,
    Receipt, RefreshCw, ScanBarcode, Search, ShieldCheck, SlidersHorizontal,
    StickyNote, Table, Tag, Tags, Trash2, Trophy, Unlock, Wand2, X, XCircle,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import {formatIndianNumber} from "../utils/numberFormatter";
import Icon from "@/components/Icon";

// Maps bi-icon short-names and component-name strings → lucide components
const LUCIDE_MAP = {
    "FileText": FileText, "FileSpreadsheet": FileSpreadsheet, "Eye": Eye,
    "Pencil": Pencil, "Trash2": Trash2, "Copy": Copy, "Download": Download,
    "RefreshCw": RefreshCw, "ArrowLeftRight": ArrowLeftRight, "LogIn": LogIn,
    "Check": Check, "CheckCircle": CheckCircle, "XCircle": XCircle,
    "BarChart3": BarChart3, "PenSquare": PenSquare, "Plus": Plus,
    "building": Building2, "building2": Building2,
    "pencil": Pencil, "pencil-fill": Pencil, "trash": Trash2,
    "eye": Eye, "copy": Copy, "download": Download,
    "arrow-left-right": ArrowLeftRight, "arrow-repeat": RefreshCw,
    "box-arrow-in-down": LogIn, "link-45deg": LinkIcon,
    "check2-circle": CheckCircle, "check-circle": CheckCircle,
    "calendar3": Calendar, "geo-alt": MapPin,
    "file-earmark-text": FileText, "file-pdf": FileText,
    "file-earmark-bar-graph": BarChart3,
    "exclamation-triangle-fill": AlertCircle, "intersect": Layers,
    "intersect2": Layers,
};

function IconFromString({ name, className = "size-4" }) {
    if (!name) return null;
    const Comp = LUCIDE_MAP[name];
    if (Comp) return <Comp className={className} aria-hidden="true" />;
    // Fallback: render as bi icon if unknown
    return <Icon name={name} className="size-4" />;
}

/**
 * Accordion Table Component
 *
 * Used for displaying records with nested arrays (like SION Norm Classes, Licenses)
 * that expand/collapse on click.
 */
export default function AccordionTable({data, columns, loading, onDelete, basePath, nestedFieldDefs = {}, nestedListDisplay = {}, customActions = [], lazyLoadNested = false, onToggleBoolean, inlineEditable = [], onInlineUpdate, onRowClick = null, canWrite = true}) {
    const [expandedRows, setExpandedRows] = useState(new Set());
    const [nestedData, setNestedData] = useState({});
    const [loadingNested, setLoadingNested] = useState({});
    const [togglingFields, setTogglingFields] = useState({});
    const [editingCell, setEditingCell] = useState(null); // {rowId, columnName}
    const [editValue, setEditValue] = useState("");
    const [saving, setSaving] = useState(false);

    const toggleRow = async (id, item) => {
        // If custom onRowClick is provided, use it instead of default accordion behavior
        if (onRowClick) {
            onRowClick(item);
            return;
        }

        const isCurrentlyExpanded = expandedRows.has(id);
        const newExpanded = new Set(expandedRows);

        if (isCurrentlyExpanded) {
            newExpanded.delete(id);
        } else {
            newExpanded.add(id);

            // If lazyLoadNested is enabled and we haven't loaded data for this row yet
            if (lazyLoadNested && !nestedData[id] && !loadingNested[id]) {
                setLoadingNested({...loadingNested, [id]: true});
                try {
                    const response = await api.get(`${basePath}/${id}/nested_items/`);
                    setNestedData({...nestedData, [id]: response.data});
                } catch (err) {
                    toast.error('Failed to load details. Please try again.');
                } finally {
                    setLoadingNested({...loadingNested, [id]: false});
                }
            }
        }
        setExpandedRows(newExpanded);
    };

    const handleToggleBoolean = async (item, field, currentValue) => {
        if (!onToggleBoolean) return;

        const fieldKey = `${item.id}-${field}`;
        setTogglingFields({...togglingFields, [fieldKey]: true});

        try {
            await onToggleBoolean(item, field, !currentValue);
        } catch (err) {
            toast.error('Failed to update. Please try again.');
        } finally {
            setTogglingFields({...togglingFields, [fieldKey]: false});
        }
    };

    const handleCellClick = (item, columnName) => {
        if (inlineEditable.includes(columnName)) {
            setEditingCell({rowId: item.id, columnName});
            setEditValue(item[columnName] || "");
        }
    };

    const handleSave = async (item, columnName) => {
        if (!onInlineUpdate) return;

        setSaving(true);
        try {
            await onInlineUpdate(item.id, columnName, editValue);
            setEditingCell(null);
        } catch (error) {
            console.error("Failed to update:", error);
        } finally {
            setSaving(false);
        }
    };

    const handleCancel = () => {
        setEditingCell(null);
        setEditValue("");
    };

    const handleKeyDown = (e, item, columnName) => {
        if (e.key === 'Enter') {
            handleSave(item, columnName);
        } else if (e.key === 'Escape') {
            handleCancel();
        }
    };

    const isEditing = (item, columnName) => {
        return editingCell?.rowId === item.id && editingCell?.columnName === columnName;
    };

    // Check if column should be right-aligned (numeric/currency columns)
    const isNumericColumn = (columnName) => {
        const numericPatterns = [
            'amount', 'price', 'rate', 'cost', 'total', 'subtotal',
            'quantity', 'qty', 'weight', 'count', 'number', 'inr',
            'usd', 'fc', 'cif', 'fob', 'paid', 'due', 'balance',
            'pct', 'percent', 'exc_rate', 'kg'
        ];
        const lowerColumn = columnName.toLowerCase();
        return numericPatterns.some(pattern => lowerColumn.includes(pattern));
    };

    if (loading) {
        return (
            <div className="flex flex-col items-center gap-2 py-10 text-center">
                <Loader2 className="size-8 animate-spin text-primary" />
                <span className="text-sm text-muted-foreground">Loading…</span>
            </div>
        );
    }

    if (!data || data.length === 0) {
        return (
            <div className="alert alert-info">
                No records found.
            </div>
        );
    }

    const renderNestedTable = (items, fieldKey, fieldConfig) => {
        if (!items || items.length === 0) {
            return (
                <div className="alert alert-info mb-0">
                    <small>No {fieldKey.replace(/_/g, " ")} defined.</small>
                </div>
            );
        }

        // Handle both array and object with fields property
        let actualFieldConfig = fieldConfig;
        if (!Array.isArray(fieldConfig)) {
            // Check if it's an object with fields property (e.g., {label: "Trade Lines", fields: [...]})
            if (fieldConfig && typeof fieldConfig === 'object' && Array.isArray(fieldConfig.fields)) {
                actualFieldConfig = fieldConfig.fields;
            } else {
                return (
                    <div className="alert alert-warning mb-0">
                        <small>Invalid configuration for {fieldKey.replace(/_/g, " ")}.</small>
                    </div>
                );
            }
        }

        // Get fields to display - use nestedListDisplay if available, otherwise use field config
        const listDisplayFields = nestedListDisplay[fieldKey] || [];
        let visibleFields;

        if (listDisplayFields.length > 0) {
            // Use the configured list display fields
            visibleFields = listDisplayFields.map(fieldName => {
                // Try to find the field config
                const fieldDef = actualFieldConfig.find(f => f.name === fieldName);
                if (fieldDef) {
                    return fieldDef;
                }

                // If not found, try without _label suffix
                const baseFieldName = fieldName.replace('_label', '');
                const baseField = actualFieldConfig.find(f => f.name === baseFieldName);
                if (baseField) {
                    return {...baseField, name: fieldName, actualFieldName: fieldName};
                }

                // Create a basic field definition
                return {
                    name: fieldName,
                    label: fieldName.replace(/_/g, " ").replace(/\b\w/g, l => l.toUpperCase()),
                    type: "text"
                };
            });
        } else {
            // Fallback to showing all visible fields from config
            visibleFields = actualFieldConfig.filter(f =>
                f.name !== "id" &&
                !f.read_only &&
                f.name !== "license"
            );
        }

        // Determine icon based on field name
        const getIcon = () => {
            if (fieldKey.includes("export")) return "box-arrow-up";
            if (fieldKey.includes("import")) return "box-arrow-in-down";
            return "list-ul";
        };

        return (
            <div className="mb-4">
                <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-foreground">
                    <Icon name={getIcon()} className="size-4" aria-hidden="true" />
                    {fieldKey.replace(/_/g, " ").replace(/\b\w/g, l => l.toUpperCase())}
                </div>
                <UiTable label={fieldKey.replace(/_/g, " ")} focusable={false}>
                        <TableHeader className="uppercase tracking-wide">
                        <TableRow>
                            {visibleFields.map(field => {
                                // Hide headers based on billing mode for trade lines
                                if (fieldKey === 'lines' && items.length > 0 && items[0].mode) {
                                    const mode = items[0].mode; // All lines have same mode
                                    // For CIF_INR mode: hide qty_kg, fob_inr, rate_inr_per_kg headers
                                    if (mode === 'CIF_INR' && ['qty_kg', 'fob_inr', 'rate_inr_per_kg'].includes(field.name)) {
                                        return null;
                                    }
                                    // For FOB_INR mode: hide qty_kg, exc_rate, cif_inr, rate_inr_per_kg headers
                                    if (mode === 'FOB_INR' && ['qty_kg', 'exc_rate', 'cif_inr', 'rate_inr_per_kg'].includes(field.name)) {
                                        return null;
                                    }
                                    // For QTY mode: hide cif_fc, exc_rate, cif_inr, fob_inr, pct headers
                                    if (mode === 'QTY' && ['cif_fc', 'exc_rate', 'cif_inr', 'fob_inr', 'pct'].includes(field.name)) {
                                        return null;
                                    }
                                }

                                return (
                                    <TableHead
                                        scope="col"
                                        key={field.name}
                                        className={isNumericColumn(field.name) ? "text-right" : ""}
                                    >
                                        {field.label || field.name.replace(/_/g, " ").replace(/\b\w/g, l => l.toUpperCase())}
                                    </TableHead>
                                );
                            })}
                        </TableRow>
                        </TableHeader>
                        <TableBody>
                        {items.map((item, idx) => (
                            <TableRow key={item.id || idx}>
                                {visibleFields.map(field => {
                                    // Skip fields based on billing mode for trade lines
                                    if (fieldKey === 'lines' && item.mode) {
                                        const mode = item.mode;
                                        // For CIF_INR mode: show only cif_fc, exc_rate, cif_inr (hide qty_kg, fob_inr)
                                        if (mode === 'CIF_INR' && ['qty_kg', 'fob_inr', 'rate_inr_per_kg'].includes(field.name)) {
                                            return null;
                                        }
                                        // For FOB_INR mode: show cif_fc and fob_inr (hide qty_kg, exc_rate, cif_inr, rate_inr_per_kg)
                                        if (mode === 'FOB_INR' && ['qty_kg', 'exc_rate', 'cif_inr', 'rate_inr_per_kg'].includes(field.name)) {
                                            return null;
                                        }
                                        // For QTY mode: show only qty_kg, rate_inr_per_kg (hide cif_fc, exc_rate, cif_inr, fob_inr)
                                        if (mode === 'QTY' && ['cif_fc', 'exc_rate', 'cif_inr', 'fob_inr', 'pct'].includes(field.name)) {
                                            return null;
                                        }
                                    }

                                    let value = item[field.name];

                                    // Determine if this is a decimal or integer field
                                    const isDecimalField = field.name.includes('quantity') ||
                                                          field.name.includes('cif') ||
                                                          field.name.includes('fob') ||
                                                          field.name.includes('value') ||
                                                          field.name.includes('balance') ||
                                                          field.name.includes('amount');

                                    const isIntegerField = field.name === 'serial_number' ||
                                                          field.type === 'integer';

                                    // Format based on field type
                                    if (value === null || value === undefined || value === "") {
                                        value = "-";
                                    } else if (typeof value === "boolean") {
                                        value = value ? "Yes" : "No";
                                    } else if (Array.isArray(value)) {
                                        value = value.length > 0 ? value.join(", ") : "-";
                                    } else if ((typeof value === "number" || !isNaN(parseFloat(value))) && (isDecimalField || isIntegerField)) {
                                        // Parse the value as a number
                                        const numValue = parseFloat(value);

                                        if (isIntegerField) {
                                            // Integer fields: no decimals, with Indian number format
                                            value = formatIndianNumber(Math.round(numValue), 0);
                                        } else if (isDecimalField) {
                                            // Decimal fields: 2 decimals, with Indian number format
                                            value = formatIndianNumber(numValue, 2);
                                        }
                                    } else if (field.name.includes("date") && value) {
                                        // Format date as dd-MM-yyyy
                                        const formattedDate = formatDate(value);
                                        if (formattedDate) {
                                            value = formattedDate;
                                        }
                                    }

                                    return (
                                        <TableCell key={field.name} className={(isDecimalField || isIntegerField) ? "text-end" : ""}>
                                            {value}
                                        </TableCell>
                                    );
                                })}
                            </TableRow>
                        ))}
                        </TableBody>
                    </UiTable>
            </div>
        );
    };

    return (
        <UiTable label="Records" containerClassName="rounded-none border-0">
                <TableHeader className="uppercase tracking-wide">
                <TableRow>
                    <TableHead className="w-10"></TableHead>
                    {columns.map((col) => (
                        <TableHead
                            scope="col"
                            key={col}
                            className={isNumericColumn(col) ? "text-right" : ""}
                        >
                            {col.replace(/_/g, " ").replace(/\b\w/g, (l) => l.toUpperCase())}
                        </TableHead>
                    ))}
                    <TableHead className="w-[120px]">Actions</TableHead>
                </TableRow>
                </TableHeader>
                <TableBody>
                {data.map((item) => {
                    const isExpanded = expandedRows.has(item.id);

                    return (
                        <Fragment key={item.id}>
                            {/* Main Row */}
                            <TableRow className={isExpanded ? "table-active" : ""}>
                                <TableCell>
                                    <button
                                        className="cursor-pointer border-0 bg-transparent p-0 text-primary hover:opacity-70"
                                        onClick={() => toggleRow(item.id, item)}
                                        title={isExpanded ? "Collapse" : "Expand"}
                                        aria-label={`${isExpanded ? "Collapse" : "Expand"} ${String(item[columns[0]] ?? item.id)}`}
                                        aria-expanded={isExpanded}
                                    >
                                        <span className={`inline-block transition-transform ${isExpanded ? 'rotate-90' : 'rotate-0'}`}><ChevronRight className="size-4" aria-hidden="true" /></span>
                                    </button>
                                </TableCell>
                                {columns.map((col) => {
                                    // Convert head__name to head_name for annotated fields
                                    const fieldKey = col.replace(/__/g, '_');
                                    let value = item[fieldKey] || item[col];

                                    // Format date fields as dd-MM-yyyy
                                    if (value && (col.includes("date") || col.includes("_at") || col.includes("_on"))) {
                                        const formattedDate = formatDate(value);
                                        if (formattedDate) {
                                            value = formattedDate;
                                        }
                                    }

                                    // Handle boolean fields with switch toggle
                                    const isBooleanField = typeof value === 'boolean' ||
                                                          col.startsWith('is_') ||
                                                          col.startsWith('has_');

                                    if (isBooleanField && onToggleBoolean) {
                                        const toggleKey = `${item.id}-${col}`;
                                        const isToggling = togglingFields[toggleKey];
                                        const boolValue = typeof value === 'boolean' ? value : false;

                                        return (
                                            <TableCell key={col}>
                                                {/* Accessible toggle — no Bootstrap dependency */}
                                                <label className="inline-flex cursor-pointer items-center gap-1.5">
                                                    <input
                                                        type="checkbox"
                                                        role="switch"
                                                        id={`switch-${item.id}-${col}`}
                                                        checked={boolValue}
                                                        onChange={() => handleToggleBoolean(item, col, boolValue)}
                                                        disabled={isToggling}
                                                        className="sr-only peer"
                                                        aria-label={`Toggle ${col}`}
                                                    />
                                                    <span
                                                        aria-hidden="true"
                                                        className={[
                                                            "relative inline-block h-5 w-9 rounded-full border transition-colors duration-200",
                                                            boolValue ? "border-primary/30 bg-primary" : "border-border bg-muted",
                                                            isToggling ? "cursor-wait opacity-60" : "cursor-pointer",
                                                        ].join(" ")}
                                                    >
                                                        <span className={["absolute top-0.5 size-4 rounded-full bg-white shadow-sm transition-transform duration-200", boolValue ? "translate-x-4" : "translate-x-0.5"].join(" ")} />
                                                    </span>
                                                    {isToggling && <Loader2 className="size-3.5 animate-spin text-primary" />}
                                                </label>
                                            </TableCell>
                                        );
                                    }

                                    const isEditableField = inlineEditable.includes(col);
                                    const isCurrentlyEditing = isEditing(item, col);

                                    return (
                                        <TableCell
                                            key={col}
                                            onClick={() => !isCurrentlyEditing && handleCellClick(item, col)}
                                            className={[
                                                isEditableField ? "cursor-pointer" : "",
                                                isNumericColumn(col) ? "text-right" : "",
                                            ].filter(Boolean).join(" ") || undefined}
                                            title={isEditableField ? 'Click to edit' : ''}
                                        >
                                            {isCurrentlyEditing ? (
                                                <div className="flex items-center gap-2">
                                                    <input
                                                        type="text"
                                                        className="flex h-9 rounded-lg border border-input bg-card px-3 py-2 text-sm outline-none focus-visible:border-ring"
                                                        value={editValue}
                                                        onChange={(e) => setEditValue(e.target.value)}
                                                        onKeyDown={(e) => handleKeyDown(e, item, col)}
                                                        onBlur={() => handleSave(item, col)}
                                                        autoFocus
                                                        disabled={saving}
                                                        onClick={(e) => e.stopPropagation()}
                                                    />
                                                    <Button size="icon" className="size-7" onClick={(e) => { e.stopPropagation(); handleSave(item, col); }} disabled={saving} title="Save">
                                                        <Check className="size-3.5" />
                                                    </Button>
                                                    <Button size="icon" variant="outline" className="size-7" onClick={(e) => { e.stopPropagation(); handleCancel(); }} disabled={saving} title="Cancel">
                                                        <X className="size-3.5" />
                                                    </Button>
                                                </div>
                                            ) : col === "id" ? (
                                                <Link to={`${basePath}/${item.id}/edit`}>
                                                    {value || "-"}
                                                </Link>
                                            ) : col === "license_number" ? (
                                                // Check if license has documents
                                                item.license_documents && item.license_documents.length > 0 ? (
                                                    <a
                                                        onClick={() => openAuthedFile(`licenses/${item.id}/merged-documents/`)}
                                                        className="cursor-pointer text-primary text-decoration-none"
                                                        title="View merged license documents"
                                                    >
                                                        {value || "-"}
                                                    </a>
                                                ) : (
                                                    <span className="text-muted">{value || "-"}</span>
                                                )
                                            ) : (
                                                <span>
                                                    {value || "-"}
                                                    {isEditableField && (
                                                        <Pencil className="size-4" aria-hidden="true" />
                                                    )}
                                                </span>
                                            )}
                                        </TableCell>
                                    );
                                })}
                                <TableCell>
                                    <div className="flex items-center gap-2">
                                        {customActions.map((action, idx) => {
                                            if (action.showIf && !action.showIf(item)) {
                                                return null;
                                            }
                                            return (
                                                <button
                                                    key={idx}
                                                    className={action.className || "inline-flex items-center gap-2 rounded-lg border border-border px-2.5 py-1.5 text-xs font-medium text-muted-foreground transition-colors hover:bg-muted"}
                                                    onClick={() => action.onClick(item)}
                                                    title={action.label}
                                                >
                                                    {action.icon && <IconFromString name={action.icon} />}
                                                </button>
                                            );
                                        })}
                                        {canWrite && (
                                            <>
                                            <Button size="sm" variant="outline" asChild title="Edit">
                                                <Link to={`${basePath}/${item.id}/edit`}>
                                                    <Pencil className="size-4" aria-hidden="true" />
                                                </Link>
                                            </Button>
                                            <Button size="sm" variant="outline" className="text-destructive hover:bg-destructive/10" onClick={() => onDelete(item)} title="Delete">
                                                <Trash2 className="size-4" aria-hidden="true" />
                                            </Button>
                                            </>
                                        )}
                                    </div>
                                </TableCell>
                            </TableRow>

                            {/* Nested Row (Expanded) */}
                            {isExpanded && (
                                <TableRow className="border-0 hover:bg-transparent">
                                    <TableCell colSpan={columns.length + 2} className="border-0 bg-muted/20 p-5">
                                        {loadingNested[item.id] ? (
                                            <div className="flex items-center gap-2 py-3 text-sm text-muted-foreground">
                                                <Loader2 className="size-4 animate-spin text-primary" />
                                                Loading nested items…
                                            </div>
                                        ) : (
                                            Object.entries(nestedFieldDefs).map(([fieldKey, fieldConfig]) => {
                                                // Use lazy-loaded data if available, otherwise fall back to item data
                                                const nestedItems = lazyLoadNested && nestedData[item.id]
                                                    ? nestedData[item.id][fieldKey]
                                                    : item[fieldKey];
                                                return (
                                                    <div key={`${item.id}-${fieldKey}`}>
                                                        {renderNestedTable(nestedItems, fieldKey, fieldConfig)}
                                                    </div>
                                                );
                                            })
                                        )}
                                    </TableCell>
                                </TableRow>
                            )}
                        </Fragment>
                    );
                })}
                </TableBody>
            </UiTable>
    );
}
