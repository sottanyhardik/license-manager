import { Badge } from "@/components/ui/badge";
import type { ReconStatus } from "./types";

const VARIANT: Record<ReconStatus, "success" | "info" | "warning" | "destructive" | "secondary"> = {
    MATCHED: "success", EXTERNAL: "info", PENDING: "warning", UNMATCHED: "destructive", HIDDEN: "secondary",
};

export default function StatusBadge({ status }: { status: ReconStatus }) {
    return <Badge variant={VARIANT[status] ?? "secondary"}>{status}</Badge>;
}
