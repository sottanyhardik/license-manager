import { useLocation, useNavigate } from "react-router-dom";

import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";

export interface FilterTab { value: string; label: string }

/**
 * Tabs that drive one list filter through the URL query string (`?<param>=<value>`); the list underneath already
 * re-reads its filters from the URL. `value: ""` means "param absent". A missing param selects `defaultValue`.
 */
export default function FilterTabs({ label, param, tabs, defaultValue }: { label: string; param: string; tabs: FilterTab[]; defaultValue: string }) {
    const { search } = useLocation();
    const navigate = useNavigate();
    const current = new URLSearchParams(search).get(param) ?? defaultValue;
    const select = (value: string) => {
        const next = new URLSearchParams(search);
        // An explicit value is always written (even the default) so the list's own restore/default logic can't override the tab.
        if (value === "") next.delete(param); else next.set(param, value);
        next.delete("page");
        navigate({ search: next.toString() }, { replace: true }); // same as the list's own filters: not history entries
    };
    return (
        <Tabs value={current} onValueChange={select} className="mb-3">
            <TabsList aria-label={label}>{tabs.map((t) => <TabsTrigger key={t.value} value={t.value} aria-controls={undefined}>{t.label}</TabsTrigger>)}</TabsList>
        </Tabs>
    );
}
