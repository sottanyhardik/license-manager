import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { useDebouncedFilter } from "./useBoeWorkspace";
import { RECON_STATUSES, type WorkspaceParams } from "./types";

type Update = (patch: Partial<Record<keyof WorkspaceParams, string | number | null>>) => void;

function TextFilter({ label, field, value, update, type = "text", debounce = true }: {
    label: string; field: keyof WorkspaceParams; value: string; update: Update; type?: string; debounce?: boolean;
}) {
    const [local, setLocal] = useDebouncedFilter(value, (v) => update({ [field]: v }));
    return (
        <label className="flex flex-col gap-1 text-xs text-muted-foreground">
            {label}
            <Input
                type={type}
                className="h-8 text-sm"
                value={debounce ? local : value}
                onChange={(e) => (debounce ? setLocal(e.target.value) : update({ [field]: e.target.value }))}
            />
        </label>
    );
}

export default function Filters({ params, update }: { params: WorkspaceParams; update: Update }) {
    const selected = params.reconciliation_status ? params.reconciliation_status.split(",") : [];
    const toggle = (s: string) => {
        const next = selected.includes(s) ? selected.filter((x) => x !== s) : [...selected, s];
        update({ reconciliation_status: next.join(",") });
    };
    const clear = () => update({
        search: "", bill_of_entry_number: "", invoice_no: "", license_number: "",
        date_from: "", date_to: "", reconciliation_status: "",
    });
    return (
        <form role="search" aria-label="BOE filters" className="flex flex-wrap items-end gap-2" onSubmit={(e) => e.preventDefault()}>
            <TextFilter label="Search (BOE, invoice, company, licence)" field="search" value={params.search} update={update} />
            <TextFilter label="BOE no" field="bill_of_entry_number" value={params.bill_of_entry_number} update={update} />
            <TextFilter label="Invoice no" field="invoice_no" value={params.invoice_no} update={update} />
            <TextFilter label="Licence no" field="license_number" value={params.license_number} update={update} />
            <TextFilter label="Date from" field="date_from" value={params.date_from} update={update} type="date" debounce={false} />
            <TextFilter label="Date to" field="date_to" value={params.date_to} update={update} type="date" debounce={false} />
            <fieldset className="flex flex-wrap items-center gap-2 text-xs">
                <legend className="text-muted-foreground mb-1">Reconciliation status</legend>
                {RECON_STATUSES.map((s) => (
                    <label key={s} className="flex items-center gap-1">
                        <input type="checkbox" checked={selected.includes(s)} onChange={() => toggle(s)} />
                        {s}
                    </label>
                ))}
            </fieldset>
            <Button type="button" variant="ghost" size="sm" onClick={clear}>Clear filters</Button>
        </form>
    );
}
