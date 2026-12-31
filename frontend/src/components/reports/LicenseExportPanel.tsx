import { useId, useState, useMemo } from "react";
import { toast } from "sonner";
import { Download, Loader2, CheckCircle2 } from "lucide-react";

import PageHeader from "@/components/PageHeader";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import ActiveFilters, { type ActiveFilterItem } from "@/components/ActiveFilters";
import { openAuthedFile } from "@/utils/documentDownload";
import { MAX_DAYS, MIN_DAYS, normalizeExportDays } from "./licenseExportHelpers";


type LicenseExportPanelProps = {
    title: string;
    description: string;
    daysLabel: string;
    helpText: (days: number) => string;
    endpoint: (days: number) => string;
    filename: (days: number) => string;
    features?: string[];
    defaultDays?: number;
};

/**
 * Shared export panel for the near-identical Expiring/Active license reports.
 */
export default function LicenseExportPanel({
    title,
    description,
    daysLabel,
    helpText,            // (days) => string
    endpoint,            // (days) => string
    filename,            // (days) => string
    features = [],
    defaultDays = 30,
}: LicenseExportPanelProps) {
    const [days, setDays] = useState(() => normalizeExportDays(defaultDays));
    const [loading, setLoading] = useState(false);
    const daysInputId = useId();
    const daysHelpId = `${daysInputId}-help`;

    const handleExport = async () => {
        const exportDays = normalizeExportDays(days, defaultDays);
        if (exportDays !== days) {
            setDays(exportDays);
        }
        setLoading(true);
        try {
            await openAuthedFile(endpoint(exportDays), filename(exportDays));
        } catch (error) {
            toast.error(error?.response?.data?.error || "Failed to download report. Please try again.");
        } finally {
            setLoading(false);
        }
    };

    return (
        <>
            <PageHeader breadcrumbs={[{ label: "Reports", to: "/reports" }, { label: title }]} title={title} description={description} />

            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                <Card>
                    <CardHeader className="border-b"><CardTitle className="text-sm">Export Settings</CardTitle></CardHeader>
                    <CardContent className="pt-5">
                        <div className="mb-4">
                            <Label className="mb-1.5" htmlFor={daysInputId}>{daysLabel}</Label>
                            <Input
                                id={daysInputId}
                                type="number"
                                min={MIN_DAYS}
                                max={MAX_DAYS}
                                value={days}
                                aria-describedby={daysHelpId}
                                onChange={(e) => setDays(normalizeExportDays(e.target.value, defaultDays))}
                            />
                            <p id={daysHelpId} className="mt-1.5 text-xs text-muted-foreground">{helpText(days)}</p>
                        </div>

                        {/* Active Filters Display */}
                        <LicenseExportPanelActiveFiltersDisplay
                            days={days}
                            defaultDays={defaultDays}
                            onRemoveFilter={() => setDays(normalizeExportDays(defaultDays))}
                            onClearAll={() => setDays(normalizeExportDays(defaultDays))}
                        />

                        <Button onClick={handleExport} disabled={loading}>
                            {loading ? <Loader2 className="size-4 animate-spin" /> : <Download className="size-4" />}
                            {loading ? "Generating…" : "Download Excel Report"}
                        </Button>
                    </CardContent>
                </Card>

                {features.length > 0 && (
                    <Card>
                        <CardHeader className="border-b"><CardTitle className="text-sm">Report Features</CardTitle></CardHeader>
                        <CardContent className="pt-5">
                            <ul className="flex flex-col gap-2.5">
                                {features.map((f, i) => (
                                    <li key={`${f}-${i}`} className="flex items-start gap-2 text-sm text-foreground">
                                        <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-success" />
                                        {f}
                                    </li>
                                ))}
                            </ul>
                        </CardContent>
                    </Card>
                )}
            </div>
        </>
    );
}

/**
 * LicenseExportPanelActiveFiltersDisplay — shows the active days filter
 */
function LicenseExportPanelActiveFiltersDisplay({
    days,
    defaultDays,
    onRemoveFilter,
    onClearAll,
}: {
    days: number;
    defaultDays: number;
    onRemoveFilter: () => void;
    onClearAll: () => void;
}) {
    const activeFilters: ActiveFilterItem[] = useMemo(() => {
        const items: ActiveFilterItem[] = [];

        if (days !== defaultDays) {
            items.push({
                key: 'days',
                label: 'Days Filter',
                value: `${days} days`,
            });
        }

        return items;
    }, [days, defaultDays]);

    if (activeFilters.length === 0) {
        return null;
    }

    return (
        <div className="mb-4">
            <ActiveFilters
                filters={activeFilters}
                onRemove={onRemoveFilter}
                onClearAll={onClearAll}
                showCount={false}
            />
        </div>
    );
}
