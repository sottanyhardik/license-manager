import { Badge } from "@/components/ui/badge";
import { FileText } from "lucide-react";

// Tinted badges for a trade's direction + license type. Extracted from MasterForm.
type Tone = 'default' | 'success' | 'warning' | 'info' | 'secondary';
const DIR_TONE: Record<string, Tone> = { PURCHASE: 'default', SALE: 'success', COMMISSION_PURCHASE: 'warning', COMMISSION_SALE: 'default' };
const DIR_LABELS: Record<string, string> = { PURCHASE: 'Purchase', SALE: 'Sale', COMMISSION_PURCHASE: 'Commission Purchase', COMMISSION_SALE: 'Commission Sale' };
const LT_TONE: Record<string, Tone> = { DFIA: 'info', INCENTIVE: 'warning' };
const LT_LABELS: Record<string, string> = { DFIA: 'DFIA License', INCENTIVE: 'Incentive License' };

export default function TradeMetaBadges({ direction, licenseType }: { direction: string; licenseType?: string }) {
    const directionLabel = DIR_LABELS[direction] || direction;
    const licenseLabel = licenseType ? (LT_LABELS[licenseType] || licenseType) : undefined;
    return (
        <div className="flex flex-wrap gap-1.5" aria-label={`Trade: ${directionLabel}${licenseLabel ? `; ${licenseLabel}` : ''}`}>
            <Badge variant={DIR_TONE[direction] || 'secondary'} className="min-h-6 font-semibold">
                {directionLabel}
            </Badge>
            {licenseType && (
                <Badge variant={LT_TONE[licenseType] || 'secondary'} className="min-h-6 font-semibold">
                    <FileText className="size-4" aria-hidden="true" />
                    {licenseLabel}
                </Badge>
            )}
        </div>
    );
}
