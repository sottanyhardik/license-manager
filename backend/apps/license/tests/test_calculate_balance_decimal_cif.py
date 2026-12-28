"""CIF terms in the stored-balance writer are Decimal end to end (no float), quantized HALF_UP at 2 dp.

BUSINESS-RULE CHANGE (owner-requested 2026-12-28): `calculate_balance.py` summed CIF as float and rounded with
binary `round()`. Values for 2-dp sources are unchanged; the half-cent case now follows the project rule
(Decimal ROUND_HALF_UP) and the change check compares Decimals.
"""
from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase

from apps.core.scripts import calculate_balance as writer
from apps.license.models import LicenseImportItemsModel
from apps.license.tests.test_quantity_parity import QuantityFixtureMixin

D = Decimal


class CalculateBalanceDecimalCifTests(QuantityFixtureMixin, TestCase):
    def setUp(self):
        self.company = self.make_company()
        self.lic = self.make_license(self.company)

    def _both_paths(self, item):
        sql_item = LicenseImportItemsModel.objects.get(pk=item.pk)
        pre_item = LicenseImportItemsModel.objects.prefetch_related("item_details").get(pk=item.pk)
        return writer._get_aggregated_values(sql_item), writer._get_aggregated_values(pre_item)

    def test_cif_aggregates_are_decimal_on_both_paths_and_equal(self):
        item = self.make_item(self.lic, "1000.000")
        self.debit(self.make_boe(self.company), item, "10.000", cif="0.10")
        self.debit(self.make_boe(self.company), item, "10.000", cif="0.20")
        self.allot(self.company, item, "5.000")
        sql, pre = self._both_paths(item)
        for agg in (sql, pre):
            for key in ("debited_value", "allotted_value", "aro_value"):
                self.assertIsInstance(agg[key], Decimal, key)
        self.assertEqual(sql, pre)
        self.assertEqual(sql["debited_value"], D("0.30"))  # float 0.1 + 0.2 = 0.30000000000000004

    def test_large_cif_sum_is_exact(self):
        item = self.make_item(self.lic, "1000.000")
        for cif in ("12345678.30", "0.01", "0.01"):
            self.debit(self.make_boe(self.company), item, "1.000", cif=cif)
        sql, _ = self._both_paths(item)
        self.assertEqual(writer.calculate_debited_value(item, sql), D("12345678.32"))

    def test_half_cent_rounds_half_up(self):
        # Old float path: round(0.015, 2) == 0.01 and round(1.005, 2) == 1.0 (binary representation).
        for raw, expected in ((D("0.015"), D("0.02")), (D("1.005"), D("1.01"))):
            agg = {"debited_value": raw, "aro_value": D("0"), "allotted_value": raw}
            self.assertEqual(writer.calculate_debited_value(None, agg), expected)
            self.assertEqual(writer.calculate_allotted_value(None, agg), expected)
        self.assertIsInstance(writer.calculate_debited_value(None, agg), Decimal)

    def test_three_decimal_ledger_cif_is_stored_half_up(self):
        # RowDetails.cif_fc has 3 dp (ledger imports are not limited to 2 dp).
        item = self.make_item(self.lic, "1000.000")
        self.debit(self.make_boe(self.company), item, "1.000", cif="0.015")
        item = LicenseImportItemsModel.objects.get(pk=item.pk)
        writer.update_balance_values(item)
        self.assertEqual(self.stored(item).debited_value, D("0.02"))  # float round gave 0.01

    def test_stored_values_exact_and_unchanged_values_do_not_resave(self):
        item = self.make_item(self.lic, "1000.000")
        self.debit(self.make_boe(self.company), item, "10.000", cif="0.10")
        self.debit(self.make_boe(self.company), item, "10.000", cif="0.20")
        item = LicenseImportItemsModel.objects.get(pk=item.pk)
        writer.update_balance_values(item)
        self.assertEqual(self.stored(item).debited_value, D("0.30"))
        again = LicenseImportItemsModel.objects.get(pk=item.pk)
        with patch.object(LicenseImportItemsModel, "save") as save:
            writer.update_balance_values(again)
        save.assert_not_called()
