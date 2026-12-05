import DataTable from "@/components/DataTable";
import { getErrorMessage } from "@/utils/errorUtils";
import { useReconTabQuery } from "./useReconTabQuery";
import ReconPagination from "./ReconPagination";
import { fmtList, pick, type ReconRow } from "./reconciliationHelpers";

const COLUMNS = [
    "duplicate_type",
    "source_reference",
    "source_ids",
    "canonical_source_id",
    "status",
    "reason",
    "recommended_action",
    "evidence",
];

function formatEvidence(value: unknown): string {
    if (!value || typeof value !== "object") return "—";
    return Object.entries(value as Record<string, unknown>)
        .map(([key, raw]) => `${key}: ${fmtList(raw)}`)
        .join("; ") || "—";
}

export default function DuplicateSourcesTab() {
    const { data, isLoading, isError, error, pagination } = useReconTabQuery(
        "duplicate-sources",
        "reconciliation/duplicate-sources/",
    );

    if (isError) {
        return <p className="p-4 text-sm text-destructive">{getErrorMessage(error)}</p>;
    }

    return (
        <>
            <DataTable
                data={data ?? []}
                columns={COLUMNS}
                loading={isLoading}
                customCellRender={{
                    duplicate_type: (item: ReconRow) => String(pick(item, "duplicate_type") ?? "—"),
                    source_reference: (item: ReconRow) => String(pick(item, "source_reference") ?? "—"),
                    source_ids: (item: ReconRow) => fmtList(pick(item, "source_ids")),
                    canonical_source_id: (item: ReconRow) => String(pick(item, "canonical_source_id") ?? "—"),
                    status: (item: ReconRow) => String(pick(item, "status") ?? "—"),
                    reason: (item: ReconRow) => String(pick(item, "reason") ?? "—"),
                    recommended_action: (item: ReconRow) => String(pick(item, "recommended_action") ?? "—"),
                    evidence: (item: ReconRow) => formatEvidence(pick(item, "evidence")),
                }}
                customActions={[]}
            />
            <ReconPagination pagination={pagination} />
        </>
    );
}
