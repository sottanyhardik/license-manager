import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { fetchSionNormSummaries, type SionNormSummary } from "@/api/planningRuleApi";
import { Button } from "@/components/ui/button";

/** Planning rules live per SION norm: one "Add rule" link per norm this item belongs to. */
export default function ItemNameRules({ itemId, norms, canWrite }: { itemId: number; norms: number[]; canWrite: boolean }) {
    const [summaries, setSummaries] = useState<SionNormSummary[] | null>(null);
    useEffect(() => {
        let live = true;
        fetchSionNormSummaries().then((rows) => { if (live) setSummaries(rows); }).catch(() => { if (live) setSummaries([]); });
        return () => { live = false; };
    }, []);
    if (!norms.length) return <p className="text-sm text-muted-foreground">This item has no SION norm, so no planning rule can be added.</p>;
    return (
        <ul className="space-y-2">
            {norms.map((id) => {
                const code = summaries?.find((row) => row.id === id)?.norm_class ?? `SION ${id}`;
                return (
                    <li key={id} className="flex items-center justify-between rounded-md border px-3 py-2 text-sm">
                        <span>{code}</span>
                        {canWrite && (
                            <Button asChild size="sm" variant="outline">
                                <Link to={`/planning?sion=${id}&view=rules&new_rule=1&item=${itemId}`}>Add rule</Link>
                            </Button>
                        )}
                    </li>
                );
            })}
        </ul>
    );
}
