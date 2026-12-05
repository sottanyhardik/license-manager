import { useCallback, useId, useState, useMemo } from "react";
import { useUrlFilters } from "@/hooks/useUrlFilters";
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


const DAYS_KEYS = ["days"] as const;
const FILTER_KEYS = ["days", "license_type"] as const;
const LICENCE_TYPE_LABELS = {
    all: "All licence types",
    dfia: "DFIA only",
    mitc: "MITC only",
} as const;

type LicenceTypeFilter = keyof typeof LICENCE_TYPE_LABELS;

type LicenseExportPanelProps = {
    title: string;
    description: string;
    daysLabel: string;
    helpText: (days: number) => string;
    endpoint: (days: number, licenseType: LicenceTypeFilter) => string;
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
    // `days` lives in the URL (?days=N) so the filter survives refresh and back/forward.
    const normalize = useCallback(
        (raw: { days: string | null; license_type: string | null }) => {
            const licenseType = raw.license_type;
            const normalizedLicenseType =
                licenseType === "dfia" || licenseType === "mitc" ? licenseType : "all";

            return {
                days: String(normalizeExportDays(raw.days ?? defaultDays, defaultDays)),
                license_type: normalizedLicenseType,
            };
        },
        [defaultDays],
    );
    const [filters, setFilters] = useUrlFilters(FILTER_KEYS, normalize);
    const days = Number(filters.days);
    const licenseType = filters.license_type as LicenceTypeFilter;
    const setDays = (next: number) => setFilters({ days: String(normalizeExportDays(next, defaultDays)) }, { replace: true });
    const setLicenseType = (next: LicenceTypeFilter) => setFilters({ license_type: next }, { replace: true });
    const [loading, setLoading] = useState(false);
    const daysInputId = useId();
    const licenseTypeInputId = useId();
    const daysHelpId = `${daysInputId}-help`;

    const handleExport = async () => {
        const exportDays = normalizeExportDays(days, defaultDays);
        if (exportDays !== days) {
            setDays(exportDays);
        }
        setLoading(true);
        try {
            await openAuthedFile(endpoint(exportDays, licenseType), filename(exportDays));
        } catch (error) {
            toast.error(error?.response?.data?.error || "Failed to download report. Please try again.");
        } finally {
            setLoading(false);
        }
    };

    return (
        <>
            <PageHeader pretitle="Reports" title={title} description={description} />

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
                            <p id={daysHelpId} className="mt-1.5 text-[11.5px] text-muted-foreground">{helpText(days)}</p>
                        </div>
                        <div className="mb-4">
                            <Label className="mb-1.5" htmlFor={licenseTypeInputId}>Licence type</Label>
                            <select
                                id={licenseTypeInputId}
                                className="flex h-10 w-full rounded-lg border border-input bg-card px-3 py-2 text-sm shadow-sm outline-none transition-[color,box-shadow,border-color] hover:border-input/80 focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/30"
                                value={licenseType}
                                onChange={(event) => setLicenseType(event.target.value as LicenceTypeFilter)}
                            >
                                <option value="all">{LICENCE_TYPE_LABELS.all}</option>
                                <option value="dfia">{LICENCE_TYPE_LABELS.dfia}</option>
                                <option value="mitc">{LICENCE_TYPE_LABELS.mitc}</option>
                            </select>
                        </div>

                        {/* Active Filters Display */}
                        <LicenseExportPanelActiveFiltersDisplay
                            days={days}
                            licenseType={licenseType}
                            defaultDays={defaultDays}
                            onRemoveFilter={(key) => {
                                if (key === "days") {
                                    setDays(normalizeExportDays(defaultDays));
                                } else {
                                    setLicenseType("all");
                                }
                            }}
                            onClearAll={() => setFilters({
                                days: String(normalizeExportDays(defaultDays)),
                                license_type: "all",
                            }, { replace: true })}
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
                                    <li key={`${f}-${i}`} className="flex items-start gap-2 text-[13px] text-foreground">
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
    licenseType,
    defaultDays,
    onRemoveFilter,
    onClearAll,
}: {
    days: number;
    licenseType: LicenceTypeFilter;
    defaultDays: number;
    onRemoveFilter: (key: string) => void;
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
        if (licenseType !== "all") {
            items.push({
                key: "license_type",
                label: "Licence type",
                value: LICENCE_TYPE_LABELS[licenseType],
            });
        }

        return items;
    }, [days, defaultDays, licenseType]);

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
