"""
Tests for the Item Report (backend/apps/license/views/item_report.py).

Regression coverage for the 962f17af revert: the report must be rooted on
LicenseImportItemsModel (every import item, plan or no plan), and the
`item_names` filter must match the import item's own M2M tag — not a
LicenseItemPlan row.
"""
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

import pytest

from apps.core.models import CompanyModel, HSCodeModel, ItemNameModel, NotificationNumber
from apps.license.models import LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel, LicenseItemPlan


User = get_user_model()

REPORT_URL = "/api/reports/item-report/"
AVAILABLE_ITEMS_URL = "/api/item-report/available-items/"


@pytest.fixture
def report_viewer_client(db):
    user = User.objects.create_user(
        username="item-report-viewer",
        email="item-report-viewer@example.com",
        password="RoleP@ssw0rd123",
    )
    group, _ = Group.objects.get_or_create(name="REPORT_VIEWER")
    user.groups.add(group)
    token = RefreshToken.for_user(user)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token.access_token}")
    return client


@pytest.fixture
def item_report_masters(db):
    return {
        "parle": CompanyModel.objects.create(iec="3111111111", name="Item Report Parle"),
        "other": CompanyModel.objects.create(iec="3222222222", name="Item Report Other"),
        "hs_code": HSCodeModel.objects.create(hs_code="19053100", product_description="Biscuits"),
        "wheat": ItemNameModel.objects.create(name="Wheat Flour - Item Report"),
        "milk": ItemNameModel.objects.create(name="Milk Powder - Item Report"),
    }


def _make_license(number, exporter, *, expiry_days=30):
    return LicenseDetailsModel.objects.create(
        license_number=number,
        license_date=date.today() - timedelta(days=60),
        license_expiry_date=date.today() + timedelta(days=expiry_days),
        exporter=exporter,
    )


def _make_import_item(
    license_obj,
    hs_code,
    *,
    serial=1,
    available_value=Decimal("500.00"),
    available_quantity=Decimal("50.000"),
    condition_type="",
    item_names=None,
    quantity=Decimal("100.000"),
    cif_fc=Decimal("0.00"),
):
    item = LicenseImportItemsModel.objects.create(
        license=license_obj,
        serial_number=serial,
        description=f"Import item {serial}",
        hs_code=hs_code,
        quantity=quantity,
        available_quantity=available_quantity,
        available_value=available_value,
        condition_type=condition_type,
        cif_fc=cif_fc,
    )
    if item_names:
        item.items.set(item_names)
    return item


@pytest.mark.django_db
def test_item_report_includes_import_item_with_no_plan_and_filters_by_own_tag(
    report_viewer_client, item_report_masters
):
    license_obj = _make_license("ITEM-REPORT-001", item_report_masters["parle"])
    item = _make_import_item(
        license_obj,
        item_report_masters["hs_code"],
        item_names=[item_report_masters["wheat"]],
    )
    # Deliberately no LicenseItemPlan row for this item.

    response = report_viewer_client.get(REPORT_URL, {"min_balance": 0})
    assert response.status_code == 200
    rows = {row["id"]: row for row in response.json()["items"]}

    assert item.id in rows, "import item with no plan must still appear in the report"
    row = rows[item.id]
    assert row["planned_quantity"] == 0
    assert row["planned_cif"] == 0
    assert row["plan_source"] == ""
    assert row["planned_splits"] == []
    assert row["item_names"] == [
        {"id": item_report_masters["wheat"].id, "name": item_report_masters["wheat"].name}
    ]

    # item_names filter matches the import item's own M2M tag (not a plan).
    matching = report_viewer_client.get(
        REPORT_URL, {"min_balance": 0, "item_names": str(item_report_masters["wheat"].id)}
    )
    assert [r["id"] for r in matching.json()["items"]] == [item.id]

    non_matching = report_viewer_client.get(
        REPORT_URL, {"min_balance": 0, "item_names": str(item_report_masters["milk"].id)}
    )
    assert non_matching.json()["items"] == []


@pytest.mark.django_db
def test_item_report_filters_min_balance_and_company_ids(report_viewer_client, item_report_masters):
    lic_a = _make_license("ITEM-REPORT-A", item_report_masters["parle"])
    lic_b = _make_license("ITEM-REPORT-B", item_report_masters["other"])
    # D-D (owner 2026-11-20): the report shows LIVE item value (licence balance), not the stored cache.
    LicenseExportItemModel.objects.create(license=lic_a, description="exp", cif_fc=Decimal("500"))
    # D-D (owner 2026-11-20): the report shows LIVE item value (licence balance), not the stored cache.
    LicenseExportItemModel.objects.create(license=lic_b, description="exp", cif_fc=Decimal("50"))
    item_a = _make_import_item(lic_a, item_report_masters["hs_code"], serial=1, available_value=Decimal("500.00"))
    item_b = _make_import_item(lic_b, item_report_masters["hs_code"], serial=1, available_value=Decimal("50.00"))

    # Default min_balance=200 excludes item_b (available_value=50).
    response = report_viewer_client.get(REPORT_URL)
    ids = {r["id"] for r in response.json()["items"]}
    assert item_a.id in ids
    assert item_b.id not in ids

    # With min_balance=0 both appear, but company_ids narrows to Parle only.
    response = report_viewer_client.get(
        REPORT_URL, {"min_balance": 0, "company_ids": str(item_report_masters["parle"].id)}
    )
    ids = {r["id"] for r in response.json()["items"]}
    assert ids == {item_a.id}


@pytest.mark.django_db
def test_item_report_balance_cif_is_live_not_stale_stored_value(report_viewer_client, item_report_masters):
    """Regression test: the report's `balance_cif` field must be computed
    LIVE via `LicenseBalanceCalculator.calculate_financial_balance_for_
    licenses` (the same batched calculator `item_pivot_report.py` uses),
    never read from the denormalized `LicenseBalance.balance_cif` column —
    that column is only refreshed by a background task/manual "Update
    Balance" trigger and can go stale. `.update()` bypasses the post_save
    recalculation signal, matching how the column can legitimately go
    stale in production (e.g. right after a Balance Engine formula change).
    """
    from apps.license.models import LicenseBalance, LicenseExportItemModel
    from apps.license.services.balance_calculator import LicenseBalanceCalculator

    lic = _make_license("ITEM-REPORT-LIVE-BAL", item_report_masters["parle"])
    LicenseExportItemModel.objects.create(license=lic, cif_fc=Decimal("9000.00"))
    item = _make_import_item(lic, item_report_masters["hs_code"], available_value=Decimal("500.00"))

    live_balance = LicenseBalanceCalculator.calculate_financial_balance(lic)
    assert live_balance == Decimal("9000.00")

    # Desync the stored column from the live figure without triggering the
    # recalculation signal, simulating a stale cache.
    LicenseBalance.objects.filter(license=lic).update(balance_cif=Decimal("1.00"))
    lic.refresh_from_db()
    assert lic.balance_cif != live_balance, "fixture setup must actually desync stored vs. live to prove the fix"

    response = report_viewer_client.get(REPORT_URL, {"min_balance": 0})
    assert response.status_code == 200
    rows = {row["id"]: row for row in response.json()["items"]}

    assert rows[item.id]["balance_cif"] == float(live_balance)
    assert rows[item.id]["balance_cif"] != float(Decimal("1.00"))


@pytest.mark.django_db
def test_item_report_available_quantity_uses_live_net_trade_balance(
    report_viewer_client, item_report_masters, monkeypatch,
):
    """The report uses the live operational map, never the stored column."""
    licence = _make_license("ITEM-REPORT-ACTUAL-AVAILABLE", item_report_masters["parle"])
    item = _make_import_item(
        licence,
        item_report_masters["hs_code"],
        quantity=Decimal("100.000"),
        # A deliberately stale persisted column must never leak into report output.
        available_quantity=Decimal("0.000"),
    )

    from apps.license.services.balance_calculator import ItemBalanceCalculator
    monkeypatch.setattr(
        ItemBalanceCalculator,
        "calculate_available_quantity_for_items",
        staticmethod(lambda items: {item.id: Decimal("60.000")}),
    )

    response = report_viewer_client.get(REPORT_URL, {"min_balance": 0})
    assert response.status_code == 200
    rows = {row["id"]: row for row in response.json()["items"]}
    assert rows[item.id]["available_quantity"] == 60.0


@pytest.mark.django_db
def test_item_report_filters_is_restricted_combined_with_item_names(report_viewer_client, item_report_masters):
    lic = _make_license("ITEM-REPORT-RESTRICT", item_report_masters["parle"])
    restricted = _make_import_item(
        lic,
        item_report_masters["hs_code"],
        serial=1,
        condition_type="AU",
        item_names=[item_report_masters["wheat"]],
    )
    not_restricted = _make_import_item(
        lic,
        item_report_masters["hs_code"],
        serial=2,
        item_names=[item_report_masters["wheat"]],
    )

    response = report_viewer_client.get(
        REPORT_URL,
        {
            "min_balance": 0,
            "is_restricted": "true",
            "item_names": str(item_report_masters["wheat"].id),
        },
    )
    ids = [r["id"] for r in response.json()["items"]]
    assert ids == [restricted.id]
    assert not_restricted.id not in ids


@pytest.mark.django_db
def test_item_report_filters_by_notification_number_code_not_pk(report_viewer_client, item_report_masters):
    """`notification_numbers` is a comma-separated list of NotificationNumber
    *codes* (e.g. "025/2023") sent by the frontend's Notification dropdown —
    `license.notification_number` is a ForeignKey, so filtering must compare
    against its `code` field, not the FK's own numeric PK. Filtering by PK
    previously raised a 500 (Postgres/Django rejects comparing an integer PK
    column to a string like "025/2023"), so this also guards against that
    regression rather than just checking for a silently-empty result."""
    notif_a = NotificationNumber.objects.create(code="025/2023", label="Deemed Exports")
    notif_b = NotificationNumber.objects.create(code="019/2015", label="Physical Exports")
    lic_a = _make_license("ITEM-REPORT-NOTIF-A", item_report_masters["parle"])
    lic_a.notification_number = notif_a
    lic_a.save(update_fields=["notification_number"])
    lic_b = _make_license("ITEM-REPORT-NOTIF-B", item_report_masters["other"])
    lic_b.notification_number = notif_b
    lic_b.save(update_fields=["notification_number"])
    item_a = _make_import_item(lic_a, item_report_masters["hs_code"], available_value=Decimal("500.00"))
    item_b = _make_import_item(lic_b, item_report_masters["hs_code"], available_value=Decimal("500.00"))

    response = report_viewer_client.get(
        REPORT_URL, {"min_balance": 0, "notification_numbers": notif_a.code}
    )
    assert response.status_code == 200, getattr(response, "data", response.content[:300])
    ids = {r["id"] for r in response.json()["items"]}
    assert ids == {item_a.id}
    assert item_b.id not in ids


@pytest.mark.django_db
def test_item_report_unit_price_from_cif_fc_with_available_balance_fallback(
    report_viewer_client, item_report_masters
):
    """Unit Price = cif_fc / quantity when a usable cif_fc exists; falls back
    to available_balance / actual available quantity only when it doesn't (e.g. an
    older/incomplete record with cif_fc still at its zero default)."""
    lic = _make_license("ITEM-REPORT-UNITPRICE", item_report_masters["parle"])
    # D-D (owner 2026-11-20): the report shows LIVE item value (licence balance), not the stored cache.
    LicenseExportItemModel.objects.create(license=lic, description="exp", cif_fc=Decimal("40"))
    with_cif = _make_import_item(
        lic, item_report_masters["hs_code"], serial=1,
        quantity=Decimal("100.000"), cif_fc=Decimal("250.00"),
        available_value=Decimal("999.00"), available_quantity=Decimal("10.000"),
    )
    without_cif = _make_import_item(
        lic, item_report_masters["hs_code"], serial=2,
        quantity=Decimal("100.000"), cif_fc=Decimal("0.00"),
        available_value=Decimal("40.00"), available_quantity=Decimal("20.000"),
    )

    response = report_viewer_client.get(REPORT_URL, {"min_balance": 0})
    assert response.status_code == 200
    rows = {row["id"]: row for row in response.json()["items"]}

    # 250.00 / 100 = 2.50 — uses cif_fc, ignores available_balance entirely.
    assert rows[with_cif.id]["unit_price"] == pytest.approx(2.5)
    # cif_fc is 0 (unusable) — falls back to 40.00 / 100 = 0.40.  The
    # report's quantity is the customs figure (Total − BOE Debited), not
    # the stale operational available_quantity column.
    assert rows[without_cif.id]["unit_price"] == pytest.approx(0.4)


@pytest.mark.django_db
def test_item_report_sorted_by_license_expiry_date_ascending(report_viewer_client, item_report_masters):
    """Business-report ordering: soonest-expiring license first."""
    lic_soon = _make_license("ITEM-REPORT-EXP-SOON", item_report_masters["parle"], expiry_days=10)
    lic_later = _make_license("ITEM-REPORT-EXP-LATER", item_report_masters["other"], expiry_days=200)
    item_later = _make_import_item(lic_later, item_report_masters["hs_code"], available_value=Decimal("500.00"))
    item_soon = _make_import_item(lic_soon, item_report_masters["hs_code"], available_value=Decimal("500.00"))

    response = report_viewer_client.get(REPORT_URL, {"min_balance": 0})
    assert response.status_code == 200
    ids_in_order = [row["id"] for row in response.json()["items"]]

    assert ids_in_order.index(item_soon.id) < ids_in_order.index(item_later.id)


@pytest.mark.django_db
def test_item_report_available_items_includes_name_with_no_plan(report_viewer_client, item_report_masters):
    lic = _make_license("ITEM-REPORT-AVAIL", item_report_masters["parle"])
    _make_import_item(
        lic,
        item_report_masters["hs_code"],
        available_value=Decimal("500.00"),
        item_names=[item_report_masters["wheat"]],
    )
    # No LicenseItemPlan created anywhere for this item name.

    response = report_viewer_client.get(AVAILABLE_ITEMS_URL)
    assert response.status_code == 200
    names = {row["name"] for row in response.json()}
    assert item_report_masters["wheat"].name in names


@pytest.mark.django_db
def test_item_report_excel_export_renders_planning_split_sub_rows(
    report_viewer_client, item_report_masters
):
    """A manually-planned, multi-split import item must render one indented
    sub-row per split (Planning Item Name / Unit Price / Planned Qty /
    Planned CIF / "Split N" badge) in the Excel export — the same per-split
    breakdown license_balance_excel.py renders, sourced from the same
    plan_map_for_import_items() map (no second query / divergent source)."""
    from io import BytesIO

    from openpyxl import load_workbook

    lic = _make_license("ITEM-REPORT-SPLIT", item_report_masters["parle"])
    item = _make_import_item(
        lic,
        item_report_masters["hs_code"],
        available_value=Decimal("500.00"),
        item_names=[item_report_masters["wheat"]],
    )
    # Two manual plan lines splitting this import item across two planning
    # item names — mirrors how milk gets split into WPC / SWP in production.
    LicenseItemPlan.objects.create(
        license=lic,
        import_item=item,
        item_name=item_report_masters["wheat"],
        planned_quantity=Decimal("20.000"),
        unit_price=Decimal("5.00"),
        planned_cif_fc=Decimal("100.00"),
    )
    LicenseItemPlan.objects.create(
        license=lic,
        import_item=item,
        item_name=item_report_masters["milk"],
        planned_quantity=Decimal("10.000"),
        unit_price=Decimal("7.50"),
        planned_cif_fc=Decimal("75.00"),
    )

    response = report_viewer_client.get(REPORT_URL, {"min_balance": 0, "format": "excel"})
    assert response.status_code == 200, getattr(response, "data", response.content[:300])

    workbook = load_workbook(BytesIO(response.content), data_only=True)
    assert "Item Report" in workbook.sheetnames
    ws = workbook["Item Report"]

    # Row 2 = the import item's own row; rows 3-4 = one sub-row per split.
    item_name_col, price_col, badge_col, qty_col, cif_col = 11, 10, 8, 15, 16
    split_row_1 = [ws.cell(row=3, column=c).value for c in
                    (badge_col, price_col, item_name_col, qty_col, cif_col)]
    split_row_2 = [ws.cell(row=4, column=c).value for c in
                    (badge_col, price_col, item_name_col, qty_col, cif_col)]

    assert split_row_1 == [
        "Split 1", 5.0, f"  └ {item_report_masters['wheat'].name}", 20.0, 100.0,
    ]
    assert split_row_2 == [
        "Split 2", 7.5, f"  └ {item_report_masters['milk'].name}", 10.0, 75.0,
    ]

    # The item's own row (row 2) keeps the aggregated Plan Qty / Plan CIF
    # totals across both splits — the per-split rows are additive detail,
    # not a replacement of the existing summary values.
    assert ws.cell(row=2, column=qty_col).value == pytest.approx(30.0)
    assert ws.cell(row=2, column=cif_col).value == pytest.approx(175.0)


@pytest.mark.django_db
def test_item_report_excel_export_preserves_original_item_rows_and_matches_json(
    report_viewer_client, item_report_masters
):
    """Same-group import items remain separate in Excel, matching JSON rows."""
    from io import BytesIO

    from openpyxl import load_workbook

    lic = _make_license("ITEM-REPORT-MERGE", item_report_masters["parle"])
    item_23 = _make_import_item(
        lic, item_report_masters["hs_code"], serial=23,
        available_value=Decimal("200.00"), available_quantity=Decimal("20.000"),
        quantity=Decimal("20.000"),
    )
    item_23.description = "Refined Cane Sugar"
    item_23.save(update_fields=["description"])
    item_3 = _make_import_item(
        lic, item_report_masters["hs_code"], serial=3,
        available_value=Decimal("300.00"), available_quantity=Decimal("30.000"),
        quantity=Decimal("30.000"),
    )
    item_3.description = "refined cane sugar"
    item_3.save(update_fields=["description"])
    item_13 = _make_import_item(
        lic, item_report_masters["hs_code"], serial=13,
        available_value=Decimal("50.00"), available_quantity=Decimal("5.000"),
        quantity=Decimal("5.000"),
    )
    item_13.description = " REFINED CANE SUGAR "
    item_13.save(update_fields=["description"])

    # Manual plan saved against the group's representative (lowest serial —
    # item_3), the real convention `bulk_upsert`/`PlanningEditor.tsx` use.
    LicenseItemPlan.objects.create(
        license=lic, import_item=item_3, item_name=item_report_masters["wheat"],
        planned_quantity=Decimal("15.000"), unit_price=Decimal("2.00"),
        planned_cif_fc=Decimal("30.00"),
    )

    response = report_viewer_client.get(REPORT_URL, {"min_balance": 0, "format": "excel"})
    assert response.status_code == 200, getattr(response, "data", response.content[:300])

    # JSON and Excel must both preserve every original import row.
    json_response = report_viewer_client.get(REPORT_URL, {"min_balance": 0})
    json_items = json_response.json()["items"]
    assert len(json_items) == 3
    json_by_serial = {row["serial_number"]: row for row in json_items}

    workbook = load_workbook(BytesIO(response.content), data_only=True)
    ws = workbook["Item Report"]

    serial_col, desc_col, avail_qty_col = 7, 10, 12
    qty_col, cif_col = 15, 16
    excel_rows = {
        ws.cell(row=row, column=serial_col).value: row
        for row in range(2, ws.max_row + 1)
        if ws.cell(row=row, column=serial_col).value is not None
    }
    assert set(excel_rows) == {3, 13, 23}
    assert set(json_by_serial) == set(excel_rows)

    expected_by_serial = {
        3: ("refined cane sugar", 30.0, 15.0, 30.0),
        13: (" REFINED CANE SUGAR ", 5.0, 0.0, 0.0),
        23: ("Refined Cane Sugar", 20.0, 0.0, 0.0),
    }
    for serial, (description, available_qty, planned_qty, planned_cif) in expected_by_serial.items():
        row = excel_rows[serial]
        json_item = json_by_serial[serial]
        assert ws.cell(row=row, column=desc_col).value == description
        assert ws.cell(row=row, column=avail_qty_col).value == pytest.approx(available_qty)
        assert ws.cell(row=row, column=qty_col).value == pytest.approx(planned_qty)
        assert ws.cell(row=row, column=cif_col).value == pytest.approx(planned_cif)
        assert ws.cell(row=row, column=avail_qty_col).value == pytest.approx(json_item["available_quantity"])
        assert ws.cell(row=row, column=qty_col).value == pytest.approx(json_item["planned_quantity"])
        assert ws.cell(row=row, column=cif_col).value == pytest.approx(json_item["planned_cif"])

    # The plan attached to the representative remains its own split detail.
    split_row = [ws.cell(row=3, column=c).value for c in
                 (8, 10, 11, qty_col, cif_col)]
    assert split_row == [
        "Split 1", 2.0, f"  └ {item_report_masters['wheat'].name}", 15.0, 30.0,
    ]

    # Licence-level cells still span every item and its split-detail rows.
    assert "B2:B5" in {str(cell_range) for cell_range in ws.merged_cells.ranges}


@pytest.mark.django_db
def test_item_report_excel_export_single_sheet_with_totals_row(report_viewer_client, item_report_masters):
    """Restricted and non-restricted items used to land on separate sheets
    ("Restricted" / "Not Restricted") — the export is now a single sheet
    (matching the View, which never had that split), with a bold totals
    row summing Available Quantity / Available Balance / Plan Qty / Plan
    CIF beneath the data."""
    from io import BytesIO

    from openpyxl import load_workbook

    lic_a = _make_license("ITEM-REPORT-ONESHEET-A", item_report_masters["parle"])
    lic_b = _make_license("ITEM-REPORT-ONESHEET-B", item_report_masters["other"])
    # D-D (owner 2026-11-20): the report shows LIVE item value (licence balance), not the stored cache.
    LicenseExportItemModel.objects.create(license=lic_a, description="exp", cif_fc=Decimal("500"))
    # D-D (owner 2026-11-20): the report shows LIVE item value (licence balance), not the stored cache.
    LicenseExportItemModel.objects.create(license=lic_b, description="exp", cif_fc=Decimal("300"))
    restricted = _make_import_item(
        lic_a, item_report_masters["hs_code"], condition_type="AU",
        available_value=Decimal("500.00"), available_quantity=Decimal("50.000"),
    )
    not_restricted = _make_import_item(
        lic_b, item_report_masters["hs_code"],
        available_value=Decimal("300.00"), available_quantity=Decimal("20.000"),
    )
    LicenseItemPlan.objects.create(
        license=lic_b, import_item=not_restricted, item_name=item_report_masters["wheat"],
        planned_quantity=Decimal("5.000"), unit_price=Decimal("1.00"), planned_cif_fc=Decimal("5.00"),
    )

    response = report_viewer_client.get(REPORT_URL, {"min_balance": 0, "format": "excel"})
    assert response.status_code == 200, getattr(response, "data", response.content[:300])

    workbook = load_workbook(BytesIO(response.content), data_only=True)
    assert workbook.sheetnames == ["Item Report"]
    ws = workbook["Item Report"]

    # Header matches the View's exact column order.
    headers = [c.value for c in ws[1]]
    assert headers == [
        'Sr No', 'License No', 'License Date', 'License Expiry Date', 'Ledger Date', 'Exporter Name',
        'Serial Number', 'Condition', 'HSN Code', 'Product Description', 'Item Name',
        'Available Quantity', 'Unit Price', 'Available Balance', 'Plan Qty', 'Plan CIF',
        'Balance CIF', 'Is Restricted', 'Notes', 'Condition Sheet', 'Transfer Status',
    ]

    # Both items (one restricted, one not) present on the one sheet.
    license_nos = {ws.cell(row=r, column=2).value for r in range(2, ws.max_row)}
    license_nos.discard(None)
    assert license_nos == {lic_a.license_number, lic_b.license_number}

    # Totals row: bold "TOTAL" label, correct sums in the 4 numeric columns.
    total_row = ws.max_row
    assert ws.cell(row=total_row, column=1).value == "TOTAL"
    assert ws.cell(row=total_row, column=1).font.bold is True
    assert ws.cell(row=total_row, column=12).value == pytest.approx(200.0)  # Actual Available: 100 + 100
    assert ws.cell(row=total_row, column=14).value == pytest.approx(800.0)  # Available Balance: 500 + 300
    assert ws.cell(row=total_row, column=15).value == pytest.approx(5.0)    # Plan Qty
    assert ws.cell(row=total_row, column=16).value == pytest.approx(5.0)    # Plan CIF
    # Unit Price (13) and the kept-extra columns (17-21) are never totaled.
    assert ws.cell(row=total_row, column=13).value is None

    # Freeze header + AutoFilter over the data range (excluding totals row).
    assert ws.freeze_panes == "A2"
    assert ws.auto_filter.ref == f"A1:U{total_row - 1}"


@pytest.mark.django_db
def test_item_report_generate_report_called_exactly_once_per_request(report_viewer_client, item_report_masters):
    """Phase 2B.1 regression: the view must compute the Display Dataset
    exactly once and thread the same dict to both the JSON response and the
    Excel exporter — `export_to_excel` must never call `generate_report`
    itself. Wraps the real method (not a stub) so this also still exercises
    genuine report generation, just counts the calls."""
    from unittest.mock import patch

    from apps.license.views.item_report import ItemReportView

    lic = _make_license("ITEM-REPORT-ONCE-A", item_report_masters["parle"])
    _make_import_item(lic, item_report_masters["hs_code"], available_value=Decimal("500.00"))

    with patch.object(ItemReportView, "generate_report", autospec=True, side_effect=ItemReportView.generate_report) as mocked:
        json_response = report_viewer_client.get(REPORT_URL, {"min_balance": 0})
        assert json_response.status_code == 200
        assert mocked.call_count == 1

    with patch.object(ItemReportView, "generate_report", autospec=True, side_effect=ItemReportView.generate_report) as mocked:
        excel_response = report_viewer_client.get(REPORT_URL, {"min_balance": 0, "format": "excel"})
        assert excel_response.status_code == 200
        assert mocked.call_count == 1


@pytest.mark.django_db
def test_item_report_excel_rows_match_json_rows(report_viewer_client, item_report_masters):
    """Phase 2B.1 regression: JSON and Excel must render the exact same
    per-item figures for the same request — using the shared
    apps.core.tests.report_assertions helper introduced in Phase 2A."""
    from io import BytesIO

    from openpyxl import load_workbook

    from apps.core.tests.report_assertions import assert_excel_rows_match_json_rows

    lic_a = _make_license("ITEM-REPORT-MATCH-A", item_report_masters["parle"])
    lic_b = _make_license("ITEM-REPORT-MATCH-B", item_report_masters["other"])
    _make_import_item(lic_a, item_report_masters["hs_code"], available_value=Decimal("500.00"), available_quantity=Decimal("50.000"))
    _make_import_item(lic_b, item_report_masters["hs_code"], available_value=Decimal("300.00"), available_quantity=Decimal("20.000"))

    json_response = report_viewer_client.get(REPORT_URL, {"min_balance": 0})
    json_items = json_response.json()["items"]
    assert len(json_items) == 2

    excel_response = report_viewer_client.get(REPORT_URL, {"min_balance": 0, "format": "excel"})
    workbook = load_workbook(BytesIO(excel_response.content), data_only=True)

    assert_excel_rows_match_json_rows(
        workbook, json_items, "Item Report",
        column_map={"available_quantity": 12, "available_balance": 14},
        header_row=1, key_field="license_number", key_column=2,
    )


@pytest.mark.django_db
def test_import_list_projection_preserves_filtered_rows_and_counts(report_viewer_client, item_report_masters):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    masters = item_report_masters
    included = _make_license("ITEM-PROJECTION-IN", masters["parle"])
    excluded = _make_license("ITEM-PROJECTION-EXPIRED", masters["parle"], expiry_days=-31)
    for licence in (included, excluded):
        LicenseExportItemModel.objects.create(license=licence, description="Export", cif_fc=Decimal("500"))
        for serial in range(1, 3):
            _make_import_item(licence, masters["hs_code"], serial=serial, item_names=[masters["wheat"]])
    params = {
        "min_balance": 200, "min_avail_qty": 0, "license_status": "active",
        "purchase_status": "G2,HF,GE,MI,SM,GO,CO,UNASSIGNED",
    }
    with CaptureQueriesContext(connection) as full_queries:
        full = report_viewer_client.get(REPORT_URL, params).json()
    with CaptureQueriesContext(connection) as list_queries:
        compact = report_viewer_client.get(REPORT_URL, {**params, "layout": "list"}).json()
    assert list_queries and len(list_queries) < len(full_queries)
    assert compact["total_items"] == full["total_items"] == 2
    assert {row["license_number"] for row in compact["items"]} == {included.license_number}
    assert compact["planning_counts"] == full["planning_counts"]
    extra_fields = {"total_cif", "debited_quantity", "debited_cif"}
    assert all(
        {field: value for field, value in row.items() if field not in extra_fields}
        == {field: original[field] for field in row if field not in extra_fields}
        for original, row in zip(full["items"], compact["items"], strict=True)
    )
    assert all(row["total_cif"] == 500 and row["debited_quantity"] == row["debited_cif"] == 0
               for row in compact["items"])
    assert "balance_cif" in full["items"][0]
    assert "condition_sheet" in full["items"][0]
    assert "condition_sheet" not in compact["items"][0]

    # Positive minimum quantity still applies the live quantity filter to the list.
    empty = report_viewer_client.get(REPORT_URL, {**params, "layout": "list", "min_avail_qty": 101}).json()
    assert empty["items"] == []
    assert empty["total_items"] == 0


@pytest.mark.django_db
def test_import_report_query_count_is_flat_across_licences(report_viewer_client, item_report_masters):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext
    from apps.license.models import LicenseTransferModel

    masters = item_report_masters

    def add_licence(index):
        licence = _make_license(f"ITEM-QUERY-{index}", masters["parle"])
        LicenseExportItemModel.objects.create(license=licence, description="Export", cif_fc=Decimal("500"))
        LicenseTransferModel.objects.create(license=licence, from_company=masters["other"], to_company=masters["parle"],
                                            transfer_date=date.today(), transfer_status="Accepted")
        for serial in range(1, 4):
            item = _make_import_item(licence, masters["hs_code"], serial=serial, item_names=[masters["wheat"]])
            # Historical whitespace triggers the full-pool credit fallback.
            LicenseImportItemsModel.objects.filter(pk=item.pk).update(condition_type="100% ")

    add_licence(0)
    with CaptureQueriesContext(connection) as small:
        first = report_viewer_client.get(REPORT_URL).json()
    for index in range(1, 6):
        add_licence(index)
    with CaptureQueriesContext(connection) as large:
        larger = report_viewer_client.get(REPORT_URL).json()
    assert first["total_items"] == 3
    assert larger["total_items"] == 18
    assert all("Accepted from" in item["latest_transfer"] for item in larger["items"])
    assert all(item["available_balance"] == 500 for item in larger["items"])
    assert len(large) == len(small)


def test_universal_search_and_nested_rules(report_viewer_client, item_report_masters):
    import json
    from io import BytesIO

    from openpyxl import load_workbook

    company = item_report_masters["parle"]
    licence = _make_license("ITEM-REPORT-SEARCH", company)
    leading_zero = HSCodeModel.objects.create(hs_code="00123999")
    description_only = _make_import_item(licence, item_report_masters["hs_code"], serial=1)
    both = _make_import_item(licence, leading_zero, serial=2, item_names=[item_report_masters["wheat"]])
    hsn_only = _make_import_item(licence, leading_zero, serial=3)
    LicenseImportItemsModel.objects.filter(pk__in=[description_only.pk, both.pk]).update(description="Grade 0012")
    alpha_hsn = HSCodeModel.objects.create(hs_code="AB129999")
    alpha_hsn_only = _make_import_item(licence, alpha_hsn, serial=4)
    LicenseImportItemsModel.objects.filter(pk=description_only.pk).update(description="Grade 0012 aB sample")
    params = {"min_balance": 0, "search": "0012", "license_numbers": licence.license_number}
    alphabetic = report_viewer_client.get(REPORT_URL, {**params, "search": "AB"})
    assert alphabetic.status_code == 200
    assert [row["id"] for row in alphabetic.json()["items"]] == [description_only.pk, alpha_hsn_only.pk]
    result = report_viewer_client.get(REPORT_URL, params)
    assert result.status_code == 200
    assert [row["id"] for row in result.json()["items"]] == [description_only.pk, both.pk, hsn_only.pk]

    paginated = report_viewer_client.get(REPORT_URL, {**params, "page": 2, "page_size": 1}).json()
    assert (paginated["page"], paginated["page_size"], paginated["count"]) == (2, 1, 3)
    assert [row["id"] for row in paginated["items"]] == [both.pk]
    assert report_viewer_client.get(REPORT_URL, {**params, "page": 0}).status_code == 400

    rule = {"operator": "AND", "conditions": [
        {"field": "norm", "comparator": "IS_EMPTY", "value": ""},
        {"operator": "OR", "conditions": [
            {"field": "HSN", "comparator": "EQUALS", "value": "00123999"},
            {"field": "PRODUCT_DESCRIPTION", "comparator": "CONTAINS", "value": "unknown"},
        ]},
    ]}
    params["rule"] = json.dumps(rule)
    result = report_viewer_client.get(REPORT_URL, params)
    assert result.status_code == 200
    assert [row["id"] for row in result.json()["items"]] == [both.pk, hsn_only.pk]
    result = report_viewer_client.get(REPORT_URL, {**params, "item_names": item_report_masters["wheat"].pk})
    assert [row["id"] for row in result.json()["items"]] == [both.pk]
    excel = report_viewer_client.get(REPORT_URL, {**params, "_format": "excel", "page": 1, "page_size": 1})
    assert excel.status_code == 200
    sheet = load_workbook(BytesIO(excel.content)).active
    headers = {cell.value: cell.column for cell in sheet[1]}
    assert [sheet.cell(row, headers["Product Description"]).value for row in (2, 3)] == ["Grade 0012", "Import item 3"]
    assert sheet.cell(2, headers["HSN Code"]).value == "00123999"
    assert sheet.cell(2, headers["Available Quantity"]).data_type == "n"
    assert sheet.cell(2, headers["License Expiry Date"]).number_format == "DD-MM-YYYY"

    assert report_viewer_client.get(REPORT_URL, {**params, "rule": "{"}).status_code == 400
    result = report_viewer_client.get(REPORT_URL, {**params, "rule": '{"operator":"AND","conditions":[]}'})
    assert result.json()["items"] == []


def test_standard_filter_options_and_combinations(report_viewer_client, item_report_masters):
    from apps.core.models import HeadSIONNormsModel, PurchaseStatus, SionNormClassModel

    masters = item_report_masters
    threshold_qty = (0, 10, 50, 100, 500, 1000, 5000, 10000)
    credit = (100, 200, 500, 1000, 5000, 10000, 11000, 12000)
    expiry = (-31, -29, -1, 0, 30, 31, 40, 50)
    codes = ("GE", "MI", "CO", "IP", "SM", "OT", "GO", "RA")
    head = HeadSIONNormsModel.objects.create(name="Item report matrix")
    norm = SionNormClassModel.objects.create(norm_class="QA-IR", head_norm=head)
    masters["wheat"].sion_norm_class = norm
    masters["wheat"].save(update_fields=["sion_norm_class"])
    notification = NotificationNumber.objects.create(code="IR-QA", label="Item report matrix")
    items = []
    licences = []
    for index, code in enumerate(codes):
        exporter = masters["parle"] if index < 4 else masters["other"]
        licence = _make_license(f"ITEM-MATRIX-{index}", exporter, expiry_days=expiry[index])
        purchase, _ = PurchaseStatus.objects.get_or_create(code=code, defaults={"label": code})
        LicenseDetailsModel.objects.filter(pk=licence.pk).update(
            purchase_status=purchase, notification_number=notification if index % 2 else None,
        )
        LicenseExportItemModel.objects.create(license=licence, cif_fc=Decimal(credit[index]))
        name = masters["wheat"] if index % 2 else masters["milk"]
        item = _make_import_item(licence, masters["hs_code"], quantity=Decimal(threshold_qty[index]), item_names=[name])
        LicenseImportItemsModel.objects.filter(pk=item.pk).update(is_restricted=index % 2 == 1)
        items.append(item.pk)
        licences.append(licence.license_number)

    def assert_scope(expected, **filters):
        response = report_viewer_client.get(REPORT_URL, {
            "layout": "list", "min_balance": 0, "license_status": "all", "license_numbers": ",".join(licences), **filters,
        })
        assert response.status_code == 200, response.content
        assert [row["id"] for row in response.json()["items"]] == [items[index] for index in expected]

    for minimum in credit[:6]:
        assert_scope([i for i, value in enumerate(credit) if value >= minimum], min_balance=minimum)
    for minimum in threshold_qty:
        assert_scope([i for i, qty in enumerate(threshold_qty) if qty >= minimum], min_avail_qty=minimum)
    for i, code in enumerate(codes):
        assert_scope([i], purchase_status=code)
    assert_scope([0, 4], purchase_status="GE,SM")
    assert_scope(range(8), purchase_status="")
    assert_scope(range(8), license_status="all", is_restricted="all")
    assert_scope(range(1, 8), license_status="active")
    assert_scope([3, 4], license_status="expiring_soon")
    assert_scope([0, 1, 2], license_status="expired")
    assert_scope([3, 4, 5, 6, 7], expiry_date_from=date.today().isoformat())
    assert_scope([0, 1, 2, 3], expiry_date_to=date.today().isoformat())
    assert_scope([4], license_status="expiring_soon", expiry_date_from=(date.today() + timedelta(days=1)).isoformat())
    assert_scope([5, 6, 7], min_balance=500, min_avail_qty=1000)
    assert_scope([], company_ids=masters["parle"].pk, exclude_company_ids=masters["parle"].pk)
    assert_scope(range(4), company_ids=f'{masters["parle"].pk},{masters["other"].pk}', exclude_company_ids=masters["other"].pk)
    assert_scope([1, 3, 5, 7], is_restricted="true")
    assert_scope([0, 2, 4, 6], is_restricted="false")
    assert_scope([3], is_restricted="true", purchase_status="CO,IP")
    assert_scope([1, 3, 5, 7], norms=norm.norm_class, search="1905")
    assert_scope([1, 3, 5, 7], notification_numbers=notification.code)
    assert_scope([1], license_numbers=",".join(licences[:2]), item_names=masters["wheat"].pk)
    assert_scope([1], search="ITEM", license_numbers=",".join(licences[:2]), item_names=masters["wheat"].pk)
    assert_scope([3], search="1905", min_balance=500, min_avail_qty=100, license_status="expiring_soon",
                 expiry_date_from=date.today().isoformat(), expiry_date_to=date.today().isoformat(),
                 company_ids=masters["parle"].pk, exclude_company_ids=masters["other"].pk,
                 is_restricted="true", purchase_status="IP,SM", norms="QA-IR,NOMATCH",
                 notification_numbers=notification.code, license_numbers=",".join(licences[2:5]),
                 item_names=f'{masters["wheat"].pk},{masters["milk"].pk}')
    LicenseDetailsModel.objects.filter(license_number=licences[7]).update(purchase_status=None)
    assert_scope([3, 7], purchase_status="IP,UNASSIGNED")


@pytest.mark.django_db
def test_wpc_excel_uses_live_import_item_metrics(report_viewer_client, item_report_masters):
    from io import BytesIO

    from openpyxl import load_workbook

    lic = _make_license("ITEM-WPC-METRICS", item_report_masters["parle"])
    LicenseExportItemModel.objects.create(license=lic, description="Export", cif_fc=Decimal("500.00"))
    item = _make_import_item(
        lic, item_report_masters["hs_code"], available_value=Decimal("250.00"),
        available_quantity=Decimal("100.000"), quantity=Decimal("100.000"), cif_fc=Decimal("250.00"),
    )
    from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
    from apps.core.constants import DEBIT

    boe = BillOfEntryModel.objects.create(
        company=item_report_masters["parle"], bill_of_entry_number="ITEM-WPC-BOE",
        bill_of_entry_date=date.today(),
    )
    RowDetails.objects.create(
        bill_of_entry=boe, sr_number=item, transaction_type=DEBIT, qty=Decimal("12.345"),
        cif_fc=Decimal("67.89"), cif_inr=Decimal("5431.20"),
    )

    response = report_viewer_client.get(REPORT_URL, {
        "layout": "wpc", "_format": "excel", "min_balance": 0,
        "license_status": "all", "license_numbers": lic.license_number,
    })
    assert response.status_code == 200
    sheet = load_workbook(BytesIO(response.content), data_only=True).active
    headers = {cell.value: cell.column for cell in sheet[2]}

    assert sheet.cell(3, headers["TOTAL CIF"]).value == 500
    assert sheet.cell(3, headers["TOTAL QTY"]).value == 100
    assert sheet.cell(3, headers["DEBITED QTY"]).value == 12.345
    assert sheet.cell(3, headers["DEBITED CIF"]).value == 67.89
    assert sheet.cell(3, headers["BALANCE QTY"]).value == 87.655
    assert sheet.cell(3, headers["UNIT PRICE"]).value == 2.5
