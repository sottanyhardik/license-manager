import { AlertTriangle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { getErrorMessage } from "@/utils/errorUtils";

/** Load-failure state for a reconciliation tab: announced to screen readers, with a retry. */
export default function ReconQueryError({ error, onRetry }: { error: unknown; onRetry: () => void }) {
    return (
        <div role="alert" className="flex flex-wrap items-center gap-3 p-4 text-sm text-destructive">
            <AlertTriangle className="size-4 shrink-0" aria-hidden="true" />
            <span className="min-w-0 flex-1">{getErrorMessage(error)}</span>
            <Button type="button" variant="outline" size="sm" onClick={onRetry}>Retry</Button>
        </div>
    );
}
