"""Increment 15 (owner decision 2027-01-01): the stored item-quantity writer shares the Decimal service's formula:
3dp, hidden previous-owner BOE debits excluded, no integer floor."""
from decimal import Decimal

from django.test import TestCase

from apps.bill_of_entry.services.boe_service import hide_boe
from apps.bill_of_entry.tests.test_boe_hide_service import BoeHideServiceFixtureMixin
from apps.core.scripts.calculate_balance import (
    calculate_available_quantity, calculate_debited_quantity, calculate_debited_value, update_balance_values,
)
from apps.license.services.balance_calculator import ItemBalanceCalculator


class ItemQtyWriterMatchesServiceTests(BoeHideServiceFixtureMixin, TestCase):
    def setUp(self):
        self.company = self.make_company()
        self.lic = self.make_license(self.company)
        self.item = self.make_item(self.lic)  # quantity 1000.000

    def _refresh(self):
        self.item.refresh_from_db()
        return self.item

    def test_fractional_quantity_is_not_floored(self):
        self.item.quantity = Decimal("100.750")
        self.item.save(update_fields=["quantity"])
        item = self._refresh()
        assert calculate_available_quantity(item) == Decimal("100.750")
        assert calculate_available_quantity(item) == ItemBalanceCalculator.calculate_available_quantity(item)

    def test_hidden_boe_debit_is_excluded_like_the_service(self):
        visible = self.make_boe(self.company)
        self.make_debit_row(visible, self.item, cif_fc=Decimal("10.00"), qty=Decimal("100.000"))
        hidden = self.make_boe(self.company)
        self.make_debit_row(hidden, self.item, cif_fc=Decimal("5.00"), qty=Decimal("50.000"))
        hide_boe(hidden, user=self.make_user(), reason="previous owner")
        item = self._refresh()

        assert calculate_available_quantity(item) == Decimal("900.000")          # 1000 - 100 (hidden 50 ignored)
        assert calculate_debited_quantity(item) == Decimal("100.000")
        assert calculate_debited_value(item) == Decimal("10.00")
        assert calculate_available_quantity(item) == ItemBalanceCalculator.calculate_available_quantity(item)

    def test_update_balance_values_persists_three_decimals(self):
        self.item.quantity = Decimal("100.750")
        self.item.save(update_fields=["quantity"])
        boe = self.make_boe(self.company)
        self.make_debit_row(boe, self.item, cif_fc=Decimal("1.00"), qty=Decimal("0.250"))
        item = self._refresh()
        update_balance_values(item)
        item = self._refresh()
        assert item.available_quantity == Decimal("100.500")
        assert item.debited_quantity == Decimal("0.250")
