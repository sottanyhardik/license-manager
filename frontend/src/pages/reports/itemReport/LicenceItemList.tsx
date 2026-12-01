import { memo } from "react";
import { ArrowDown, ArrowUp, ArrowUpDown } from "lucide-react";
import ItemNameCell from "./ItemNameCell";
import type { ItemNameUpdates } from "./itemNameUpdates";
import { Button } from "@/components/ui/button";
import { openAuthedFile } from "@/utils/documentDownload";
import { formatDate } from "@/utils/dateFormatter";
import { columns, frozenColumnCount, isNumericColumn, itemMetrics, licenceTotalRow, type LicenceItemTotals } from "./licenceItemTableData";
import "./LicenceItemList.css";

export type LicenceItemRow = {
    id: number;
    license_id: number;
    license_number: string;
    license_date: string | null;
    license_expiry_date: string | null;
    ledger_date: string | null;
    exporter_name: string | null;
    serial_number: number | null;
    hs_code: string | null;
    product_description: string | null;
    total_cif?: number;
    balance_cif?: number;
    quantity?: number;
    debited_quantity?: number;
    debited_cif?: number;
    available_quantity?: number;
    unit_price?: number;
    planned_cif?: number;
    item_names: { id: number; name: string }[];
};

export type LicenceSortField = "license_number" | "license_expiry_date";
export type LicenceSort = { field: LicenceSortField; direction: "ascending" | "descending" };

const frozenWidths = ["--sr-width", "--dfia-width", "--expiry-width", "--total-width", "--balance-width"];

const numeric = new Intl.NumberFormat("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const formatNumber = (value?: number) => value == null ? "—" : numeric.format(value);
const formatExpiry = (value: string | null) => formatDate(value).replace(/^(\d{2})-(\d{2})-\d{2}(\d{2})$/, "$1/$2/$3") || "—";

const cell = "border-b border-r border-border/60 last:border-r-0";
const licenceCell = `${cell} bg-muted/30 align-top!`;

function LicenceItemList({ groups, startSrNo, editable, updates, requestedAt, sort, onSort, totals }: {
    groups: LicenceItemRow[][];
    startSrNo: number;
    editable: boolean;
    updates: ItemNameUpdates;
    requestedAt: number;
    totals?: LicenceItemTotals;
    sort: LicenceSort | null;
    onSort: (field: LicenceSortField) => void;
}) {
    let index = startSrNo;
    return (
        <div className="licence-item-table-container min-w-0 overflow-hidden rounded-lg border border-border/70 bg-card shadow-sm">
            <div role="region" aria-label="Scrollable licence item list" tabIndex={0}
                 className="licence-item-scroll app-data-table max-h-[65vh] overflow-auto focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring">
                <table aria-label="Licence import items" className="licence-item-table table table-hover mb-0 table-fixed border-separate border-spacing-0 text-sm">
                    <colgroup>{columns.map(([name, width], i) => <col key={name} style={{ width: i < frozenColumnCount ? `var(${frozenWidths[i]})` : name === "ITEM NAME" ? "var(--item-name-width)" : width }} />)}</colgroup>
                    <thead className="sticky top-0 z-20 bg-muted">
                        <tr>{columns.map(([name, , field], i) => {
                            const direction = sort?.field === field ? sort?.direction : undefined;
                            const SortIcon = direction === "ascending" ? ArrowUp : direction === "descending" ? ArrowDown : ArrowUpDown;
                            return (
                                <th key={name} scope="col" aria-sort={direction} data-frozen={i < frozenColumnCount ? i : undefined}
                                    className={`${cell} whitespace-nowrap text-xs font-semibold ${isNumericColumn(i) ? "text-right" : "text-left"}`}>
                                    {field ? (
                                        <button type="button" onClick={() => onSort(field)}
                                                className="inline-flex cursor-pointer items-center gap-1 rounded hover:text-primary focus-visible:outline-2 focus-visible:outline-ring">
                                            {name}<SortIcon className="size-3 shrink-0" aria-hidden="true" />
                                        </button>
                                    ) : name}
                                </th>
                            );
                        })}</tr>
                    </thead>
                    {groups.map((group) => {
                        const first = group[0];
                        return (
                            <tbody key={first.license_id} className="[&_tr:last-child>td]:border-b-2! [&_[rowspan]]:border-b-2!">
                                {group.map((row, rowIndex) => (
                                    <tr key={row.id} className="even:bg-muted/15 focus-within:bg-muted/50">
                                        <td data-frozen={0} className={`${cell} text-right tabular-nums`}>{++index}</td>
                                        {rowIndex === 0 && (
                                            <>
                                                <th scope="rowgroup" data-frozen={1} rowSpan={group.length} className={`${licenceCell} px-3 py-2 text-left font-medium`}>
                                                    <span className="block break-words tabular-nums">{first.license_number}</span>
                                                    <Button variant="outline" size="sm" className="mt-1 h-6 px-2 text-xs"
                                                            onClick={() => openAuthedFile(`licenses/${first.license_id}/merged-documents/`)}>
                                                        Docs
                                                    </Button>
                                                </th>
                                                <td data-frozen={2} rowSpan={group.length} className={licenceCell}>{formatExpiry(first.license_expiry_date)}</td>
                                                <td data-frozen={3} rowSpan={group.length} className={`${licenceCell} text-right tabular-nums`}>{formatNumber(first.total_cif)}</td>
                                                <td data-frozen={4} rowSpan={group.length} className={`${licenceCell} text-right tabular-nums`}>{formatNumber(first.balance_cif)}</td>
                                            </>
                                        )}
                                        <td className={`${cell} break-words tabular-nums`}>{row.hs_code || "—"}</td>
                                        <td className={`${cell} whitespace-normal break-words`}>{row.product_description || "—"}</td>
                                        <td data-item-name className={cell}>
                                            <ItemNameCell row={row} updates={updates}
                                                          editable={editable} requestedAt={requestedAt} />
                                        </td>
                                        {itemMetrics.map(([, field]) => (
                                            <td key={field} className={`${cell} text-right tabular-nums`}>{formatNumber(row[field])}</td>
                                        ))}
                                    </tr>
                                ))}
                            </tbody>
                        );
                    })}
                    {totals && (
                        <tfoot aria-label="Filtered report totals">
                            <tr>
                                {licenceTotalRow(totals).map((value, i) => {
                                    const props = {
                                        "data-frozen": i < frozenColumnCount ? i : undefined,
                                        className: `${cell} border-t-2! border-t-border! font-bold ${isNumericColumn(i) ? "text-right tabular-nums" : ""}`,
                                    };
                                    return i === 0 ? <th key={i} scope="row" {...props}>{value}</th> : (
                                        <td key={i} {...props}>{typeof value === "number" ? formatNumber(value) : value}</td>
                                    );
                                })}
                            </tr>
                        </tfoot>
                    )}
                </table>
            </div>
        </div>
    );
}

export default memo(LicenceItemList);
