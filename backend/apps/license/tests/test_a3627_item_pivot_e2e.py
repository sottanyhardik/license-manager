"""End-to-end A3627 classification: source line -> /api/reports/item-pivot/ -> Excel workbook.

Fixture lines reproduce the real descriptions and HSN variants found in the A3627
licences (Sr. Nos. 1, 6, 11, 17, 22). In the real data a serial number is unique
per licence, so each fixture line is its own licence carrying its own Sr. No.
The same source line must resolve to the same canonical category in the registry,
the JSON pivot and the exported workbook.
"""
import io
import uuid
from datetime import date, timedelta
from decimal import Decimal

import openpyxl
import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.allotment.models import AllotmentItems, AllotmentModel
from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
from apps.core.constants import GE
from apps.core.constants import DEBIT
from apps.core.models import CompanyModel, HeadSIONNormsModel, HSCodeModel, ItemNameModel, NotificationNumber, PurchaseStatus, SionNormClassModel
from apps.license.models import LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel, LicenseItemPlan
from apps.license.services.a3627_classifier import classify_a3627
from apps.license.services.product_classification import classify_product
from apps.license.views import item_pivot_report as pivot_module
from apps.license.views.item_pivot_report import ItemPivotReportView

User = get_user_model()
PIVOT_URL = "/api/reports/item-pivot/"
E5_LICENCE = "E5-LEAK-001"

# (serial, HSN as stored, description, expected canonical category or None when ambiguous)
A3627_LINES = [
    (1, "32061190", "Glass Formers namely:-(a) Silica (other than Fumed Silica)28110000 (b) Borax 28401900 (c) Phosphoric Acid 28092010 (d) Arsenic Trioxide 28112920 (e) Rutile 32061190 / 32061110 [Quantity of Borax do not exceed 10%]", "RUTILE"),
    (1, "28110000", "GLASS FORMERS NAMELY (A) SILICA (OTHER THAN FUMED SILICA) (B) BORAX / BORIC ACID (NOT EXCEEDING 0.10 PER KG OF EXPORT PRODUCT)", "RUTILE"),
    (6, "28256010", "Intermediates namely:-(a) Aluminium Oxide 28182000 (b) Zinc Oxide 28170010 (c) Zirconium Oxide 28256010", "ALUMINIUM OXIDE"),
    (6, "28170010", "Intermediates namely, Zinc Oxide 28170010", "ALUMINIUM OXIDE"),
    (6, "28182000", "INTERMEDIATES NAMELY (A) ALUMINIUM OXIDE (B) ZINC OXIDE (C) RUTILE (D) ZIRCONIUM OXIDE", None),
    (11, "28362010", "Modifiers namely:- (a) Magnesium Oxide 25199040 (b) Soda Ash 28362010 (c) Sodium Nitrate 28342990 (d) Potash 28152000 (e) Potassium Nitrate 28342100", "SODA ASH"),
    (17, "32061110", "Other Special Additives namely:-(a) Clay 25080000 (b) Selenium 28049000 (c) Nucleating Agents (Titanium Dioxide other than Rutile Grade) 32061110 (d) Barium carbonate 28366000", "TITANIUM DIOXIDE"),
    (22, "39021000", "PACKING MATERIAL :- PP", "PP"),
    (22, "39021000", "Packing Material :-PP (Qty 142100.49 Kgs) 1. 48070030 / BB-Board 2/S Glazed / 900gsm in sheet form, 2. 48115900 / PP Laminated board / 380 gsm & 580 gsm in Roll form", "PP"),
    (22, "44152000", "PACKING MATERIAL (B) WOODEN SHEET / PALLETS", "WOODEN SHEETS / PALLETS"),
]


def _licence_number(index):
    return f"A3627-E2E-{index:02d}"


@pytest.fixture
def pivot_client(db):
    user = User.objects.create_user(username="a3627-pivot", email="a3627-pivot@example.com", password="RoleP@ssw0rd123")
    user.groups.add(Group.objects.get_or_create(name="REPORT_VIEWER")[0])
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
    return client


@pytest.fixture
def a3627_licences(db):
    company = CompanyModel.objects.create(iec=f"99{uuid.uuid4().int % 10**8:08d}", name="A3627 E2E Exporter")
    status, _ = PurchaseStatus.objects.get_or_create(code=GE, defaults={"label": "Global Exim"})
    head = HeadSIONNormsModel.objects.create(name=f"E2E{uuid.uuid4().hex[:6]}")
    a3627 = SionNormClassModel.objects.create(head_norm=head, norm_class="A3627", is_active=True)
    e5 = SionNormClassModel.objects.create(head_norm=head, norm_class="E5", is_active=True)

    def licence(number, norm, serial, hsn, description):
        lic = LicenseDetailsModel.objects.create(
            license_number=number, license_date=date.today() - timedelta(days=1),
            license_expiry_date=date.today() + timedelta(days=30), exporter=company, purchase_status=status,
        )
        LicenseExportItemModel.objects.create(license=lic, norm_class=norm, cif_fc=Decimal("100000"))
        code, _ = HSCodeModel.objects.get_or_create(hs_code=hsn)
        LicenseImportItemsModel.objects.create(
            license=lic, serial_number=serial, hs_code=code, description=description,
            quantity=Decimal("1000"), available_quantity=Decimal("1000"), cif_fc=Decimal("500"),
        )

    for index, (serial, hsn, description, _) in enumerate(A3627_LINES):
        licence(_licence_number(index), a3627, serial, hsn, description)
    licence(E5_LICENCE, e5, 1, "32061110", "Titanium Dioxide other than Rutile Grade")
    return True


def _pivot_row(payload, number):
    for group in payload["groups"]:
        for row in group["licenses"]:
            if row.get("license_number") == number:
                return row
    raise AssertionError(f"licence {number} missing from {PIVOT_URL}")


# --- Source -> registry ----------------------------------------------------------

@pytest.mark.parametrize("serial, hsn, description, expected", A3627_LINES)
def test_registry_resolves_each_fixture_line(serial, hsn, description, expected):
    assert classify_a3627(serial, hsn, description).category == expected


@pytest.mark.parametrize("serial, hsn, description, expected", A3627_LINES)
def test_pivot_classifier_agrees_with_registry_on_each_fixture_line(serial, hsn, description, expected):
    assert classify_product(hsn, description, "A3627") == expected


def test_e5_norm_never_receives_a3627_categories():
    assert classify_product("32061110", "Titanium Dioxide other than Rutile Grade", "E5") != "TITANIUM DIOXIDE"
    assert classify_product("32061110", "Titanium Dioxide other than Rutile Grade", "E5") != "RUTILE"


# --- JSON API --------------------------------------------------------------------

@pytest.mark.django_db
def test_item_pivot_api_returns_the_registry_category_for_each_line(pivot_client, a3627_licences):
    payload = pivot_client.get(PIVOT_URL, {"min_balance": 0, "license_status": "all"}).json()
    for index, (serial, hsn, description, expected) in enumerate(A3627_LINES):
        row = _pivot_row(payload, _licence_number(index))
        cells = list(row["items"].values())
        assert len(cells) == 1, f"licence {_licence_number(index)} should show exactly one line"
        assert cells[0]["product_category"] == expected, (serial, hsn, description)
        assert str(cells[0]["hsn_code"]) == hsn


@pytest.mark.django_db
def test_e5_licence_in_same_report_is_not_reclassified_as_a3627(pivot_client, a3627_licences):
    payload = pivot_client.get(PIVOT_URL, {"min_balance": 0, "license_status": "all"}).json()
    row = _pivot_row(payload, E5_LICENCE)
    categories = {cell.get("product_category") for cell in row["items"].values()}
    assert "TITANIUM DIOXIDE" not in categories
    assert "RUTILE" not in categories


# --- Excel workbook --------------------------------------------------------------

def _workbook_for_export(**kwargs):
    options = {"min_balance": 0, "license_status": "all"}
    options.update(kwargs)
    response = ItemPivotReportView().export_to_excel_streaming(**options)
    data = b"".join(response.streaming_content)
    return openpyxl.load_workbook(io.BytesIO(data), data_only=True)


def _excel_categories_for_licence(workbook, number):
    """Return {hsn: {category}} for the licence's row in whichever sheet holds it.

    Layout (07c5c856 added the notification title row): row 1 title, row 2 product
    category at the first column of its span (later columns of the span are blank,
    so the last non-empty header to the left applies), row 3 field sub-headers.
    """
    for sheet in workbook.worksheets:
        for row in sheet.iter_rows(min_row=3, max_col=2):
            if str(row[1].value) != number:
                continue
            categories = {}
            current = None
            for col in range(10, sheet.max_column + 1):
                header = sheet.cell(2, col).value
                if header:
                    current = header
                if sheet.cell(3, col).value == "HSN CODE":
                    hsn = sheet.cell(row[0].row, col).value
                    if hsn not in (None, ""):
                        categories.setdefault(str(hsn), set()).add(current)
            return categories
    raise AssertionError(f"licence {number} not found in any Excel sheet")


@pytest.mark.django_db
def test_excel_export_places_each_line_under_its_category(a3627_licences):
    workbook = _workbook_for_export(sion_norm="A3627", min_balance=-10**9, license_numbers=[_licence_number(index) for index in range(len(A3627_LINES))])
    for index, (serial, hsn, description, expected) in enumerate(A3627_LINES):
        categories = _excel_categories_for_licence(workbook, _licence_number(index))
        assert categories.get(hsn) is not None, (serial, hsn)
        expected_label = expected if expected else "UNCLASSIFIED"
        assert categories[hsn] == {expected_label}, (serial, hsn, description)


@pytest.mark.django_db
def test_excel_export_uses_no_obsolete_labels(a3627_licences):
    workbook = _workbook_for_export()
    headers = {str(c.value) for sheet in workbook.worksheets for c in sheet[1] if c.value}
    for obsolete in ("Aluminium Oxide", "Soda Ash", "Titanium Dioxide", "Wooden Sheets / Pallets", "BB-Board"):
        assert obsolete not in headers


# --- Cache invalidation ----------------------------------------------------------

@pytest.mark.django_db
def test_changing_the_registry_version_bypasses_the_cached_pivot(pivot_client, a3627_licences, monkeypatch):
    calls = []
    original = ItemPivotReportView.generate_report

    def counting(self, *args, **kwargs):
        calls.append(1)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(ItemPivotReportView, "generate_report", counting)
    params = {"min_balance": 0, "license_status": "all", "marker": uuid.uuid4().hex}

    old_version, new_version = "rules-old-" + uuid.uuid4().hex, "rules-new-" + uuid.uuid4().hex

    monkeypatch.setattr(pivot_module, "registry_version", lambda: old_version)
    pivot_client.get(PIVOT_URL, params)
    pivot_client.get(PIVOT_URL, params)
    assert len(calls) == 1  # the second identical request is a cache hit

    monkeypatch.setattr(pivot_module, "registry_version", lambda: new_version)
    pivot_client.get(PIVOT_URL, params)
    assert len(calls) == 2  # a new registry version recomputes the pivot


# --- Column order and RUTILE unit price ----------------------------------------

def test_leading_categories_follow_the_a3627_sequence():
    from apps.license.services.product_classification import pivot_category_sort_key as key

    leading = ["RUTILE", "SODA ASH", "TITANIUM DIOXIDE", "PP"]
    assert sorted(leading, key=lambda name: key(name, "A3627")) == leading
    assert max(key(name, "A3627") for name in leading) < key("DIETARY FIBRE", "E5")


@pytest.mark.django_db
def test_rutile_cell_carries_balance_cif_over_balance_qty(pivot_client, a3627_licences):
    payload = pivot_client.get(PIVOT_URL, {"min_balance": 0, "license_status": "all"}).json()
    row = _pivot_row(payload, _licence_number(0))  # RUTILE line: 1000 qty, 500 CIF
    cell = next(iter(row["items"].values()))
    assert cell["product_category"] == "RUTILE"
    assert cell["unit_price"] == "0.50"


@pytest.mark.django_db
def test_3411007772_a3627_quantity_flow_uses_import_qty_and_does_not_double_count_usage(pivot_client):
    company = CompanyModel.objects.create(iec=f"34{uuid.uuid4().int % 10**8:08d}", name="A3627 Quantity Exporter")
    status, _ = PurchaseStatus.objects.get_or_create(code=GE, defaults={"label": "Global Exim"})
    head = HeadSIONNormsModel.objects.create(name=f"A3627Q{uuid.uuid4().hex[:6]}")
    a3627 = SionNormClassModel.objects.create(head_norm=head, norm_class="A3627", is_active=True)
    rutile = ItemNameModel.objects.filter(name="RUTILE").first()
    if rutile is None:
        rutile = ItemNameModel.objects.create(name="RUTILE", sion_norm_class=a3627)
    rutile.norms.add(a3627)
    if rutile.sion_norm_class_id != a3627.id:
        rutile.sion_norm_class = a3627
        rutile.save(update_fields=["sion_norm_class"])
    hsn, _ = HSCodeModel.objects.get_or_create(hs_code="32061190")
    lic = LicenseDetailsModel.objects.create(
        license_number="3411007772", license_date=date.today() - timedelta(days=1),
        license_expiry_date=date.today() + timedelta(days=30), exporter=company, purchase_status=status,
    )
    LicenseExportItemModel.objects.create(license=lic, norm_class=a3627, cif_fc=Decimal("10000"))
    item = LicenseImportItemsModel.objects.create(
        license=lic, serial_number=1, hs_code=hsn,
        description="Glass Formers namely Rutile 32061190", quantity=Decimal("1000.000"),
        available_quantity=Decimal("1000.000"), cif_fc=Decimal("500.00"), unit="KGS",
    )
    item.items.set([rutile])
    LicenseItemPlan.objects.create(
        license=lic, import_item=item, item_name=rutile, planned_quantity=Decimal("600.000"),
        unit_price=Decimal("0.50"), planned_cif_fc=Decimal("300.00"),
        allocation_provenance={"strategy": "STANDARD", "source_item_ids": [item.pk], "sion": "A3627"},
    )
    boe = BillOfEntryModel.objects.create(
        company=company, bill_of_entry_number="A3627Q-BOE", bill_of_entry_date=date.today(),
        exchange_rate=Decimal("80"), product_name="RUTILE",
    )
    RowDetails.objects.create(
        bill_of_entry=boe, sr_number=item, transaction_type=DEBIT, qty=Decimal("125.000"),
        cif_fc=Decimal("62.50"), cif_inr=Decimal("5000.00"),
    )
    allotment = AllotmentModel.objects.create(company=company, item_name="RUTILE", required_quantity=Decimal("75.000"), invoice="A3627Q-ALLOT")
    AllotmentItems.objects.create(allotment=allotment, item=item, qty=Decimal("75.000"), cif_fc=Decimal("37.50"), cif_inr=Decimal("3000.00"))

    payload = pivot_client.get(PIVOT_URL, {"min_balance": 0, "license_status": "all", "license_numbers": "3411007772"}).json()
    row = _pivot_row(payload, "3411007772")
    cell = next(iter(row["items"].values()))

    assert cell["canonical_item_id"] == rutile.pk
    assert cell["product_category"] == "RUTILE"
    assert cell["sion"] == "A3627"
    assert cell["hsn_code"] == "32061190"
    assert Decimal(str(cell["total_qty"])) == Decimal("1000.000")
    assert Decimal(str(cell["debited_qty"])) == Decimal("125.000")
    assert Decimal(str(cell["allotted_qty"])) == Decimal("75.000")
    assert Decimal(str(cell["balance_qty"])) == Decimal("800.000")
    assert Decimal(str(cell["plan_qty"])) == Decimal("600.000")


@pytest.mark.django_db
def test_3411007772_a3627_golden_reference_row_api_summary_and_excel(pivot_client):
    company = CompanyModel.objects.create(iec=f"35{uuid.uuid4().int % 10**8:08d}", name="A3627 Golden Exporter")
    status, _ = PurchaseStatus.objects.get_or_create(code=GE, defaults={"label": "Global Exim"})
    notification, _ = NotificationNumber.objects.get_or_create(code="025/2023", defaults={"label": "025/2023"})
    head = HeadSIONNormsModel.objects.create(name=f"A3627G{uuid.uuid4().hex[:6]}")
    a3627 = SionNormClassModel.objects.create(head_norm=head, norm_class="A3627", is_active=True)
    rutile, _ = ItemNameModel.objects.get_or_create(name="RUTILE", defaults={"sion_norm_class": a3627})
    if rutile.sion_norm_class_id != a3627.id:
        rutile.sion_norm_class = a3627
        rutile.save(update_fields=["sion_norm_class"])
    hsn, _ = HSCodeModel.objects.get_or_create(hs_code="32061190")

    licences = []
    for index in range(26):
        number = "3411007772" if index == 0 else f"A3627-GOLDEN-{index:02d}"
        lic = LicenseDetailsModel.objects.create(
            license_number=number,
            license_date=date.today() - timedelta(days=1),
            license_expiry_date=date.today() + timedelta(days=30 + index),
            exporter=company,
            notification_number=notification,
            purchase_status=status,
        )
        licences.append(lic)

    lic = licences[0]
    LicenseExportItemModel.objects.create(license=lic, norm_class=a3627, cif_fc=Decimal("3182084.18"))
    item = LicenseImportItemsModel.objects.create(
        license=lic,
        serial_number=1,
        hs_code=hsn,
        description="Glass Formers namely Rutile 32061190",
        quantity=Decimal("822153.630"),
        available_quantity=Decimal("0.630"),
        cif_fc=Decimal("3182084.18"),
        unit="KGS",
    )
    item.items.set([rutile])
    LicenseItemPlan.objects.create(
        license=lic,
        import_item=item,
        item_name=rutile,
        planned_quantity=Decimal("0.630"),
        unit_price=Decimal("3.507936508"),
        planned_cif_fc=Decimal("2.21"),
        allocation_provenance={
            "strategy": "STANDARD",
            "source_item_ids": [item.pk],
            "sion": "A3627",
            "audit_remaining_quantity": "0.630",
        },
    )
    allotment = AllotmentModel.objects.create(
        company=company,
        item_name="RUTILE",
        required_quantity=Decimal("822153.000"),
        unit_value_per_unit=Decimal("3.120"),
        is_allotted=True,
        invoice="A3627G-ALLOT",
    )
    AllotmentItems.objects.create(
        allotment=allotment,
        item=item,
        qty=Decimal("822153.000"),
        cif_fc=Decimal("2565061.13"),
        cif_inr=Decimal("205204890.40"),
    )
    boe = BillOfEntryModel.objects.create(
        company=company,
        bill_of_entry_number="A3627G-BOE",
        bill_of_entry_date=date.today(),
        exchange_rate=Decimal("80"),
        product_name="RUTILE",
    )
    boe.allotment.add(allotment)
    allotment.is_boe = True
    allotment.save(update_fields=["is_boe"])
    mapped_boe = BillOfEntryModel.objects.create(
        company=company,
        bill_of_entry_number="A3627G-BOE-MAPPED",
        bill_of_entry_date=date.today(),
        exchange_rate=Decimal("80"),
        product_name="RUTILE",
        planning_target_item=rutile,
    )
    RowDetails.objects.create(
        bill_of_entry=mapped_boe,
        sr_number=item,
        transaction_type=DEBIT,
        qty=Decimal("17853.000"),
        cif_fc=Decimal("61592.85"),
        cif_inr=Decimal("4927428.00"),
    )
    RowDetails.objects.create(
        bill_of_entry=boe,
        sr_number=item,
        transaction_type=DEBIT,
        qty=Decimal("804300.000"),
        cif_fc=Decimal("2503468.28"),
        cif_inr=Decimal("200277462.40"),
    )

    for index, other in enumerate(licences[1:], 1):
        LicenseExportItemModel.objects.create(license=other, norm_class=a3627, cif_fc=Decimal("0.00"))
        other_item = LicenseImportItemsModel.objects.create(
            license=other,
            serial_number=1,
            hs_code=hsn,
            description="Glass Formers namely Rutile 32061190",
            quantity=Decimal("0.000"),
            available_quantity=Decimal("0.000"),
            cif_fc=Decimal("0.00"),
            unit="KGS",
        )
        other_item.items.set([rutile])

    license_numbers = ",".join(lic.license_number for lic in licences)
    params = {
        "sion_norm": "A3627",
        "min_balance": -10**9,
        "license_status": "all",
        "license_numbers": license_numbers,
    }
    payload = pivot_client.get(PIVOT_URL, params).json()
    group = next(group for group in payload["groups"] if group["notification_number"] == "025/2023")
    row = _pivot_row(payload, "3411007772")
    cell = row["items"]["RUTILE:A3627"]

    assert f"NOT ATTRIBUTED (TARGET MISSING):A3627" not in row["items"]
    assert group["license_count"] == 26
    assert group["issue_license_count"] == 0
    assert payload["summary"]["license_count"] == 26
    assert Decimal(row["total_cif"]) == Decimal("3182084.18")
    assert Decimal(row["debited_cif"]) == Decimal("2565061.13")
    assert Decimal(row["allotted_cif"]) == Decimal("0.00")
    assert Decimal(row["planned_cif"]) == Decimal("2.21")
    assert Decimal(row["balance_cif"]) == Decimal("617023.05")
    assert cell["product_category"] == "RUTILE"
    assert Decimal(cell["total_qty"]) == Decimal("822153.630")
    assert Decimal(cell["allotted_qty"]) == Decimal("0.000")
    assert Decimal(cell["allotted_cif"]) == Decimal("0.00")
    assert Decimal(cell["debited_qty"]) == Decimal("822153.000")
    assert Decimal(cell["boe_used_cif"]) == Decimal("2565061.13")
    assert Decimal(cell["balance_qty"]) == Decimal("0.630")
    assert cell["unit_price"] == "979401.67"
    assert Decimal(cell["plan_qty"]) == Decimal("0.630")
    assert Decimal(cell["planned_cif"]) == Decimal("2.21")
    assert Decimal(cell["debited_qty"]) + Decimal(cell["allotted_qty"]) + Decimal(cell["balance_qty"]) == Decimal(cell["total_qty"])
    assert Decimal(cell["plan_qty"]) == Decimal(cell["balance_qty"])
    assert Decimal(cell["debited_qty"]) == Decimal("822153.000")
    assert Decimal(group["totals"]["items"]["RUTILE:A3627"]["planned_cif"]) == Decimal("2.21")
    assert Decimal(payload["summary"]["actual_boe_cif"]) == Decimal("2565061.13")
    assert Decimal(payload["summary"]["actual_allotment_cif"]) == Decimal("0.00")
    assert Decimal(payload["summary"]["effective_planned_cif"]) == Decimal("2.21")
    assert Decimal(payload["summary"]["final_balance_cif"]) == Decimal("617020.84")

    workbook = _workbook_for_export(sion_norm=params["sion_norm"], min_balance=params["min_balance"],
                                    license_numbers=license_numbers.split(","))
    sheet = next(ws for ws in workbook.worksheets if ws.title.startswith("025-2023"))
    data_row = next(row for row in sheet.iter_rows(min_row=4) if row[1].value == "3411007772")
    start = next(column for column in range(10, sheet.max_column + 1) if sheet.cell(2, column).value == "RUTILE")
    stop = next((column for column in range(start + 1, sheet.max_column + 1)
                 if sheet.cell(3, column).value == "HSN CODE"), sheet.max_column + 1)
    metrics = {sheet.cell(3, column).value: data_row[column - 1].value for column in range(start, stop)}
    assert Decimal(str(metrics["TOTAL QTY"])) == Decimal("822153.630")
    quantity_column = next(column for column in range(start, stop) if sheet.cell(3, column).value == "TOTAL QTY")
    assert data_row[quantity_column - 1].number_format == '0","00","000.000'
    if "ALLOTTED QTY" in metrics:
        assert Decimal(str(metrics["ALLOTTED QTY"])) == Decimal("0.000")
    if "ALLOTTED CIF" in metrics:
        assert Decimal(str(metrics["ALLOTTED CIF"])) == Decimal("0.00")
    assert Decimal(str(metrics["DEBITED QTY"])) == Decimal("822153.000")
    assert Decimal(str(metrics["DEBITED CIF"])) == Decimal("2565061.13")
    assert Decimal(str(metrics["BALANCE QTY"])) == Decimal("0.630")
    assert Decimal(str(metrics["UNIT PRICE"])) == Decimal("979401.67")
    assert Decimal(str(metrics["PLAN QTY"])) == Decimal("0.630")
    assert Decimal(str(metrics["PLANNED CIF"])) == Decimal("2.21")


@pytest.mark.django_db
def test_excel_rutile_block_has_unit_price_after_balance_qty(a3627_licences):
    workbook = _workbook_for_export()
    for sheet in workbook.worksheets:
        rutile_cols = [c for c in range(10, sheet.max_column + 1) if sheet.cell(2, c).value == "RUTILE"]
        if not rutile_cols:
            continue
        start = rutile_cols[0]
        # Row 2 = category header, row 3 = field sub-headers. Hidden fields drop out of
        # a block, so assert adjacency rather than fixed offsets.
        labels = [sheet.cell(3, c).value for c in range(start, start + 14)]
        assert labels.index("UNIT PRICE") == labels.index("BALANCE QTY") + 1
        break
    else:
        raise AssertionError("no RUTILE block in the workbook")
