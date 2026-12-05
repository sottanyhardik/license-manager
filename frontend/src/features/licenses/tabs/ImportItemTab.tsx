import NormMappingPanel from "@/pages/license-overview/NormMappingPanel";
import ItemsTab from "@/pages/license-overview/ItemsTab";

/** Import Item tab: the existing overview Items body (`licenses/:id/overview-items/`). */
export default function ImportItemTab({ licenseId, canWrite }: { licenseId: number; canWrite: boolean }) {
    return <>
        <NormMappingPanel licenseId={licenseId} canWrite={canWrite} />
        <ItemsTab licenseId={licenseId} isActive />
    </>;
}
