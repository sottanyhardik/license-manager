"""
Tests for the Active DFIA Report (backend/apps/license/views/active_dfia_report.py).

BL-LEDGER-02 regression coverage: this report used to read the cached
`LicenseBalance.balance_cif` column for both display (`balance_cif`,
`total_debits`, `wastage_cif`) and the `is_null` (>=200 / <200) filter.
That cache is only refreshed by a background task/manual "Update Balance"
trigger, and the reconciliation allocation functions
(`create_invoice_boe_allocation` etc.) never touch it -- so it can drift
from the true live balance. The view was switched to read the LIVE,
batched `LicenseBalanceCalculator.calculate_financial_balance_for_licenses()`
for both concerns, matching the convention already used by the License
List / Item Report / Item Pivot Report views.
"""
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

import pytest

from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
from apps.core.constants import DEBIT
from apps.core.models import CompanyModel, HeadSIONNormsModel, SionNormClassModel
from apps.license.models import LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel
from apps.license.services.balance_calculator import LicenseBalanceCalculator
from apps.reconciliation.services import allocation_service
from apps.trade.models import LicenseTrade, LicenseTradeLine


User = get_user_model()

ACTIVE_DFIA_URL_NAME = "license:licenses-active-dfia-report"


@pytest.fixture
def license_viewer_client(db):
    """The Active DFIA report is a reporting surface, not licence CRUD.

    ``LICENSE_VIEWER`` may read its tenant-scoped CRUD rows but must not use
    this cross-company report action.  It is intentionally exercised through
    the established report role below.
    """
    user = User.objects.create_user(
        username="active-dfia-viewer",
        email="active-dfia-viewer@example.com",
        password="RoleP@ssw0rd123",
    )
    group, _ = Group.objects.get_or_create(name="REPORT_VIEWER")
    user.groups.add(group)
    token = RefreshToken.for_user(user)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token.access_token}")
    return client


def _client_for(*, username, company=None, role=None, superuser=False):
    if superuser:
        user = User.objects.create_superuser(
            username=username,
            password="RoleP@ssw0rd123",
        )
    else:
        user = User.objects.create_user(
            username=username,
            password="RoleP@ssw0rd123",
        )
    if role:
        group, _ = Group.objects.get_or_create(name=role)
        user.groups.add(group)
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def dfia_masters(db):
    return {
        "parle": CompanyModel.objects.create(iec="5111111111", name="Parle DFIA Foods"),
    }


def _make_dfia_license(number, exporter, *, export_cif=Decimal("151.00"), balance=Decimal("0"), norm_class=None):
    license_obj = LicenseDetailsModel.objects.create(
        license_number=number,
        license_date=date.today() - timedelta(days=30),
        license_expiry_date=date.today() + timedelta(days=30),
        exporter=exporter,
    )
    LicenseExportItemModel.objects.create(
        license=license_obj,
        description="Export item",
        norm_class=norm_class,
        cif_fc=export_cif,
        cif_inr=export_cif * Decimal("84.5"),
    )
    LicenseImportItemsModel.objects.create(
        license=license_obj,
        serial_number=1,
        description="Import item",
        quantity=Decimal("10.000"),
        available_quantity=Decimal("10.000"),
    )
    license_obj.balance.balance_cif = balance
    license_obj.balance.save(update_fields=["balance_cif"])
    return license_obj


@pytest.mark.django_db
def test_active_dfia_report_balance_cif_uses_live_calc_not_cache(license_viewer_client, dfia_masters):
    license_obj = _make_dfia_license(
        "DFIA-LIVE-001", dfia_masters["parle"], export_cif=Decimal("151.00"), balance=Decimal("999.99"),
    )
    expected_live_balance = LicenseBalanceCalculator.calculate_financial_balance(license_obj)
    assert expected_live_balance == Decimal("151.00")
    assert license_obj.balance.balance_cif == Decimal("999.99")  # cache deliberately stale

    response = license_viewer_client.get(
        reverse(ACTIVE_DFIA_URL_NAME), {"exporter": dfia_masters["parle"].id, "is_null": "all"},
    )
    assert response.status_code == status.HTTP_200_OK
    licenses = response.data["groups"][0]["notifications"][0]["licenses"]
    row = next(r for r in licenses if r["id"] == license_obj.id)
    assert row["balance_cif"] == pytest.approx(float(expected_live_balance))
    assert row["total_debits"] == pytest.approx(0.0)
    assert row["wastage_cif"] == pytest.approx(float(expected_live_balance) * 0.10)


@pytest.mark.django_db
def test_active_dfia_report_balance_matches_live_calc_with_allocation(license_viewer_client, dfia_masters):
    """BL-LEDGER-02: displayed balance_cif must reflect a reconciliation
    allocation's effect even though `create_invoice_boe_allocation` never
    refreshes the cached column."""
    license_obj = _make_dfia_license(
        "DFIA-ALLOC-001", dfia_masters["parle"], export_cif=Decimal("151.00"), balance=Decimal("999.99"),
    )
    import_item = license_obj.import_license.first()

    boe = BillOfEntryModel.objects.create(
        company=dfia_masters["parle"], bill_of_entry_number="BOE-DFIA-ALLOC-001",
        bill_of_entry_date=date.today(), exchange_rate=Decimal("84.50"),
    )
    row = RowDetails.objects.create(
        bill_of_entry=boe, sr_number=import_item, transaction_type=DEBIT,
        cif_fc=Decimal("100.00"), cif_inr=Decimal("8450.00"), qty=Decimal("1.000"),
    )
    trade = LicenseTrade.objects.create(
        direction=LicenseTrade.DIR_SALE, from_company=dfia_masters["parle"],
        invoice_number="INV-DFIA-ALLOC-001", invoice_date=date.today(),
    )
    trade_line = LicenseTradeLine.objects.create(
        trade=trade, sr_number=import_item, description="Sale line",
        mode=LicenseTradeLine.MODE_CIF_INR, cif_fc=Decimal("100.00"),
        cif_inr=Decimal("8450.00"), qty_kg=Decimal("1.0000"),
    )
    allocation_service.create_invoice_boe_allocation(
        trade_line, row, qty=Decimal("0"), cif_fc=Decimal("100.00"),
        cif_inr=Decimal("8450.00"), user=None,
    )

    expected_live_balance = LicenseBalanceCalculator.calculate_financial_balance(license_obj)
    assert expected_live_balance == Decimal("51.00")

    response = license_viewer_client.get(
        reverse(ACTIVE_DFIA_URL_NAME), {"exporter": dfia_masters["parle"].id, "is_null": "all"},
    )
    assert response.status_code == status.HTTP_200_OK
    licenses = response.data["groups"][0]["notifications"][0]["licenses"]
    row_data = next(r for r in licenses if r["id"] == license_obj.id)
    assert row_data["balance_cif"] == pytest.approx(float(expected_live_balance))


@pytest.mark.django_db
def test_active_dfia_report_is_null_filter_ignores_stale_cache(license_viewer_client, dfia_masters):
    """`is_null=false` (default) must include/exclude licenses based on the
    LIVE balance, not the cached column -- deliberately set up so the
    cache alone would give the WRONG answer in each direction."""
    stale_low = _make_dfia_license(
        "DFIA-STALE-LOW-001", dfia_masters["parle"], export_cif=Decimal("300.00"), balance=Decimal("50.00"),
    )
    stale_high = _make_dfia_license(
        "DFIA-STALE-HIGH-001", dfia_masters["parle"], export_cif=Decimal("50.00"), balance=Decimal("500.00"),
    )

    response = license_viewer_client.get(
        reverse(ACTIVE_DFIA_URL_NAME), {"exporter": dfia_masters["parle"].id, "is_null": "false"},
    )
    assert response.status_code == status.HTTP_200_OK
    returned_ids = {
        lic["id"]
        for group in response.data["groups"]
        for notif in group["notifications"]
        for lic in notif["licenses"]
    }
    assert stale_low.id in returned_ids
    assert stale_high.id not in returned_ids


@pytest.mark.django_db
def test_active_dfia_report_empty_exporter_filter_has_stable_zero_summary(
    license_viewer_client, dfia_masters,
):
    """An empty valid filter result is a report, not an internal error."""
    other_exporter = CompanyModel.objects.create(
        iec="5222222222", name="Other DFIA Exporter",
    )
    _make_dfia_license("DFIA-OTHER-001", other_exporter, export_cif=Decimal("400.00"))

    response = license_viewer_client.get(
        reverse(ACTIVE_DFIA_URL_NAME),
        {"exporter": dfia_masters["parle"].id, "is_null": "all"},
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.data["groups"] == []
    assert response.data["grand_totals"] == {}
    assert response.data["summary"] == {
        "total_licenses": 0,
        "total_sion_norms": 0,
        "total_cif": 0,
        "balance_cif": 0,
    }


@pytest.mark.django_db
def test_active_dfia_report_rejects_invalid_exporter_filter(license_viewer_client):
    response = license_viewer_client.get(
        reverse(ACTIVE_DFIA_URL_NAME), {"exporter": "not-an-id"},
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data["exporter"] == "Invalid exporter ID."


@pytest.mark.django_db
def test_active_dfia_report_uses_report_permission_and_filtered_response_scope(dfia_masters):
    """Only documented report-capable roles may use this cross-company action.

    Report roles intentionally have reporting visibility across companies;
    the explicit exporter filter must still return only that exporter's rows.
    A licence viewer or trade viewer cannot infer licence data merely by
    knowing the report route or another company's exporter id.
    """
    selected = _make_dfia_license("DFIA-AUTH-SELECTED", dfia_masters["parle"])
    other_exporter = CompanyModel.objects.create(iec="5333333333", name="Other DFIA Exporter")
    other = _make_dfia_license("DFIA-AUTH-OTHER", other_exporter)
    buyer = CompanyModel.objects.create(iec="5444444444", name="DFIA Buyer")
    seller = CompanyModel.objects.create(iec="5555555555", name="DFIA Seller")
    unrelated = CompanyModel.objects.create(iec="5666666666", name="Unrelated Company")
    params = {"exporter": dfia_masters["parle"].id, "is_null": "all"}

    owner_client = _client_for(
        username="active-dfia-owner", company=dfia_masters["parle"], role="LICENSE_MANAGER",
    )
    buyer_client = _client_for(username="active-dfia-buyer", company=buyer, role="TRADE_MANAGER")
    seller_client = _client_for(username="active-dfia-seller", company=seller, role="TRADE_VIEWER")
    unrelated_client = _client_for(
        username="active-dfia-unrelated", company=unrelated, role="LICENSE_VIEWER",
    )
    admin_client = _client_for(username="active-dfia-admin", superuser=True)

    for client in (owner_client, buyer_client, admin_client):
        response = client.get(reverse(ACTIVE_DFIA_URL_NAME), params)
        assert response.status_code == status.HTTP_200_OK
        returned_numbers = {
            row["license_number"]
            for group in response.data["groups"]
            for notification in group["notifications"]
            for row in notification["licenses"]
        }
        assert returned_numbers == {selected.license_number}
        assert other.license_number not in str(response.data)

    for client in (seller_client, unrelated_client):
        response = client.get(reverse(ACTIVE_DFIA_URL_NAME), params)
        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert selected.license_number not in str(response.data)

    anonymous = APIClient().get(reverse(ACTIVE_DFIA_URL_NAME), params)
    assert anonymous.status_code in {status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN}
    assert selected.license_number not in str(anonymous.data)


@pytest.mark.django_db
def test_active_dfia_report_query_count_stays_flat(license_viewer_client, dfia_masters):
    """DEF-002 / BL-LEDGER-02: the report must not run a per-licence balance
    or per-cif calculation. Uses an E5 norm class so the real `get_per_cif`
    restriction branch (`_sum_for_group`) executes, not its early `None` return.
    """
    head = HeadSIONNormsModel.objects.create(name="QCOUNT head")
    e5 = SionNormClassModel.objects.create(head_norm=head, norm_class="E5", is_active=True)
    params = {"exporter": dfia_masters["parle"].id, "is_null": "all"}

    def count_queries():
        with CaptureQueriesContext(connection) as ctx:
            response = license_viewer_client.get(reverse(ACTIVE_DFIA_URL_NAME), params)
        assert response.status_code == status.HTTP_200_OK
        return len(ctx.captured_queries)

    for i in range(5):
        _make_dfia_license(f"DFIA-QCOUNT-{i:03d}", dfia_masters["parle"], norm_class=e5)
    small_query_count = count_queries()
    for i in range(5, 15):
        _make_dfia_license(f"DFIA-QCOUNT-{i:03d}", dfia_masters["parle"], norm_class=e5)
    larger_query_count = count_queries()

    # DEF-004: credit, grouped import summaries and restriction sums are preloaded in
    # one query each (services/report_preload.py), so nothing may scale per licence.
    per_license_budget = 0
    extra_licenses = 10
    assert larger_query_count <= small_query_count + extra_licenses * per_license_budget, (
        f"query count grew from {small_query_count} (5 licenses) to "
        f"{larger_query_count} (15 licenses): N+1 regression"
    )


PRICE_BASED_KEYS = {
    "vegetable_oil": {"rbd_cif", "pko_cif", "olive_cif", "pomace_cif"},
    "juice": {"cif"},
    "fruit_cocoa": {"cif"},
    "starch_1108": {"cif"},
    "milk_and_milk": {"cheese_cif", "swp_cif", "wpc_cif"},
}
PRICE_BASED_TOTALS = {
    "rbd_cif", "pko_cif", "olive_cif", "pomace_cif", "juice_cif",
    "fruit_cocoa_cif", "starch_1108_cif", "cheese_cif", "swp_cif", "wpc_cif",
}


@pytest.mark.django_db
def test_active_dfia_report_has_no_price_based_cif_but_keeps_quantities(license_viewer_client, dfia_masters):
    """DEF-003: ItemNameModel.unit_price is gone, so per-item CIF is removed (not faked as 0)."""
    license_obj = _make_dfia_license("DFIA-NOPRICE-001", dfia_masters["parle"], export_cif=Decimal("151.00"))
    response = license_viewer_client.get(
        reverse(ACTIVE_DFIA_URL_NAME), {"exporter": dfia_masters["parle"].id, "is_null": "all"},
    )
    assert response.status_code == status.HTTP_200_OK
    group = response.data["groups"][0]
    row = next(r for r in group["notifications"][0]["licenses"] if r["id"] == license_obj.id)
    for block, keys in PRICE_BASED_KEYS.items():
        assert not keys & set(row[block]), (block, keys & set(row[block]))
    totals = group["notifications"][0]["totals"]
    assert not PRICE_BASED_TOTALS & set(totals)

    # kept: quantities, debited quantities, hsn/description, balance-derived values
    assert {"rbd_qty", "rbd_debited_qty", "total_qty", "hsn_code", "description"} <= set(row["vegetable_oil"])
    assert {"qty", "debited_qty", "hsn_code", "description"} <= set(row["juice"])
    assert {"ff_qty", "df_qty", "ff_debited_qty", "df_debited_qty"} <= set(row["food_flavour"])
    assert {"cheese_qty", "swp_qty", "wpc_qty", "cheese_debited_qty"} <= set(row["milk_and_milk"])
    assert {"qty", "debited_qty"} <= set(row["fruit_cocoa"]) and {"qty"} <= set(row["starch_1108"])
    assert {"ten_percent_balance", "wastage_cif", "balance_cif", "total_cif", "total_debits"} <= set(row)
    assert {"rbd_qty", "juice_qty", "swp_qty", "ten_percent_balance", "wastage_cif"} <= set(totals)
