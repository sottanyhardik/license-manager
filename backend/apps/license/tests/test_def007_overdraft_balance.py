"""DEF-007: an overdrawn licence (BOE debit > credit) reports a NEGATIVE balance.

Worked example: credit 1000.00, one BOE debit 1500.00 => balance -500.00.
Availability for NEW allotments/allocations stays clamped at 0.
"""
from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from apps.license.models import LicenseExportItemModel
from apps.license.services.balance_calculator import LicenseBalanceCalculator as LBC
from apps.license.services.condition_pool import available_value_bulk_map
from apps.license.services.license_balance_ledger_builder import LicenseBalanceLedgerBuilder
from apps.license.signals import update_license_flags
from apps.license.tests.test_balance_ledger_views import LicenseBalanceLedgerFixtureMixin

NEG = Decimal("-500.00")


class OverdraftBalanceTests(LicenseBalanceLedgerFixtureMixin, TestCase):
    def setUp(self):
        self.company = self.make_company()
        self.lic = self.make_license(self.company)
        LicenseExportItemModel.objects.create(license=self.lic, cif_fc=Decimal("1000.00"))
        self.item = self.make_item(self.lic, 1)
        self.boe = self.make_boe(self.company)
        self.make_debit_row(self.boe, self.item, cif_fc=Decimal("1500.00"))

    def test_single_and_batched_engines_are_negative_and_consistent(self):
        i = self.lic.pk
        self.assertEqual(LBC.calculate_balance(self.lic), NEG)
        self.assertEqual(LBC.calculate_customs_balance(self.lic), NEG)
        self.assertEqual(LBC.calculate_financial_balance(self.lic), NEG)
        self.assertEqual(LBC.calculate_balance_for_licenses([i])[i], NEG)
        self.assertEqual(LBC.calculate_customs_balance_for_licenses([i])[i], NEG)
        self.assertEqual(LBC.calculate_financial_balance_for_licenses([i])[i], NEG)
        self.assertEqual(LBC.calculate_all_components(self.lic)["balance"], NEG)
        self.assertEqual(self.lic.get_balance_cif, NEG)

    def test_cached_balance_and_null_flag(self):
        update_license_flags(self.lic)
        self.lic.balance.refresh_from_db()
        self.lic.flags.refresh_from_db()
        self.assertEqual(self.lic.balance.balance_cif, NEG)
        self.assertTrue(self.lic.flags.is_null)  # negative counts as < threshold

    def test_availability_for_new_allocations_never_negative(self):
        self.assertEqual(self.item.available_value_calculated, Decimal("0.00"))
        self.assertEqual(available_value_bulk_map([self.item])[self.item.id], Decimal("0.00"))
        self.assertEqual(available_value_bulk_map([self.item], apply_pool=False)[self.item.id], Decimal("0.00"))

    def test_restriction_budget_helpers_never_negative(self):
        self.assertGreaterEqual(self.lic.cif_value_balance_glass["balance_cif"], 0)

    def test_ledgers_show_negative_and_match_engine(self):
        for built in (LicenseBalanceLedgerBuilder.build_financial_ledger(self.lic),
                      LicenseBalanceLedgerBuilder.build_customs_ledger(self.lic)):
            final = built[0][-1]
            self.assertEqual(final["running_balance"], NEG)
            self.assertFalse(final["mismatched"])

    def test_license_detail_and_list_api_show_negative(self):
        client = APIClient()
        client.force_authenticate(user=self.make_superuser())
        detail = client.get(f"/api/licenses/{self.lic.pk}/")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(Decimal(str(detail.data["balance_cif"])), NEG)
        self.assertEqual(Decimal(str(detail.data["get_balance_cif"])), NEG)
        lst = client.get("/api/licenses/", {"license_number": self.lic.license_number})
        self.assertEqual(lst.status_code, 200)
        row = (lst.data.get("results") or lst.data)[0]
        self.assertEqual(Decimal(str(row["balance_cif"])), NEG)
        self.assertEqual(Decimal(str(row["get_balance_cif"])), NEG)

    def test_balance_range_filter_and_has_balance(self):
        from apps.core.filtersets import LicenseFilterSet
        from apps.license.models import LicenseDetailsModel
        update_license_flags(self.lic)  # refresh the cached balance the range filter reads
        qs = LicenseDetailsModel.objects.all()

        def ids(**params):
            return set(LicenseFilterSet(params, queryset=qs).qs.values_list("pk", flat=True))

        self.assertNotIn(self.lic.pk, ids(has_balance="true"))
        self.assertIn(self.lic.pk, ids(has_balance="false"))
        self.assertIn(self.lic.pk, ids(balance_cif_max="0"))
        self.assertIn(self.lic.pk, ids(balance_cif_min="-600", balance_cif_max="-400"))
