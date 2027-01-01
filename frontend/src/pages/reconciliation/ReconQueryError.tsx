import { ErrorState } from "@/components/ui/error-state";
import { getErrorMessage } from "@/utils/errorUtils";

/** Load-failure state for a reconciliation tab: shared ErrorState (role=alert + Retry). */
export default function ReconQueryError({ error, onRetry }: { error: unknown; onRetry: () => void }) {
    return <ErrorState className="py-6" title="Could not load data" message={getErrorMessage(error)} onRetry={onRetry} />;
}
