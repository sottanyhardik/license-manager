"""Increment 3: BOE create never silently rewrites/duplicates and never 500s on the (number, date) unique key."""
from datetime import date
from decimal import Decimal

from django.test import TestCase

from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
from apps.bill_of_entry.serializers import BillOfEntrySerializer
from apps.bill_of_entry.tests.test_boe_hide_service import BoeHideServiceFixtureMixin


class BoeCreateIntegrityTests(BoeHideServiceFixtureMixin, TestCase):
    def setUp(self):
        self.company = self.make_company()
        self.item = self.make_item(self.make_license(self.company))

    def _payload(self):
        return {
            "company": self.company.pk, "bill_of_entry_number": "7770001", "bill_of_entry_date": date(2027, 1, 1).isoformat(),
            "exchange_rate": "84.50",
            "item_details": [{"sr_number": self.item.pk, "transaction_type": "D", "cif_inr": "8450.00", "cif_fc": "100.00", "qty": "10.000"}],
        }

    def _valid(self):
        s = BillOfEntrySerializer(data=self._payload())
        return s, s.is_valid()

    def test_api_rejects_duplicate_number_and_date(self):
        s, ok = self._valid()
        assert ok, s.errors
        s.save()
        s2, ok2 = self._valid()
        assert not ok2 and "non_field_errors" in s2.errors
        assert RowDetails.objects.filter(transaction_type="D").count() == 1

    def test_replayed_create_is_idempotent_even_if_validator_is_bypassed(self):
        # Race path: two requests both passed validation before either committed.
        s, ok = self._valid()
        assert ok, s.errors
        first = s.create(dict(s.validated_data) | {"item_details": [dict(r) for r in s.validated_data["item_details"]]})
        second = s.create(dict(s.validated_data) | {"item_details": [dict(r) for r in s.validated_data["item_details"]]})
        assert first.pk == second.pk
        assert BillOfEntryModel.objects.filter(bill_of_entry_number="7770001").count() == 1
        rows = RowDetails.objects.filter(bill_of_entry=first, transaction_type="D")
        assert rows.count() == 1 and rows.get().cif_fc == Decimal("100.00")
