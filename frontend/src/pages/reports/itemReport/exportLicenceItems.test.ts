import ExcelJS from "exceljs";
import { expect, it, vi } from "vitest";
import { downloadLicenceItems } from "./exportLicenceItems";
import { createItemNameUpdates } from "./itemNameUpdates";
import { licenceItemTotals } from "./licenceItemTableData";
import type { LicenceItemRow } from "./LicenceItemList";

it("writes Excel dates and numeric precision while retaining leading zero identifiers", async () => {
    const rows: LicenceItemRow[][] = [[{
        id: 1, license_id: 1, license_number: "03110001", serial_number: 1, license_expiry_date: "2027-01-02",
        license_date: null, ledger_date: null, exporter_name: null, total_cif: 123456.78, hs_code: "00123456", product_description: "Example", item_names: [],
        quantity: 10.125, unit_price: 99.1234,
    }]];
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    let workbookFile: Blob | undefined;
    vi.stubGlobal("URL", Object.assign(class extends URL {}, {
        createObjectURL: (blob: Blob) => { workbookFile = blob; return "blob:workbook"; },
        revokeObjectURL: vi.fn(),
    }));
    try {
        await downloadLicenceItems(rows, licenceItemTotals(rows), createItemNameUpdates(), 0, "items.xlsx");
        expect(click).toHaveBeenCalledTimes(1);
        const bytes = await new Promise<ArrayBuffer>((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () => resolve(reader.result as ArrayBuffer);
            reader.onerror = () => reject(reader.error);
            reader.readAsArrayBuffer(workbookFile!);
        });
        const workbook = new ExcelJS.Workbook();
        await workbook.xlsx.load(bytes);
        const worksheet = workbook.worksheets[0];
        expect(worksheet.getRow(1).values).toEqual([
            undefined, "SR NO", "DFIA NO", "EXPIRY DT", "TOTAL CIF", "BALANCE CIF", "HSN CODE",
            "DESCRIPTION", "TOTAL QTY", "DEBITED QTY", "DEBITED CIF", "BALANCE QTY",
            "UNIT PRICE", "PLANNED CIF",
        ]);
        expect(worksheet.getCell("B2").value).toBe("03110001");
        expect(worksheet.getCell("C2").numFmt).toBe("dd-mm-yyyy");
        expect(worksheet.getCell("D2").value).toBe(123456.78);
        expect(worksheet.getCell("D2").numFmt).toBe('0","00","000.00');
        expect(worksheet.getCell("F2").value).toBe("00123456");
        expect(worksheet.getCell("H2").value).toBe(10.125);
        expect(worksheet.getCell("H2").numFmt).toBe("00.000");
        expect(worksheet.getCell("L2").value).toBe(99.1234);
        expect(worksheet.getCell("L2").numFmt).toBe("00.0000");
    } finally {
        click.mockRestore();
        vi.unstubAllGlobals();
    }
});
