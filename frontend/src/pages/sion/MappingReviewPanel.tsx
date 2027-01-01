import { useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { getMappingReview, type MappingReview, type MappingStatus } from "./sionPlanApi";

// Read-only: statuses come from the server (derived, not stored); there is intentionally no approve action.
const LABEL: Record<MappingStatus, string> = {
    MAPPED: "Mapped", NOT_VERIFIED: "Not verified", MULTI_MATCH: "Multiple matches", UNMAPPED: "Unmapped",
};
const ORDER: MappingStatus[] = ["MAPPED", "NOT_VERIFIED", "MULTI_MATCH", "UNMAPPED"];

export default function MappingReviewPanel({ licenseId }: { licenseId: number }) {
    const [data, setData] = useState<MappingReview | null>(null);
    const [error, setError] = useState(false);

    useEffect(() => {
        let live = true;
        setData(null); setError(false);
        getMappingReview(licenseId).then((d) => live && setData(d)).catch(() => live && setError(true));
        return () => { live = false; };
    }, [licenseId]);

    if (error) return <p role="alert" className="text-sm text-destructive">Could not load the mapping review.</p>;
    if (!data) return <div role="status" aria-label="Loading" className="text-sm text-muted-foreground">Loading...</div>;

    return (
        <section aria-label="Mapping review" className="space-y-3">
            <h2 className="text-sm font-semibold">Mapping review - licence {data.license.license_number}</h2>
            <ul className="flex flex-wrap gap-2 text-xs">
                {ORDER.map((s) => <li key={s}><Badge variant="outline">{LABEL[s]}: {data.counts[s]}</Badge></li>)}
            </ul>
            <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                    <thead><tr><th className="p-1">#</th><th className="p-1">HSN</th><th className="p-1">Description</th>
                        <th className="p-1">Item name</th><th className="p-1">Status</th><th className="p-1">Note</th></tr></thead>
                    <tbody>
                        {data.import_items.map((r) => (
                            <tr key={r.import_item_id} className="border-t align-top">
                                <td className="p-1">{r.serial_number}</td>
                                <td className="p-1">{r.hs_code || "-"}</td>
                                <td className="p-1">{r.description}</td>
                                <td className="p-1">{r.items.map((i) => i.name).join(", ") || "-"}</td>
                                <td className="p-1"><Badge variant={r.status === "MAPPED" ? "secondary" : "outline"}>{LABEL[r.status]}</Badge></td>
                                <td className="p-1 text-muted-foreground">{r.reason}</td>
                            </tr>
                        ))}
                    </tbody>
                </table>
            </div>
        </section>
    );
}
