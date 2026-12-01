import {useState} from "react";
import {formatIndianNumber} from "../../utils/numberFormatter";

type Transaction = {
    kind: "BOE" | "ALLOTMENT";
    row_id: number;
    record_id?: number | null;
    reference: string;
    transaction_description: string;
    qty: string;
    cif: string;
    exception?: string;
    outstanding_qty?: string;
};

type Child = {
    item_name_id: number;
    child_membership_id?: number;
    plan_ids?: number[];
    planning_review?: boolean;
    name: string;
    is_active: boolean;
    planned_qty: string;
    allotted_qty: string;
    allotted_cif?: string;
    boe_qty: string;
    boe_cif: string;
    remaining_planned_qty: string;
    unplanned_debit: boolean;
    transactions: Transaction[];
};

type ItemGroup = {
    import_item_id: number;
    serial_number: number;
    parent_name: string;
    norm?: string;
    hsn?: string;
    mapping_status?: string;
    reconciliation_status?: string;
    unit: string;
    entitlement_qty: string;
    entitlement_cif: string;
    child_planned_qty: string;
    legacy_planned_qty: string;
    boe_qty: string;
    boe_cif: string;
    allotted_qty: string;
    allotted_cif: string;
    remaining_qty: string;
    available_item_cif: string | null;
    unallocated_qty: string;
    children: Child[];
    unattributed_transactions: Transaction[];
};

type Licence = {
    license_id: number;
    license_number: string;
    item_name_groups?: ItemGroup[];
    item_group_parent_exceptions?: Transaction[];
};

const qty = (value: string) => formatIndianNumber(Number(value), 3);
const cif = (value: string) => formatIndianNumber(Number(value), 2);
const planningStatus = (child: Child) => child.planning_review ? "Review" : child.unplanned_debit
    ? "Unplanned debit" : Number(child.planned_qty) > 0 ? "Planned" : "Unallocated";

function Transactions({rows}: {rows: Transaction[]}) {
    if (!rows.length) return null;
    return <details>
        <summary className="cursor-pointer">{rows.length} transaction{rows.length === 1 ? "" : "s"}</summary>
        <ul className="space-y-1 py-1">
            {rows.map(row => <li key={`${row.kind}-${row.row_id}`}>
                {row.record_id
                    ? <a className="text-primary underline" href={row.kind === "BOE"
                        ? `/bill-of-entries/${row.record_id}` : `/allotments/${row.record_id}/allocate`}>
                        {row.kind === "BOE" ? "BOE" : "Allotment"} {row.reference || `#${row.row_id}`}
                    </a>
                    : `${row.kind === "BOE" ? "BOE" : "Allotment"} ${row.reference || `#${row.row_id}`}`}
                {row.transaction_description && <> · {row.transaction_description}</>}
                {" · "}{qty(row.qty)} · CIF {cif(row.cif)}
                {row.outstanding_qty != null && <> · {qty(row.outstanding_qty)} outstanding</>}
                {row.exception && <> · {row.exception.replace(/_/g, " ")}</>}
            </li>)}
        </ul>
    </details>;
}

export default function ItemPivotGroups({licences, norm}: {licences: Licence[]; norm?: string | null}) {
    const [filters, setFilters] = useState<Record<string, string>>({});
    const candidates = licences.flatMap(licence => (licence.item_name_groups ?? [])
        .filter(group => !norm || !group.norm || group.norm === norm)
        .map(group => ({licence, group})));
    const exceptions = licences.filter(licence => licence.item_group_parent_exceptions?.length
        && (!filters.licence || filters.licence === licence.license_number));
    if (!candidates.length && !exceptions.length) return null;
    const matching = candidates.filter(({licence, group}) =>
        (!filters.licence || filters.licence === licence.license_number)
        && (!filters.parent || filters.parent === group.parent_name)
        && (!filters.child || group.children.some(child => child.name === filters.child))
        && (!filters.mapping || filters.mapping === group.mapping_status)
        && (!filters.reconciliation || filters.reconciliation === group.reconciliation_status)
        && (!filters.planning || group.children.some(child => planningStatus(child) === filters.planning)));
    const selectors = [
        ["licence", "Licence", candidates.map(({licence}) => licence.license_number)],
        ["parent", "Parent", candidates.map(({group}) => group.parent_name)],
        ["child", "Child", candidates.flatMap(({group}) => group.children.map(child => child.name))],
        ["mapping", "Mapping status", candidates.map(({group}) => group.mapping_status || "")],
        ["planning", "Planning status", candidates.flatMap(({group}) => group.children.map(planningStatus))],
        ["reconciliation", "Reconciliation status", candidates.map(({group}) => group.reconciliation_status || "")],
    ] as const;
    return <section className="space-y-3" aria-label="Item Name groups">
        <h3 className="text-base font-semibold">Item Name groups</h3>
        {candidates.length > 0 && <div className="flex flex-wrap gap-3">
            {selectors.map(([key, label, values]) => <label key={key} className="grid gap-1 text-xs">
                {label}
                <select className="rounded border bg-background px-2 py-1 text-sm"
                    value={filters[key] ?? ""} onChange={event => setFilters(previous => ({...previous, [key]: event.target.value}))}>
                    <option value="">All</option>
                    {Array.from(new Set(values.filter(Boolean))).sort().map(value => <option key={value}>{value}</option>)}
                </select>
            </label>)}
        </div>}
        {candidates.length > 0 && <p className="text-xs text-muted-foreground">
            {new Set(matching.map(({licence}) => licence.license_id)).size} associated licences
        </p>}
        {exceptions.map(licence => <div key={licence.license_id} className="rounded-md border p-3 text-sm">
            <h4 className="font-semibold text-destructive">Parent attribution exceptions · {licence.license_number}</h4>
            <Transactions rows={licence.item_group_parent_exceptions ?? []} />
        </div>)}
        {matching.map(({licence, group}) => (
            <details key={group.import_item_id} className="rounded-md border bg-card p-3">
                <summary className="cursor-pointer font-semibold">
                    {group.norm && `${group.norm} · `}{group.parent_name} · {licence.license_number} · Import item {group.serial_number}
                    {" · "}{qty(group.entitlement_qty)} {group.unit} entitlement · {qty(group.child_planned_qty)} planned for children
                </summary>
                <div className="mt-2 text-sm">
                    <a className="text-primary underline" href={`/licenses/${licence.license_id}/overview`}>Open licence</a>
                    {" · "}<a className="text-primary underline" href={`/licenses/${licence.license_id}/overview?tab=planning`}>Planning</a>
                    {" · "}<a className="text-primary underline" href={`/licenses/${licence.license_id}/overview?tab=items`}>Import mapping</a>
                    {group.hsn && ` · HSN ${group.hsn}`}
                </div>
                <dl className="my-3 grid grid-cols-2 gap-3 text-sm md:grid-cols-4">
                    <div><dt>Entitlement CIF</dt><dd>{cif(group.entitlement_cif)}</dd></div>
                    <div><dt>BOE debit</dt><dd>{qty(group.boe_qty)} / CIF {cif(group.boe_cif)}</dd></div>
                    <div><dt>Allotment commitments</dt><dd>{qty(group.allotted_qty)} / CIF {cif(group.allotted_cif)}</dd></div>
                    <div><dt>Remaining entitlement</dt><dd>{qty(group.remaining_qty)} {group.unit}</dd></div>
                    {group.available_item_cif != null && <div><dt>Available item CIF</dt><dd>{cif(group.available_item_cif)}</dd></div>}
                    <div><dt>Unallocated entitlement</dt><dd>{qty(group.unallocated_qty)} {group.unit}</dd></div>
                    {Number(group.legacy_planned_qty) !== 0 && <div><dt>Existing plans without a child</dt><dd>{qty(group.legacy_planned_qty)}</dd></div>}
                </dl>
                <div className="overflow-x-auto">
                    <table className="w-full text-left text-sm">
                        <thead className="border-b">
                            <tr>{["Child product", "Planned", "Allotted", "BOE debit", "BOE CIF", "Remaining planned", "Transactions"].map(label =>
                                <th key={label} scope="col" className="p-2">{label}</th>
                            )}</tr>
                        </thead>
                        <tbody>{group.children.filter(child => (!filters.child || filters.child === child.name)
                            && (!filters.planning || filters.planning === planningStatus(child)))
                        .map(child => <tr key={child.child_membership_id ?? child.item_name_id} className="border-b last:border-b-0">
                            <th scope="row" className="p-2 font-medium">
                                {child.name}{!child.is_active && <span className="ml-2 text-muted-foreground">Inactive</span>}
                                {child.planning_review && <span className="ml-2 text-destructive">Planning review</span>}
                                {child.unplanned_debit && <span className="ml-2 text-destructive">Unplanned debit</span>}
                            </th>
                            <td className="p-2">{qty(child.planned_qty)}</td>
                            <td className="p-2">{qty(child.allotted_qty)}{child.allotted_cif != null && ` / CIF ${cif(child.allotted_cif)}`}</td>
                            <td className="p-2">{qty(child.boe_qty)}</td>
                            <td className="p-2">{cif(child.boe_cif)}</td>
                            <td className="p-2">{qty(child.remaining_planned_qty)}</td>
                            <td className="p-2"><Transactions rows={child.transactions} /></td>
                        </tr>)}</tbody>
                    </table>
                </div>
                {group.unattributed_transactions.length > 0 && <div className="mt-3 text-sm">
                    <h4 className="font-semibold text-destructive">Child attribution exceptions</h4>
                    <Transactions rows={group.unattributed_transactions} />
                </div>}
            </details>
        ))}
    </section>;
}
