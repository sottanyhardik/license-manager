"""Increment 3: the individual-mode CIF ceiling is re-checked under lock at save time (check-then-act race)."""
from datetime import date
from decimal import Decimal

from django.test import TestCase
from rest_framework.exceptions import ValidationError

from apps.bill_of_entry.models import RowDetails
from apps.bill_of_entry.serializers import BillOfEntrySerializer
from apps.bill_of_entry.tests.test_boe_hide_service import BoeHideServiceFixtureMixin
from apps.license.models import LicenseExportItemModel


class BoeConcurrentDebitCeilingTests(BoeHideServiceFixtureMixin, TestCase):
    def setUp(self):
        self.company = self.make_company()
        lic = self.make_license(self.company)
        lic.individual_item_cif_override = True
        lic.save(update_fields=["individual_item_cif_override"])
        LicenseExportItemModel.objects.create(license=lic, cif_fc=Decimal("1000"))
        self.item = self.make_item(lic)
        self.item.cif_fc = Decimal("100.00")
        self.item.save(update_fields=["cif_fc"])

    def _serializer(self, number, cif_fc):
        return BillOfEntrySerializer(data={
            "company": self.company.pk, "bill_of_entry_number": number, "bill_of_entry_date": date(2027, 1, 1).isoformat(),
            "exchange_rate": "84.50",
            "item_details": [{"sr_number": self.item.pk, "transaction_type": "D", "cif_inr": str(Decimal(cif_fc) * 84), "cif_fc": cif_fc, "qty": "1.000"}],
        })

    def test_second_request_is_refused_when_competitor_consumed_the_balance(self):
        a, b = self._serializer("8880001", "60.00"), self._serializer("8880002", "60.00")
        assert a.is_valid(), a.errors
        assert b.is_valid(), b.errors  # both pass validation: each sees 100 available
        a.save()
        with self.assertRaises(ValidationError):
            b.save()
        debited = sum(r.cif_fc for r in RowDetails.objects.filter(sr_number=self.item, transaction_type="D"))
        assert debited == Decimal("60.00")

    def test_update_is_refused_when_competitor_consumed_the_balance(self):
        boe_a, boe_b = self.make_boe(self.company, "8880101"), self.make_boe(self.company, "8880102")
        self.make_debit_row(boe_a, self.item, Decimal("10.00"))
        row_b = self.make_debit_row(boe_b, self.item, Decimal("10.00"))
        s = BillOfEntrySerializer(boe_b, partial=True, data={"item_details": [{
            "id": row_b.pk, "sr_number": self.item.pk, "transaction_type": "D",
            "cif_inr": "5880.00", "cif_fc": "70.00", "qty": "1.000"}]})
        assert s.is_valid(), s.errors  # ledger 20/100 -> 80 available, 70 fits
        self.make_debit_row(self.make_boe(self.company, "8880103"), self.item, Decimal("50.00"))  # competitor commits
        with self.assertRaises(ValidationError):
            s.save()
        row_b.refresh_from_db()
        assert row_b.cif_fc == Decimal("10.00")

    def test_update_within_ceiling_still_saves(self):
        boe = self.make_boe(self.company, "8880201")
        row = self.make_debit_row(boe, self.item, Decimal("10.00"))
        s = BillOfEntrySerializer(boe, partial=True, data={"item_details": [{
            "id": row.pk, "sr_number": self.item.pk, "transaction_type": "D",
            "cif_inr": "7560.00", "cif_fc": "90.00", "qty": "1.000"}]})
        assert s.is_valid(), s.errors
        s.save()
        row.refresh_from_db()
        assert row.cif_fc == Decimal("90.00")
