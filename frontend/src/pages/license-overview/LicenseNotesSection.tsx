import { useContext } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { AuthContext } from "@/context/AuthContext";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import InlineEditableText from "./InlineEditableText";
import { updateCachedLicense, useLicenseDetail } from "./useLicenseDetail";

/** Condition sheet and balance-report notes: the two free-text fields of a licence. */
export default function LicenseNotesSection({ licenseId, isActive }: { licenseId: string | number | undefined; isActive: boolean }) {
    const { hasRole } = useContext(AuthContext);
    const qc = useQueryClient();
    const { data } = useLicenseDetail(licenseId, isActive);
    if (!data || licenseId === undefined) return null;
    const canEdit = hasRole("LICENSE_MANAGER");

    return (
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
            <Card className="border-border/70 shadow-sm">
                <CardHeader className="px-4 py-3"><CardTitle>Condition Sheet</CardTitle></CardHeader>
                <CardContent className="px-4 pb-4">
                    <InlineEditableText
                        licenseId={licenseId}
                        fieldName="condition_sheet"
                        label="Condition Sheet"
                        text={data.condition_sheet ?? ""}
                        canEdit={canEdit}
                        onSaved={(v) => updateCachedLicense(qc, licenseId, (d) => ({ ...d, condition_sheet: v }))}
                    />
                </CardContent>
            </Card>
            <Card className="border-border/70 shadow-sm">
                <CardHeader className="px-4 py-3"><CardTitle>Notes</CardTitle></CardHeader>
                <CardContent className="px-4 pb-4">
                    <InlineEditableText
                        licenseId={licenseId}
                        fieldName="balance_report_notes"
                        label="Notes"
                        text={data.balance_report_notes ?? ""}
                        canEdit={canEdit}
                        onSaved={(v) => updateCachedLicense(qc, licenseId, (d) => ({ ...d, balance_report_notes: v }))}
                    />
                </CardContent>
            </Card>
        </div>
    );
}
