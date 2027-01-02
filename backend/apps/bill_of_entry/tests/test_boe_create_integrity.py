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


class BoeCreateTargetMappingTests(BoeCreateIntegrityTests):
    """A target chosen at create is MAPPED_EXPLICIT and legality-checked, exactly like update()."""

    def _create_with_target(self, target, resolved_ids=frozenset()):
        from types import SimpleNamespace
        from unittest.mock import patch
        payload = self._payload() | {"planning_target_item": target.pk}
        s = BillOfEntrySerializer(data=payload)
        assert s.is_valid(), s.errors
        with patch("apps.license.services.planning_actual_target_mapping.resolve_targets_for_source",
                   return_value=SimpleNamespace(target_ids=set(resolved_ids))):
            return s.save()

    def test_chosen_target_is_mapped_explicit(self):
        from apps.core.models import ItemNameModel
        target = ItemNameModel.objects.create(name="CREATE TARGET")
        boe = self._create_with_target(target)
        boe.refresh_from_db()
        assert (boe.planning_target_item_id, boe.planning_mapping_status, boe.planning_mapping_source) == (
            target.pk, "MAPPED_EXPLICIT", "USER_SELECTED")

    def test_illegitimate_target_rolls_back_create(self):
        import pytest
        from rest_framework.exceptions import ValidationError
        from apps.core.models import ItemNameModel
        target = ItemNameModel.objects.create(name="BAD TARGET")
        other = ItemNameModel.objects.create(name="ALLOWED TARGET")
        with pytest.raises(ValidationError):
            self._create_with_target(target, {other.pk})
        assert not BillOfEntryModel.objects.filter(bill_of_entry_number="7770001").exists()

    def test_no_target_stays_unmapped(self):
        s, ok = self._valid()
        assert ok, s.errors
        assert s.save().planning_mapping_status == "UNMAPPED_AMBIGUOUS"
