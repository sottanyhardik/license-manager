import LicenseExportPanel from "../../components/reports/LicenseExportPanel";
import { buildExportFilename } from "../../utils/exportFilename";

export default function ActiveLicenses() {
    return (
        <LicenseExportPanel
            title="Active Licenses Report"
            description="Export all active licenses from today minus the selected lookback period onward"
            daysLabel="Days to look back"
            defaultDays={30}
            helpText={(days) => `Shows licenses expiring from ${days} days ago onward`}
            endpoint={(days, licenseType) => `reports/active-licenses/?format=excel&days=${days}&license_type=${licenseType}`}
            filename={() => buildExportFilename("active-licenses", "xlsx")}
            features={[
                "Separate sheets for each SION norm",
                "Items grouped by FK with merged serial numbers",
                "Condition notes displayed below items",
                "Item-wise summary per norm",
                "Explicit licence type filter: All, DFIA only, or MITC only",
                "Excludes licenses with balance < 100",
                "Shows active licenses expiring from today minus the selected lookback period onward",
            ]}
        />
    );
}
