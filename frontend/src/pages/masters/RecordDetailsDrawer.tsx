import { RecordDrawer } from "@/components/workspace";
import { Button } from "@/components/ui/button";

interface Props {
    open: boolean;
    title: string;
    /** The already-loaded list row; scalar fields only (no extra API call). Undefined = not on the current page. */
    row?: Record<string, unknown>;
    /** Keys the list already shows (e.g. metadata.list_display); when absent, ids and audit/internal fields are hidden. */
    fields?: string[];
    onClose: () => void;
    loading?: boolean;
    /** The by-id fetch failed (404/403/network). */
    error?: boolean;
    /** Writers only. */
    onEdit?: () => void;
}

const label = (key: string) => key.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());

const HIDDEN = /^(id|.*_ids?|created_.*|modified_.*|updated_.*|is_deleted|.*password.*|.*token.*|.*secret.*)$/i;

/** Read-only key/value view of a list row, for modules with no dedicated detail view (BOE, allotments, incentive). */
export default function RecordDetailsDrawer({ open, title, row, fields, onClose, loading, error, onEdit }: Props) {
    const entries = Object.entries(row ?? {}).filter(([k, v]) =>
        k !== "id" && (fields?.length ? fields.includes(k) : !HIDDEN.test(k)) && ["string", "number", "boolean"].includes(typeof v) && v !== "");
    return (
        <RecordDrawer open={open} title={title} description="Read-only view" onClose={onClose}>
            <div className="px-4 pb-4">
                {onEdit && row && <Button size="sm" className="mb-3" onClick={onEdit}>Edit</Button>}
                {row ? (
                    <dl className="grid grid-cols-1 gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
                        {entries.map(([k, v]) => (
                            <div key={k} className="min-w-0">
                                <dt className="text-xs text-muted-foreground">{label(k)}</dt>
                                <dd className="break-words text-foreground">{typeof v === "boolean" ? (v ? "Yes" : "No") : String(v)}</dd>
                            </div>
                        ))}
                    </dl>
                ) : loading ? (
                    <p className="text-sm text-muted-foreground" role="status">Loading…</p>
                ) : error ? (
                    <p className="text-sm text-muted-foreground" role="alert">Record not found or not accessible.</p>
                ) : (
                    <p className="text-sm text-muted-foreground">This record is not on the current page of the list.</p>
                )}
            </div>
        </RecordDrawer>
    );
}
