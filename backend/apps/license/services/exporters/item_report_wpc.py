"""Shared presentation data and Excel layout for the WPC Item Report."""
from datetime import date
from decimal import Decimal, InvalidOperation
from io import BytesIO

from django.http import HttpResponse
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill

from apps.core.exporters.excel.cell_formats import DATE_FORMAT, indian_number_format

HEADERS = (
    "SR NO", "DFIA NO", "EXPIRY DT", "TOTAL CIF", "BALANCE CIF", "HSN CODE",
    "DESCRIPTION", "TOTAL QTY", "DEBITED QTY", "DEBITED CIF", "BALANCE QTY",
    "UNIT PRICE", "PLANNED CIF",
)
LICENSE_FIELDS = ("license_planned_cif", "total_cif", "balance_cif")
ITEM_FIELDS = ("quantity", "debited_quantity", "debited_cif", "available_quantity", "planned_cif")


def _decimal(value):
    try:
        amount = Decimal(str(value))
    except InvalidOperation:
        return None
    return amount if amount.is_finite() else None


def prepare_wpc_report(report):
    """Use the filtered import rows, counting licence fields once per licence."""
    totals = dict.fromkeys((*LICENSE_FIELDS, *ITEM_FIELDS), Decimal(0))
    seen_licenses = set()
    for item in report["items"]:
        qty = _decimal(item.get("planned_quantity"))
        cif = _decimal(item.get("planned_cif"))
        item["planned_unit_price"] = str(cif / qty) if qty and cif is not None else None
        item.setdefault("total_cif", item.get("license_planned_cif"))
        item.setdefault("quantity", item.get("available_quantity"))
        item.setdefault("debited_quantity", "0")
        item.setdefault("debited_cif", "0")
        unit_price = _decimal(item.get("unit_price"))
        if item.get("planned_unit_price") is not None and (unit_price is None or unit_price == 0):
            item["unit_price"] = item["planned_unit_price"]
        else:
            item.setdefault("unit_price", item.get("planned_unit_price"))
        item.setdefault("license_planned_cif", item.get("total_cif"))
        fields = ITEM_FIELDS if item["license_id"] in seen_licenses else (*LICENSE_FIELDS, *ITEM_FIELDS)
        for field in fields:
            totals[field] += _decimal(item[field]) or Decimal(0)
        totals["planned_quantity"] = totals.get("planned_quantity", Decimal(0)) + (_decimal(item.get("planned_quantity")) or Decimal(0))
        seen_licenses.add(item["license_id"])
    report["wpc_totals"] = {field: str(value) for field, value in totals.items()}


def _write_row(sheet, row, values):
    for column, value in enumerate(values, 1):
        cell = sheet.cell(row, column)
        if isinstance(value, str):
            cell.value = ILLEGAL_CHARACTERS_RE.sub("", value)
            cell.data_type = "s"
            continue
        cell.value = value
        if isinstance(value, Decimal):
            cell.number_format = indian_number_format(value, {8: 3, 9: 3, 10: 4}.get(column, 2))
        elif isinstance(value, date):
            cell.number_format = DATE_FORMAT


def export_wpc_report(report):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Item Report"
    sheet.merge_cells("A1:M1")
    sheet["A1"] = "WPC"
    sheet.append(HEADERS)

    groups = {}
    for item in report["items"]:
        groups.setdefault(item["license_id"], []).append(item)

    row = 3
    for group in groups.values():
        for index, item in enumerate(group):
            expiry = item["license_expiry_date"]
            _write_row(sheet, row, (
                row - 2,
                item["license_number"] if index == 0 else None,
                date.fromisoformat(expiry) if expiry and index == 0 else None,
                _decimal(item["total_cif"]) if index == 0 else None,
                _decimal(item["balance_cif"]) if index == 0 else None,
                item["hs_code"], item["product_description"],
                _decimal(item["quantity"]), _decimal(item["debited_quantity"]),
                _decimal(item["debited_cif"]), _decimal(item["available_quantity"]),
                _decimal(item["unit_price"]) if item["unit_price"] is not None else "—",
                _decimal(item["planned_cif"]),
            ))
            sheet.cell(row, 7).alignment = Alignment(wrap_text=True, vertical="top")
            row += 1
        if len(group) > 1:
            for column in range(2, 6):
                sheet.merge_cells(start_row=row - len(group), end_row=row - 1,
                                  start_column=column, end_column=column)

    totals = report["wpc_totals"]
    _write_row(sheet, row, (
        None, None, None, *(_decimal(totals[field]) for field in ("total_cif", "balance_cif")),
        None, None, _decimal(totals["quantity"]), _decimal(totals["debited_quantity"]),
        _decimal(totals["debited_cif"]), _decimal(totals["available_quantity"]),
        None, _decimal(totals["planned_cif"]),
    ))
    for styled_row in (1, 2, row):
        for cell in sheet[styled_row]:
            cell.font = Font(bold=True, color="172B4D")
            cell.fill = PatternFill("solid", fgColor="E4ECF7")
    sheet["A1"].alignment = Alignment(horizontal="center")
    for column, width in zip("ABCDEFGHIJKLM", (9, 17, 13, 19, 19, 15, 48, 19, 19, 19, 19, 16, 19), strict=True):
        sheet.column_dimensions[column].width = width
    sheet.freeze_panes = "A3"
    if groups:
        sheet.auto_filter.ref = f"A2:M{row - 1}"

    stream = BytesIO()
    workbook.save(stream)
    response = HttpResponse(stream.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = "attachment; filename=item_report.xlsx"
    return response
