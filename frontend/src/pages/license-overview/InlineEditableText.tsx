import { useEffect, useState } from "react";
import { toast } from "sonner";
import api from "@/api/axios";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";

interface Props {
    licenseId: string | number;
    /** Field on `licenses/<id>/` that is written, e.g. `condition_sheet`. */
    fieldName: "condition_sheet" | "balance_report_notes";
    label: string;
    text: string;
    canEdit: boolean;
    onSaved: (value: string) => void;
}

/** Free-text licence field: click to edit, Save writes `PATCH licenses/<id>/ { [fieldName]: text }`. */
export default function InlineEditableText({ licenseId, fieldName, label, text, canEdit, onSaved }: Props) {
    const [editing, setEditing] = useState(false);
    const [value, setValue] = useState(text);
    const [saving, setSaving] = useState(false);

    useEffect(() => setValue(text), [text]);

    const save = async () => {
        setSaving(true);
        try {
            await api.patch(`licenses/${licenseId}/`, { [fieldName]: value });
            onSaved(value);
            setEditing(false);
            toast.success(`${label} saved successfully`);
        } catch {
            toast.error(`Failed to save ${label}`);
        } finally {
            setSaving(false);
        }
    };

    const cancel = () => {
        setValue(text);
        setEditing(false);
    };

    if (editing) {
        return (
            <div className="space-y-2">
                <Textarea
                    aria-label={label}
                    rows={4}
                    value={value}
                    onChange={(e) => setValue(e.target.value)}
                    placeholder={`Enter ${label.toLowerCase()} here…`}
                />
                <div className="flex gap-2">
                    <Button size="sm" onClick={save} disabled={saving}>{saving ? "Saving…" : "Save"}</Button>
                    <Button size="sm" variant="outline" onClick={cancel} disabled={saving}>Cancel</Button>
                </div>
            </div>
        );
    }

    const content = value || <span className="italic text-muted-foreground">{canEdit ? `Click to add ${label.toLowerCase()}…` : "—"}</span>;
    if (!canEdit) return <div className="min-h-12 whitespace-pre-wrap rounded-md border border-border bg-muted/30 p-3 text-sm">{content}</div>;
    return (
        <button
            type="button"
            onClick={() => setEditing(true)}
            aria-label={`Edit ${label}`}
            className="block min-h-12 w-full cursor-pointer whitespace-pre-wrap rounded-md border border-border bg-muted/30 p-3 text-left text-sm hover:border-primary"
        >
            {content}
        </button>
    );
}
