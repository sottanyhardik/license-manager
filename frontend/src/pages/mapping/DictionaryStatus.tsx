import { useQuery } from "@tanstack/react-query";

import api from "@/api/axios";

type Stats = {
    confirmed_mappings: number; manual_applied: number; auto_reused: number;
    conflicts: number; unmatched_records: number; unmatched_descriptions: number;
};

/** Development-only registry status. The backend answers 404 in production, so nothing renders there. */
export default function DictionaryStatus() {
    const { data } = useQuery({
        queryKey: ["import-dictionary-stats"],
        queryFn: async ({ signal }) =>
            (await api.get<Stats>("item-pivot/matching/item-name-mapping/import/dictionary-stats/", { signal })).data,
        staleTime: 30_000,
        retry: false,
    });
    if (typeof data?.confirmed_mappings !== "number") return null;
    const cells: [string, number][] = [
        ["Total confirmed mappings", data.confirmed_mappings],
        ["Manually applied", data.manual_applied],
        ["Automatically reused", data.auto_reused],
        ["Unmatched records", data.unmatched_records],
        ["Conflicts", data.conflicts],
    ];
    return (
        <div role="status" aria-label="Runtime dictionary" className="flex flex-wrap items-center gap-x-4 gap-y-1 rounded-lg border border-dashed border-border/70 bg-muted/30 px-3 py-1.5 text-xs">
            <span className="font-semibold">Runtime Dictionary (dev)</span>
            {cells.map(([label, value]) => (
                <span key={label}>{label}: <strong>{value.toLocaleString()}</strong></span>
            ))}
        </div>
    );
}
