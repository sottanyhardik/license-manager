"""DEF-009: line amount_inr is always derived server-side from the mode formula."""
from datetime import date
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from apps.license.models import LicenseDetailsModel, LicenseImportItemsModel
from apps.trade.models import IncentiveTradeLine, LicenseTrade, LicenseTradeLine

pytestmark = pytest.mark.django_db
URL = "/api/trades/"


@pytest.fixture
def client(admin_user):
    c = APIClient()
    c.force_authenticate(admin_user)
    return c


@pytest.fixture
def item(db):
    lic = LicenseDetailsModel.objects.create(license_number="DEF009-LIC", individual_item_cif_override=True)
    return LicenseImportItemsModel.objects.create(
        license=lic, serial_number=1, quantity=Decimal("1000.000"),
        available_quantity=Decimal("1000.000"), cif_fc=Decimal("100000.00"),
    )


def _payload(test_company, test_company_2, line, **extra):
    return {
        "direction": "PURCHASE", "license_type": "DFIA",
        "from_company": test_company.pk, "to_company": test_company_2.pk,
        "invoice_number": "DEF009/1", "invoice_date": date(2026, 8, 25).isoformat(),
        "lines": [line], **extra,
    }


def _create(client, test_company, test_company_2, line, **extra):
    r = client.post(URL, _payload(test_company, test_company_2, line, **extra), format="json")
    assert r.status_code == 201, r.data
    return r.data


@pytest.mark.parametrize("line,expected", [
    ({"mode": "QTY", "qty_kg": "10", "rate_inr_per_kg": "10"}, "100.00"),
    ({"mode": "CIF_INR", "cif_inr": "1000", "pct": "12.5"}, "125.00"),
    ({"mode": "FOB_INR", "fob_inr": "2000", "pct": "7.5"}, "150.00"),
    ({"mode": "QTY", "qty_kg": "0", "rate_inr_per_kg": "10"}, "0.00"),
])
def test_create_ignores_client_amount(client, test_company, test_company_2, item, line, expected):
    data = _create(client, test_company, test_company_2, {**line, "sr_number": item.pk, "amount_inr": "5"})
    assert data["lines"][0]["amount_inr"] == expected
    assert Decimal(data["subtotal_amount"]) == Decimal(expected)
    assert data["lines"][0]["computed_amount"] == float(expected)


def test_totals_follow_recomputed_lines(client, test_company, test_company_2, item):
    data = _create(client, test_company, test_company_2,
                   {"sr_number": item.pk, "mode": "QTY", "qty_kg": "10", "rate_inr_per_kg": "10.55", "amount_inr": "5"})
    # q2(10.0000) * q2(10.55) = 105.50 -> roundoff to 106
    assert data["subtotal_amount"] == "105.50"
    assert data["roundoff"] == "0.50"
    assert data["total_amount"] == "106.00"


def test_patch_ignores_client_amount_and_partial_patch_recomputes(client, test_company, test_company_2, item):
    data = _create(client, test_company, test_company_2,
                   {"sr_number": item.pk, "mode": "QTY", "qty_kg": "10", "rate_inr_per_kg": "10"})
    line = data["lines"][0]
    r = client.patch(f"{URL}{data['id']}/", {"lines": [{"id": line["id"], "amount_inr": "5"}]}, format="json")
    assert r.status_code == 200, r.data
    assert r.data["lines"][0]["amount_inr"] == "100.00"

    r = client.patch(f"{URL}{data['id']}/", {"lines": [{"id": line["id"], "qty_kg": "20", "amount_inr": "1"}]}, format="json")
    assert r.status_code == 200, r.data
    assert r.data["lines"][0]["amount_inr"] == "200.00"
    assert r.data["subtotal_amount"] == "200.00"

    r = client.patch(f"{URL}{data['id']}/", {"lines": [{"id": line["id"], "rate_inr_per_kg": "3"}]}, format="json")
    assert r.data["lines"][0]["amount_inr"] == "60.00"
    assert LicenseTrade.objects.get(pk=data["id"]).total_amount == Decimal("60.00")


def test_paired_counterpart_carries_recomputed_amount(client, test_company, test_company_2, item):
    data = _create(client, test_company, test_company_2,
                   {"sr_number": item.pk, "mode": "QTY", "qty_kg": "10", "rate_inr_per_kg": "10", "amount_inr": "5"},
                   auto_create_paired=True)
    trade = LicenseTrade.objects.get(pk=data["id"])
    assert trade.counterpart_id
    cp = trade.counterpart.lines.get()
    assert cp.amount_inr == Decimal("100.00")
    assert trade.counterpart.subtotal_amount == Decimal("100.00")

    line = trade.lines.get()
    r = client.patch(f"{URL}{trade.pk}/", {"lines": [{"id": line.pk, "qty_kg": "30", "amount_inr": "1"}]}, format="json")
    assert r.status_code == 200, r.data
    cp = LicenseTrade.objects.get(pk=trade.counterpart_id).lines.get()
    assert cp.amount_inr == Decimal("300.00")


def test_model_save_always_recomputes(item, test_company, test_company_2):
    t = LicenseTrade.objects.create(direction="PURCHASE", from_company=test_company, to_company=test_company_2,
                                    invoice_number="DEF009/M", invoice_date=date(2026, 8, 25))
    ln = LicenseTradeLine.objects.create(trade=t, sr_number=item, mode="CIF_INR", cif_inr=Decimal("333.33"),
                                         pct=Decimal("1.5"), amount_inr=Decimal("999"))
    assert ln.amount_inr == ln.compute_amount() == Decimal("5.00")  # 4.99995 -> 5.00 (ROUND_HALF_UP)


def test_incentive_line_save_recomputes(test_company, test_company_2, test_port):
    from apps.license.models import IncentiveLicense
    lic = IncentiveLicense.objects.create(
        license_type="RODTEP", license_number="R-DEF009", license_date=date(2026, 1, 1),
        license_expiry_date=date(2028, 1, 1), exporter=test_company, port_code=test_port,
        license_value=Decimal("1000"),
    )
    t = LicenseTrade.objects.create(direction="PURCHASE", license_type="INCENTIVE", from_company=test_company,
                                    to_company=test_company_2, invoice_number="DEF009/I", invoice_date=date(2026, 8, 25))
    ln = IncentiveTradeLine.objects.create(trade=t, incentive_license=lic, license_value=Decimal("1000"),
                                           rate_pct=Decimal("2.5"), amount_inr=Decimal("9"))
    assert ln.amount_inr == Decimal("25.00")
    t.refresh_from_db()
    assert t.subtotal_amount == Decimal("25.00")


def test_three_decimal_rate_is_billed_exactly():
    """The rate is stored to 3 d.p., so qty x rate must use all 3 (was rounded to 2 before multiplying)."""
    from decimal import Decimal
    from apps.trade.models import LicenseTradeLine

    def amount(qty, rate):
        return LicenseTradeLine(mode=LicenseTradeLine.MODE_QTY, qty_kg=Decimal(qty), rate_inr_per_kg=Decimal(rate)).compute_amount()

    assert amount("1000", "10.555") == Decimal("10555.00")  # was 10560.00
    assert amount("1778", "6.912") == Decimal("12289.54")   # was 12285.98
    assert amount("10", "10") == Decimal("100.00")
