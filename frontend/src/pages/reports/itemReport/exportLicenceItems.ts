import { columns, frozenColumnCount, isNumericColumn, itemMetrics, licenceTotalRow, type LicenceItemTotals } from "./licenceItemTableData";
import type { LicenceItemRow } from "./LicenceItemList";
import type { ItemNameUpdates } from "./itemNameUpdates";

const numberFormats = [2, 3, 4].map(precision => new Intl.NumberFormat("en-IN", {
    minimumFractionDigits: precision,
    maximumFractionDigits: precision,
}));

function excelNumberFormat(value: number, precision: number) {
    // Excel can fall back to the reader's locale for grouping. Encode the
    // grouping marks as literals while retaining a numeric cell value.
    return numberFormats[precision - 2].formatToParts(Math.abs(value)).map(({ type, value: part }) => (
        type === "integer" || type === "fraction" ? "0".repeat(part.length) : type === "group" ? '","' : "."
    )).join("");
}

export async function downloadLicenceItems(
    groups: LicenceItemRow[][],
    totals: LicenceItemTotals,
    updates: ItemNameUpdates,
    requestedAt: number,
    filename: string,
) {
    // Capture names before loading the workbook library so every row reflects
    // the snapshot displayed when the user clicked Export.
    let index = 0;
    const rows = groups.map((group) => group.map((row) => [
        ++index,
        row.license_number,
        row.license_expiry_date ? new Date(`${row.license_expiry_date}T00:00:00Z`) : null,
        row.total_cif ?? null,
        row.balance_cif ?? null,
        row.hs_code || null,
        row.product_description || null,
        (updates.get(row.id, requestedAt) ?? row.item_names).map(({ name }) => name).join("\n"),
        ...itemMetrics.map(([, field]) => row[field] ?? null),
    ]));
    const { default: ExcelJS } = await import("exceljs");
    const workbook = new ExcelJS.Workbook();
    const sheet = workbook.addWorksheet("Item Report", { views: [{ state: "frozen", xSplit: frozenColumnCount, ySplit: 1 }] });
    sheet.columns = columns.map(([header, width]) => ({ header, width: Math.max(10, Math.round(width / 7)) }));
    sheet.getRow(1).height = 24;

    const border = { style: "thin", color: { argb: "FFD4DCE4" } } as const;
    const styleRow = (rowNumber: number, kind: "header" | "body" | "total") => {
        const row = sheet.getRow(rowNumber);
        for (let index = 0; index < columns.length; index++) {
            const cell = row.getCell(index + 1);
            cell.alignment = {
                horizontal: isNumericColumn(index) ? "right" : "left",
                vertical: "top",
                wrapText: index === 6 || index === 7,
            };
            cell.border = { bottom: border, right: border };
            if (kind !== "body") {
                cell.font = { bold: true };
                cell.fill = { type: "pattern", pattern: "solid", fgColor: { argb: "FFEAF0F6" } };
            }
            if (kind === "total") cell.border = { ...cell.border, top: { ...border, style: "medium" } };
            if (kind === "header") continue;
            if (index === 2) cell.numFmt = "dd-mm-yyyy";
            if (index !== 0 && isNumericColumn(index) && typeof cell.value === "number") {
                const scale = itemMetrics[index - 8]?.[2];
                const precision = index < 8 ? 2 : scale === null ? 4 : scale === 1000 ? 3 : 2;
                cell.numFmt = excelNumberFormat(cell.value, precision);
            }
        }
    };

    styleRow(1, "header");
    for (const group of rows) {
        const first = sheet.rowCount + 1;
        group.forEach((values, i) => {
            const row = sheet.addRow(i === 0 ? values : values.map((value, index) => index >= 1 && index < frozenColumnCount ? null : value));
            styleRow(row.number, "body");
        });
        if (group.length > 1) {
            for (let col = 2; col <= frozenColumnCount; col++) sheet.mergeCells(first, col, sheet.rowCount, col);
        }
    }
    sheet.autoFilter = { from: { row: 1, column: 1 }, to: { row: sheet.rowCount, column: columns.length } };
    styleRow(sheet.addRow(licenceTotalRow(totals)).number, "total");

    const bytes = await workbook.xlsx.writeBuffer();
    const blob = new Blob([new Uint8Array(bytes)], { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 0);
}
