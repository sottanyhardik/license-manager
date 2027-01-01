import { Inbox, Loader2, RefreshCw, Tag } from "lucide-react";
import { TONE_MAP } from "../../theme/tokens";
import { normalizeNormCards } from "./normCardGridUtils";

type AvailableNorm = {
    norm_class?: unknown;
    description?: unknown;
} | string | null | undefined;


interface NormCardGridProps {
    availableNorms: AvailableNorm[];
    activeNormTab: string | null;
    setActiveNormTab: (n: string) => void;
    setReportData: (d: null) => void;
    loading: boolean;
}


/** "Available Norms" selector grid — extracted verbatim from ItemPivotReport. */
export default function NormCardGrid({ availableNorms, activeNormTab, setActiveNormTab, setReportData, loading }: NormCardGridProps) {
    const normCards = normalizeNormCards(availableNorms);

    return (
            <div className="mb-4 md:mb-6 overflow-hidden rounded-xl border border-border bg-card shadow-sm">
                {/* Header */}
                <div className="flex flex-col gap-2 border-b border-border/60 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
                    <div className="flex items-center gap-2">
                        <Tag className="size-4 text-primary" aria-hidden="true" />
                        <span className="text-sm font-bold tracking-tight text-foreground">Available Norms</span>
                        {normCards.length > 0 && (
                            <span className="rounded-full bg-primary/5 px-2 py-0.5 text-xs font-bold text-primary">
                                {normCards.length}
                            </span>
                        )}
                    </div>
                    <span className="flex items-center gap-1 text-xs text-muted-foreground sm:text-xs">
                        <RefreshCw className="size-3" aria-hidden="true" />E1, E5, E126, E132 are conversion norms
                    </span>
                </div>

                {/* Norm grid */}
                <div className="p-3 sm:p-4">
                    {normCards.length > 0 ? (
                        <div className="grid gap-2 sm:gap-3 md:gap-4" style={{ gridTemplateColumns: 'repeat(auto-fill, minmax(140px, 1fr))' }}>
                            {normCards.map(({ normClass, description, isConversionNorm }) => {
                                const isActive = activeNormTab === normClass;
                                const activeBg = isConversionNorm ? 'var(--tb-success)' : 'var(--tb-brand)';
                                const t = TONE_MAP[isConversionNorm ? 'success' : 'primary'];
                                const softBg = t.bg;
                                const softText = t.fg;
                                const softBorder = t.border;
                                return (
                                    <button
                                        key={normClass}
                                        type="button"
                                        aria-pressed={isActive}
                                        onClick={() => {
                                            if (activeNormTab !== normClass) setReportData(null);
                                            setActiveNormTab(normClass);
                                        }}
                                        style={{
                                            display: 'flex',
                                            flexDirection: 'column',
                                            alignItems: 'flex-start',
                                            padding: '10px 14px',
                                            borderRadius: 8,
                                            border: isActive ? `2px solid ${activeBg}` : `1px solid ${softBorder}`,
                                            // activeBg is a CSS var() — the old `${activeBg}dd` hex-alpha trick produced
                                            // invalid CSS (`var(--tb-success)dd`), which killed the background and left
                                            // white text on a white card. Solid var() fill is always valid + readable.
                                            background: isActive ? activeBg : softBg,
                                            color: isActive ? 'var(--primary-foreground)' : softText,
                                            cursor: 'pointer',
                                            transition: 'all 0.18s ease',
                                            boxShadow: isActive ? 'var(--tb-shadow-2)' : 'none',
                                            textAlign: 'left',
                                        }}
                                    >
                                        <div style={{ display: 'flex', alignItems: 'center', gap: 6, width: '100%' }}>
                                            <span style={{
                                                fontSize: 20, fontWeight: '800', letterSpacing: 0, lineHeight: 1,
                                                color: isActive ? 'var(--primary-foreground)' : softText,
                                            }}>{normClass}</span>
                                            {loading && isActive && (
                                                <Loader2 className="size-3.5 animate-spin ml-auto" style={{ color: 'var(--primary-foreground)' }} aria-label="Loading selected norm" />
                                            )}
                                            {isConversionNorm && !isActive && (
                                                <RefreshCw className="ml-auto size-3" style={{ color: softText, opacity: 0.6 }} aria-hidden="true" />
                                            )}
                                        </div>
                                        {description && (
                                            <span title={String(description)} style={{
                                                overflowWrap: 'anywhere',
                                                fontSize: 12, lineHeight: '1.3', marginTop: 3,
                                                color: isActive ? 'var(--primary-foreground)' : 'var(--tb-text-secondary)',
                                                overflow: 'hidden', display: '-webkit-box',
                                                WebkitLineClamp: 2, WebkitBoxOrient: 'vertical',
                                                maxWidth: '100%',
                                            }}>{description}</span>
                                        )}
                                    </button>
                                );
                            })}
                        </div>
                    ) : (
                        <div className="flex flex-col items-center py-6 text-center text-muted-foreground">
                            <Inbox className="mb-2 size-8 opacity-30" aria-hidden="true" />
                            <p className="text-sm">No norms available. Try adjusting the filters.</p>
                        </div>
                    )}
                </div>
            </div>
    );
}
