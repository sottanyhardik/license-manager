"""BOE form prefill from an allotment: CIF INR is computed in Decimal (no float), 2 dp HALF_UP.

BUSINESS-RULE CHANGE (owner-requested 2026-12-28): `fetch_allotment_item_details` multiplied floats and returned the
unrounded product (e.g. 3.3000000000000003). The response keeps plain JSON numbers (no API shape change).
"""
from decimal import Decimal

from django.test import TestCase

from apps.allotment.models import AllotmentItems, AllotmentModel
from apps.bill_of_entry.services.boe_service import fetch_allotment_item_details
from apps.license.tests.test_quantity_parity import QuantityFixtureMixin

D = Decimal


class AllotmentPrefillDecimalTests(QuantityFixtureMixin, TestCase):
    def setUp(self):
        self.company = self.make_company()
        self.lic = self.make_license(self.company)
        self.item = self.make_item(self.lic, "100.000")

    def _prefill(self, rate, cif_fc, cif_inr="0"):
        allotment = AllotmentModel.objects.create(
            company=self.company, item_name="Prefill", type="AT", exchange_rate=D(rate))
        AllotmentItems.objects.create(
            allotment=allotment, item=self.item, qty=D("5.000"), cif_fc=D(cif_fc), cif_inr=D(cif_inr))
        return fetch_allotment_item_details(allotment.pk)

    def test_derived_cif_inr_is_exact_not_float_product(self):
        row = self._prefill(rate="3", cif_fc="1.10")["item_details"][0]
        self.assertEqual(row["cif_inr"], 3.3)  # float 1.1 * 3.0 == 3.3000000000000003

    def test_derived_cif_inr_is_rounded_half_up_to_2dp(self):
        row = self._prefill(rate="0.5", cif_fc="0.03")["item_details"][0]  # 0.015
        self.assertEqual(row["cif_inr"], 0.02)  # float gives 0.015 unrounded

    def test_stored_cif_inr_is_returned_as_is(self):
        row = self._prefill(rate="84.5", cif_fc="100.00", cif_inr="8450.00")["item_details"][0]
        self.assertEqual((row["cif_fc"], row["cif_inr"]), (100.0, 8450.0))

    def test_zero_cif_allotment_item_does_not_crash_the_form_prefill(self):
        # The old "licence-item unit price" fallback read a non-existent attribute and raised AttributeError (HTTP 500).
        row = self._prefill(rate="2", cif_fc="0")["item_details"][0]
        self.assertEqual((row["cif_fc"], row["cif_inr"]), (0.0, 0.0))

    def test_response_numbers_stay_json_numbers(self):
        data = self._prefill(rate="84.5", cif_fc="100.00")
        row = data["item_details"][0]
        for value in (data["exchange_rate"], row["cif_fc"], row["cif_inr"], row["qty"]):
            self.assertIsInstance(value, float)
        self.assertEqual(row["cif_inr"], 8450.0)
