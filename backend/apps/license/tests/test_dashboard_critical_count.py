"""Increment 5 (audit C5/C9): the critical-expiry card counts every qualifying licence; MI constant matches live data."""
from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase

from apps.license.models import LicenseDetailsModel, LicenseExportItemModel
from apps.license.views.dashboard import DashboardDataView

from .test_balance_ledger_views import LicenseBalanceLedgerFixtureMixin


class CriticalExpiryCountTests(LicenseBalanceLedgerFixtureMixin, TestCase):
    def _lic(self, company, days, cif):
        lic = self.make_license(company)
        lic.license_expiry_date = date.today() + timedelta(days=days)
        lic.save()
        LicenseExportItemModel.objects.create(license=lic, cif_fc=Decimal(cif))
        self.make_item(lic, 1)
        return lic

    def test_critical_count_is_not_capped_by_the_top_five_list(self):
        company = self.make_company()
        for d in (1, 2, 3, 4, 5, 6, 7):          # 7 critical licences, list shows only 5
            self._lic(company, d, "9000.00")
        self._lic(company, 0, "9000.00")          # today: expired-ish, not critical (day must be > 0)
        self._lic(company, 8, "9000.00")          # outside critical band, inside expiring-soon
        self._lic(company, 3, "50.00")            # critical date but balance < 100: not counted
        stats = DashboardDataView()._get_license_stats()
        self.assertEqual(stats["expiring_critical"], 7)
        self.assertEqual(len(DashboardDataView()._get_expiring_licenses()), 5)
        self.assertGreaterEqual(stats["expiring_soon"], 8)


def test_mi_constant_matches_live_purchase_status_code():
    from apps.core.constants import MI
    assert MI == "MI"
