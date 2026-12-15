"""has_balance filter must follow the LIVE financial balance, not the cached
LicenseBalance.balance_cif (which goes stale when allotments/trades change)."""
import uuid
from datetime import datetime, timedelta
from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase

from apps.core.filtersets import LicenseFilterSet
from apps.core.models import CompanyModel
from apps.license.models import LicenseBalance, LicenseDetailsModel

CALC = "apps.license.services.balance_calculator.LicenseBalanceCalculator.calculate_financial_balance_for_licenses"


class HasBalanceFilterLiveTests(TestCase):
    def _lic(self, stored):
        company, _ = CompanyModel.objects.get_or_create(name="HB Co")
        lic = LicenseDetailsModel.objects.create(
            license_number="03" + str(uuid.uuid4().int)[:8],
            license_date=datetime.now().date(),
            license_expiry_date=datetime.now().date() + timedelta(days=365),
            exporter=company,
        )
        LicenseBalance.objects.update_or_create(license=lic, defaults={"balance_cif": Decimal(stored)})
        return lic

    def _ids(self, value, live):
        qs = LicenseDetailsModel.objects.all()
        with patch(CALC, return_value=live):
            out = LicenseFilterSet(queryset=qs).filter_has_balance(qs, "has_balance", value)
        return set(out.values_list("id", flat=True))

    def test_true_uses_live_not_stale_cache(self):
        stale_zero_live_positive = self._lic("0.00")
        stale_positive_live_zero = self._lic("500.00")
        live = {stale_zero_live_positive.id: Decimal("100.00"), stale_positive_live_zero.id: Decimal("0.00")}
        ids = self._ids(True, live)
        assert stale_zero_live_positive.id in ids
        assert stale_positive_live_zero.id not in ids

    def test_false_uses_live_not_stale_cache(self):
        a = self._lic("0.00")
        b = self._lic("500.00")
        live = {a.id: Decimal("100.00"), b.id: Decimal("0.00")}
        ids = self._ids(False, live)
        assert b.id in ids
        assert a.id not in ids
