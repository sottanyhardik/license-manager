import type { ReactNode } from "react";
import { Loader2, RefreshCw } from "lucide-react";
import PageHeader, { type Breadcrumb } from "@/components/PageHeader";
import StatCard from "@/components/StatCard";
import { Button } from "@/components/ui/button";

export interface WorkspaceKpi { label: string; value: ReactNode; loading?: boolean }

interface Props {
    breadcrumbs?: Breadcrumb[];
    title: ReactNode;
    description?: ReactNode;
    /** Secondary actions (exports...). */
    actions?: ReactNode;
    /** Primary Create; pass already permission-gated (omit for viewers). */
    primaryAction?: ReactNode;
    kpis?: WorkspaceKpi[];
    /** Renders the Refresh button when provided. */
    onRefresh?: () => void;
    refreshing?: boolean;
}

/** Shell header: PageHeader + Refresh + primary action, with an optional KPI row beneath. */
export default function WorkspaceHeader({ breadcrumbs, title, description, actions, primaryAction, kpis, onRefresh, refreshing, }: Props) {
    return (
        <>
            <PageHeader
                breadcrumbs={breadcrumbs}
                title={title}
                description={description}
                actions={<>
                    {actions}
                    {onRefresh && (
                        <Button variant="outline" size="sm" onClick={onRefresh} disabled={refreshing} aria-label="Refresh">
                            {refreshing ? <Loader2 className="size-3.5 animate-spin" aria-hidden="true" /> : <RefreshCw className="size-3.5" aria-hidden="true" />}
                            <span className="hidden sm:inline">Refresh</span>
                        </Button>
                    )}
                    {primaryAction}
                </>}
            />
            {kpis && kpis.length > 0 && (
                <div className="-mt-2 mb-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
                    {kpis.map((k) => <StatCard key={k.label} label={k.label} value={k.value} loading={k.loading} compact />)}
                </div>
            )}
        </>
    );
}
