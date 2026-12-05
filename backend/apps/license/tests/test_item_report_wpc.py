from datetime import date
from decimal import Decimal
from io import BytesIO

from openpyxl import load_workbook

from apps.license.services.exporters.item_report_wpc import export_wpc_report, prepare_wpc_report


def test_wpc_presentation_handles_missing_quantity_and_keeps_excel_identifiers_as_text():
    base = {
        "license_id": 1, "license_number": "0311051277", "license_expiry_date": "2027-02-06",
        "license_planned_cif": "3373616.12", "balance_cif": "-259174.03", "hs_code": "00123456",
        "product_description": "=TEXT\x01", "available_quantity": "12.345", "planned_cif": "61460.49",
    }
    rows = [
        {**base, "planned_quantity": qty}
        for qty in ("18840.35", None, "0", "invalid", "NaN")
    ]
    report = {"items": rows}
    prepare_wpc_report(report)
    assert Decimal(rows[0]["planned_unit_price"]).quantize(Decimal("0.01")) == Decimal("3.26")
    assert all(row["planned_unit_price"] is None for row in rows[1:])
    assert report["wpc_totals"]["balance_cif"] == "-259174.03"

    sheet = load_workbook(BytesIO(export_wpc_report(report).content)).active
    assert sheet["B3"].value == "0311051277"
    assert sheet["F3"].value == "00123456"
    assert sheet["G3"].value == "=TEXT"
    assert sheet["G3"].data_type == "s"
    assert sheet["C3"].number_format == "DD-MM-YYYY"
    assert sheet["D3"].number_format == '00","00","000.00'
    assert sheet["E3"].number_format == '0","00","000.00'
    assert sheet["E3"].value == -259174.03
    assert sheet["H3"].number_format == "0.000"
    assert sheet["H3"].value == 12.345
    assert sheet["L8"].value is None


def test_wpc_excel_uses_authoritative_report_columns_and_cell_types():
    report = {
        "items": [{
            "license_id": 1,
            "license_number": "0311051277",
            "license_expiry_date": "2027-02-06",
            "license_planned_cif": "3373616.12",
            "total_cif": "3373616.12",
            "balance_cif": "259174.03",
            "hs_code": "00123456",
            "product_description": "WPC 80",
            "quantity": "1000.000",
            "debited_quantity": "123.456",
            "debited_cif": "7890.12",
            "available_quantity": "876.544",
            "unit_price": "3.3736",
            "planned_quantity": "18840.35",
            "planned_cif": "61460.49",
        }]
    }
    prepare_wpc_report(report)

    workbook = load_workbook(BytesIO(export_wpc_report(report).content))
    sheet = workbook.active

    assert [cell.value for cell in sheet[2]] == [
        "SR NO", "DFIA NO", "EXPIRY DT", "TOTAL CIF", "BALANCE CIF", "HSN CODE",
        "DESCRIPTION", "TOTAL QTY", "DEBITED QTY", "DEBITED CIF", "BALANCE QTY",
        "UNIT PRICE", "PLANNED CIF",
    ]
    assert sheet["C3"].value.date() == date(2027, 2, 6)
    assert sheet["C3"].data_type == "d"
    assert sheet["C3"].number_format == "DD-MM-YYYY"
    assert sheet["F3"].value == "00123456"
    assert sheet["F3"].data_type == "s"
    for coordinate, expected in {
        "D3": 3373616.12,
        "E3": 259174.03,
        "H3": 1000.0,
        "I3": 123.456,
        "J3": 7890.12,
        "K3": 876.544,
        "L3": 3.3736,
        "M3": 61460.49,
    }.items():
        assert sheet[coordinate].data_type == "n"
        assert sheet[coordinate].value == expected
