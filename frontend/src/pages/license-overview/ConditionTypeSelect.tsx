import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import api from "@/api/axios";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { updateCachedItem, type LicenseDetailItem } from "./useLicenseDetail";

// License marking maps to the backend `condition_type`; "" (shown as None) clears the restriction.
const OPTIONS = [
    { value: "", label: "None" },
    { value: "AU", label: "AU" },
    { value: "10%", label: "10%" },
    { value: "5%", label: "5%" },
    { value: "3%", label: "3%" },
    { value: "2%", label: "2%" },
];
// Radix Select cannot hold an empty-string value, so "None" travels as a sentinel.
const NONE = "__none__";

/** Marking of one import item. Change writes `PATCH license-items/<id>/ { condition_type }`, optimistic, reverted on failure. */
export default function ConditionTypeSelect({ licenseId, item, canEdit }: { licenseId: string | number; item: LicenseDetailItem; canEdit: boolean }) {
    const qc = useQueryClient();
    const current = item.condition_type || "";

    const change = async (picked: string) => {
        const next = picked === NONE ? "" : picked;
        if (next === current) return;
        updateCachedItem(qc, licenseId, item.id, { condition_type: next });
        try {
            await api.patch(`license-items/${item.id}/`, { condition_type: next });
            toast.success("License marking updated");
        } catch (err: any) {
            updateCachedItem(qc, licenseId, item.id, { condition_type: current });
            toast.error(err?.response?.data?.detail || err?.response?.data?.condition_type?.[0] || "Failed to update license marking");
        }
    };

    if (!canEdit) return <span>{current || "—"}</span>;
    return (
        <Select value={current || NONE} onValueChange={change}>
            <SelectTrigger size="sm" aria-label={`License marking for item ${item.id}`} className="w-28">
                <SelectValue />
            </SelectTrigger>
            <SelectContent>
                {OPTIONS.map((o) => <SelectItem key={o.value || NONE} value={o.value || NONE}>{o.label}</SelectItem>)}
            </SelectContent>
        </Select>
    );
}
