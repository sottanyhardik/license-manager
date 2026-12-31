import { useQuery, type QueryClient } from "@tanstack/react-query";
import api from "@/api/axios";
import { buildLicenseEndpoint, normalizeLicenseBalanceData } from "@/components/licenseBalanceHelpers";

/** One import item as returned by `GET licenses/<id>/` (only the fields the overview edits). */
export interface LicenseDetailItem {
    id: number;
    items?: number[];
    items_detail?: Array<{ id: number; name: string }>;
    condition_type?: string | null;
    [key: string]: unknown;
}

export interface LicenseDetail {
    id: number;
    condition_sheet?: string | null;
    balance_report_notes?: string | null;
    get_norm_class?: string | null;
    import_license: LicenseDetailItem[];
    [key: string]: unknown;
}

export const licenseDetailKey = (licenseId: string | number | undefined) => ["license-detail", String(licenseId ?? "")] as const;

/**
 * The full licence record (`GET licenses/<id>/`), used for the fields the overview
 * endpoints don't carry: per-item name tags and marking, condition sheet and notes.
 */
export function useLicenseDetail(licenseId: string | number | undefined, enabled = true) {
    return useQuery<LicenseDetail>({
        queryKey: licenseDetailKey(licenseId),
        queryFn: async () => {
            const { data } = await api.get(buildLicenseEndpoint(licenseId));
            const normalized = normalizeLicenseBalanceData(data);
            if (!normalized) throw new Error("Malformed license response");
            return normalized as LicenseDetail;
        },
        enabled: enabled && licenseId !== undefined && licenseId !== null && licenseId !== "",
    });
}

/** Update the cached licence record in place (optimistic edits and post-save sync). */
export function updateCachedLicense(qc: QueryClient, licenseId: string | number | undefined, update: (d: LicenseDetail) => LicenseDetail) {
    qc.setQueryData<LicenseDetail>(licenseDetailKey(licenseId), (prev) => (prev ? update(prev) : prev));
}

export function updateCachedItem(qc: QueryClient, licenseId: string | number | undefined, itemId: number, patch: Partial<LicenseDetailItem>) {
    updateCachedLicense(qc, licenseId, (d) => ({
        ...d,
        import_license: d.import_license.map((it) => (it.id === itemId ? { ...it, ...patch } : it)),
    }));
}
