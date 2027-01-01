import { useState, type ReactNode } from "react";
import { ChevronDown, Filter, Loader2, X } from "lucide-react";
import { Button } from "@/components/ui/button";

export function FilterPanel({ children, activeCount, isUpdating = false, onClear, clearDisabled = false }: {
  children: ReactNode; activeCount: number; isUpdating?: boolean; onClear: () => void; clearDisabled?: boolean;
}) {
  // Phones (<640px) start collapsed; children stay mounted so filter state/behaviour is unchanged.
  const [open, setOpen] = useState(() => typeof window === "undefined" || !window.matchMedia || !window.matchMedia("(max-width: 639px)").matches);
  return <section aria-label="Filters" className="rounded-lg border border-border/70 bg-card shadow-sm">
    <div className="flex min-h-11 items-center gap-2 border-b border-border/60 px-3 py-2">
      <Filter className="size-4 text-muted-foreground" aria-hidden="true" />
      <h2 className="text-sm font-semibold">Filters</h2>
      {activeCount > 0 && <span className="text-xs text-muted-foreground">{activeCount} active</span>}
      {isUpdating && <span role="status" className="ml-auto inline-flex items-center gap-1 text-xs text-muted-foreground"><Loader2 className="size-3 animate-spin motion-reduce:animate-none" />Updating</span>}
      <Button type="button" variant="ghost" size="sm" className={isUpdating ? "" : "ml-auto"} onClick={onClear} disabled={clearDisabled}><X className="size-3.5" />Clear Filters</Button>
      <Button type="button" variant="ghost" size="icon" className="sm:hidden" aria-expanded={open} aria-label={open ? "Hide filters" : "Show filters"} onClick={() => setOpen((v) => !v)}><ChevronDown className={open ? "size-4 rotate-180" : "size-4"} aria-hidden="true" /></Button>
    </div>
    <div className={open ? "p-3" : "p-3 max-sm:hidden"}>{children}</div>
  </section>;
}

export function FilterGrid({ children }: { children: ReactNode }) {
  return <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">{children}</div>;
}

export function FilterField({ children, wide = false }: { children: ReactNode; wide?: boolean }) {
  return <div className={wide ? "xl:col-span-2" : ""}>{children}</div>;
}
