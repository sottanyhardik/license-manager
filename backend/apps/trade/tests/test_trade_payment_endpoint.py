"""DEF-005: the standalone /api/payments/ endpoint must create against a trade (never 500)."""
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from rest_framework.test import APIClient

from apps.trade.models import LicenseTradePayment

URL = "/api/payments/"


def _client(role):
    user = get_user_model().objects.create_user(username=f"pay-{role or 'norole'}", password="x")
    if role:
        user.groups.add(Group.objects.get_or_create(name=role)[0])
    client = APIClient(raise_request_exception=False)
    client.force_authenticate(user)
    return client


@pytest.mark.django_db
class TestTradePaymentEndpoint:
    def test_valid_create_persists_against_the_trade(self, test_trade):
        r = _client("TRADE_MANAGER").post(
            URL, {"trade": test_trade.id, "date": "2026-12-01", "amount": "5.25", "note": "x"}, format="json")
        assert r.status_code == 201, r.data
        pay = LicenseTradePayment.objects.get(trade=test_trade)
        assert (pay.amount, pay.note) == (Decimal("5.25"), "x")
        assert r.data["trade"] == test_trade.id

    @pytest.mark.parametrize("body, field", [
        ({}, "trade"),
        ({"trade": 999999999, "amount": "1.00"}, "trade"),
        ({"trade": "abc", "amount": "1.00"}, "trade"),
    ])
    def test_invalid_trade_is_400_not_500(self, test_trade, body, field):
        r = _client("TRADE_MANAGER").post(URL, body, format="json")
        assert r.status_code == 400 and field in r.data
        assert LicenseTradePayment.objects.count() == 0

    def test_bad_amount_is_400(self, test_trade):
        r = _client("TRADE_MANAGER").post(URL, {"trade": test_trade.id, "amount": "abc"}, format="json")
        assert r.status_code == 400 and "amount" in r.data

    @pytest.mark.parametrize("role", ["TRADE_VIEWER", "LICENSE_MANAGER", None])
    def test_create_still_forbidden_without_trade_manager(self, test_trade, role):
        r = _client(role).post(URL, {"trade": test_trade.id, "amount": "1.00"}, format="json")
        assert r.status_code == 403
        assert LicenseTradePayment.objects.count() == 0

    def test_read_update_delete_unchanged(self, test_trade):
        c = _client("TRADE_MANAGER")
        pay = LicenseTradePayment.objects.create(trade=test_trade, amount=Decimal("10.00"), note="n")
        assert c.get(f"{URL}{pay.id}/").status_code == 200
        assert c.patch(f"{URL}{pay.id}/", {"amount": "11.00"}, format="json").status_code == 200
        pay.refresh_from_db()
        assert pay.amount == Decimal("11.00") and pay.trade_id == test_trade.id
        assert c.delete(f"{URL}{pay.id}/").status_code == 204

    def test_patch_and_put_cannot_move_a_payment_to_another_trade(self, test_trade):
        from apps.trade.models import LicenseTrade
        other = LicenseTrade.objects.create(
            direction=test_trade.direction, license_type=test_trade.license_type,
            from_company=test_trade.from_company, to_company=test_trade.to_company,
            invoice_number="OTHER-1", invoice_date=test_trade.invoice_date, total_amount=Decimal("1.00"))
        c = _client("TRADE_MANAGER")
        pay = LicenseTradePayment.objects.create(trade=test_trade, amount=Decimal("10.00"), note="n")
        assert c.patch(f"{URL}{pay.id}/", {"trade": other.id, "amount": "12.00"}, format="json").status_code == 200
        assert c.put(f"{URL}{pay.id}/", {"trade": other.id, "date": "2026-12-01", "amount": "13.00"}, format="json").status_code == 200
        pay.refresh_from_db()
        assert pay.trade_id == test_trade.id and pay.amount == Decimal("13.00")

    @pytest.mark.parametrize("amount", ["1.005", "1e400", ""])
    def test_malformed_amounts_are_400(self, test_trade, amount):
        r = _client("TRADE_MANAGER").post(URL, {"trade": test_trade.id, "amount": amount}, format="json")
        assert r.status_code == 400 and "amount" in r.data

    def test_anonymous_and_viewer_reads(self, test_trade):
        assert APIClient().post(URL, {"trade": test_trade.id}, format="json").status_code in (401, 403)
        assert APIClient().get(URL).status_code in (401, 403)
        assert _client("TRADE_VIEWER").get(URL).status_code == 200
