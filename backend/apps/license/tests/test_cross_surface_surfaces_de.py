"""Cross-surface D-D / D-E / D-F / N1-N4 (owner 2026-11-20) — Item Report, pivot selection, Customs Ledger PDF data."""
from datetime import date, timedelta
from decimal import Decimal

import pytest

from apps.core.models import CompanyModel  # noqa: F401
from apps.license.models import LicenseExportItemModel, LicenseImportItemsModel
from apps.license.services.custom_ledger_pdf import _normalise_unit, _qty, get_custom_ledger_data
from apps.license.services.item_pivot_selection import select_pivot_licenses
from apps.license.tests.test_item_report_view import (  # noqa: F401 — pytest fixtures
    REPORT_URL, _make_import_item, _make_license, item_report_masters, report_viewer_client,
)

D = Decimal


def _get(client, **params):
    response = client.get(REPORT_URL, {"license_status": "all", **params})
    assert response.status_code == 200, response.content
    return response.json()


@pytest.mark.django_db
def test_item_report_shows_live_values_not_stored_cache(report_viewer_client, item_report_masters):
    m = item_report_masters
    lic = _make_license("XS-LIVE-1", m["parle"])
    LicenseExportItemModel.objects.create(license=lic, description="exp", cif_fc=D("1000"))
    # Stored cache is deliberately stale (9999 / 1); live: no override -> licence balance 1000, qty 100.000.
    item = _make_import_item(lic, m["hs_code"], available_value=D("9999.00"), available_quantity=D("1.000"),
                             quantity=D("100.000"))
    data = _get(report_viewer_client, min_balance=0)
    row = next(r for r in data["items"] if r["id"] == item.pk)
    assert row["available_balance"] == 1000.0  # D-D / D-A (owner 2026-11-20)
    assert row["available_quantity"] == 100.0  # D-F
    assert data["min_balance_basis"] == "item_available_value"


@pytest.mark.django_db
def test_item_report_min_balance_filters_live_item_value(report_viewer_client, item_report_masters):
    m = item_report_masters
    lic = _make_license("XS-LIVE-2", m["parle"])
    LicenseExportItemModel.objects.create(license=lic, description="exp", cif_fc=D("300"))
    item = _make_import_item(lic, m["hs_code"], available_value=D("99999.00"))  # stale high cache
    ids = lambda **kw: {r["id"] for r in _get(report_viewer_client, **kw)["items"]}
    assert item.pk not in ids(min_balance=500)  # live value is 300 (D-A cap), stale cache ignored
    assert item.pk in ids(min_balance=200)


@pytest.mark.django_db
def test_item_report_unassigned_purchase_status_sentinel(report_viewer_client, item_report_masters):
    m = item_report_masters
    lic = _make_license("XS-UNASSIGNED", m["parle"])
    LicenseExportItemModel.objects.create(license=lic, description="exp", cif_fc=D("1000"))
    item = _make_import_item(lic, m["hs_code"])
    assert lic.purchase_status_id is None
    got = {r["id"] for r in _get(report_viewer_client, min_balance=0, purchase_status="UNASSIGNED")["items"]}
    assert item.pk in got
    got = {r["id"] for r in _get(report_viewer_client, min_balance=0, purchase_status="GE")["items"]}
    assert item.pk not in got


@pytest.mark.django_db
def test_pivot_selection_includes_unassigned_by_default_and_via_sentinel(item_report_masters):
    m = item_report_masters
    lic = _make_license("XS-PIVOT-NULL", m["parle"])
    LicenseExportItemModel.objects.create(license=lic, description="exp", cif_fc=D("1000"))
    assert lic.purchase_status_id is None
    default = select_pivot_licenses(min_balance=0, license_status="all")
    assert lic.pk in {x.pk for x in default}
    only_unassigned = select_pivot_licenses(min_balance=0, license_status="all", purchase_status="UNASSIGNED")
    assert lic.pk in {x.pk for x in only_unassigned}
    explicit_ge = select_pivot_licenses(min_balance=0, license_status="all", purchase_status="GE")
    assert lic.pk not in {x.pk for x in explicit_ge}


def test_pdf_helpers_qty_3dp_and_kg_units():
    assert _qty("12.5") == "12.500"
    assert {_normalise_unit(u) for u in ("KG", "Kgs", "kg.", " kilograms ")} == {"kg"}
    assert _normalise_unit("MTR") == "MTR"
    assert _normalise_unit(None) == "—"


@pytest.mark.django_db
def test_custom_ledger_data_uses_live_values_and_real_reconciliation(item_report_masters):
    m = item_report_masters
    lic = _make_license("XS-PDF-1", m["parle"])
    LicenseExportItemModel.objects.create(license=lic, description="exp", cif_fc=D("1000"))
    item = _make_import_item(lic, m["hs_code"], available_value=D("1.00"), available_quantity=D("1.000"),
                             quantity=D("100.000"))
    LicenseImportItemsModel.objects.filter(pk=item.pk).update(unit="KGS")
    data = get_custom_ledger_data(lic)
    row = data["items"][0]
    assert row["balance_cif"] == D("1000.00")  # D-A: licence balance, not the stale stored column
    assert row["available"] == D("100.000")  # D-F live qty
    assert isinstance(row["debited_cif"], Decimal)
    assert row["unit"] == "kg" and list(data["unit_totals"]) == ["kg"]  # N4
    assert data["total_cif"] == D("1000.00")  # RC14: calculate_credit
    assert data["reconciled"] is True
    assert data["actual_debited_cif"] == data["boe_debit_cif"] + data["allotment_cif"]
