"""WS0 characterisation of item-level available CIF / qty behaviour.

Written before owner decisions D-A / D-B / D-F (docs/decisions/
2026-11-20-cross-surface-owner-decisions-da-df.md) were implemented. D-A (item
available value capped at max(licence balance, 0)) and D-F (no whole-unit qty
floor) are now implemented: the two tests that pinned the uncapped item value
assert the capped value (marked "# D-A (owner 2026-11-20)"); the rest pin
behaviour the decisions did not change.
"""
import uuid
from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase

from apps.allotment.models import AllotmentItems, AllotmentModel
from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
from apps.core.constants import DEBIT
from apps.core.models import CompanyModel
from apps.license.models import LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel
from apps.license.services.balance_calculator import ItemBalanceCalculator, LicenseBalanceCalculator
from apps.license.services.effective_cif_mode import project_effective_item_cif
from apps.trade.models import LicenseTrade, LicenseTradeLine

D = Decimal


class ItemCapCharacterisationBase(TestCase):
    def setUp(self):
        self.company = CompanyModel.objects.create(iec=str(uuid.uuid4().int)[:10], name="WS0 Co")

    def make_license(self, export_cif="1000", override=None):
        lic = LicenseDetailsModel.objects.create(
            license_number="03" + str(uuid.uuid4().int)[:8], license_date=date.today(),
            license_expiry_date=date.today() + timedelta(days=365), exporter=self.company,
            individual_item_cif_override=override,
        )
        LicenseExportItemModel.objects.create(license=lic, description="exp", cif_fc=D(export_cif))
        return lic

    def make_item(self, lic, serial=1, qty="100", cif="0"):
        return LicenseImportItemsModel.objects.create(
            license=lic, serial_number=serial, description=f"Item {serial}",
            quantity=D(qty), available_quantity=D(qty), unit="kg", cif_fc=D(cif),
        )

    def debit(self, item, qty, cif):
        boe = BillOfEntryModel.objects.create(
            company=self.company, bill_of_entry_number=str(uuid.uuid4().int)[:9],
            bill_of_entry_date=date.today(), exchange_rate=D("84.50"),
        )
        return RowDetails.objects.create(
            bill_of_entry=boe, sr_number=item, transaction_type=DEBIT,
            qty=D(qty), cif_fc=D(cif), cif_inr=D(cif) * D("84.5"),
        )

    def allot(self, item, qty, cif):
        a = AllotmentModel.objects.create(company=self.company, item_name="WS0 allot", type="AT")
        AllotmentItems.objects.create(allotment=a, item=item, qty=D(qty), cif_fc=D(cif), cif_inr=D(cif))

    def fresh(self, lic, item):
        return LicenseDetailsModel.objects.get(pk=lic.pk), LicenseImportItemsModel.objects.get(pk=item.pk)

    def projection(self, lic, item):
        lic, item = self.fresh(lic, item)
        return project_effective_item_cif(licence=lic, item=item, legacy_row_balance=D("0"))


class ItemAvailableCifTests(ItemCapCharacterisationBase):
    def test_override_off_item_available_cif_is_licence_balance(self):
        """CURRENT: override NULL/False -> item shows licence balance; unchanged by D-A."""
        for override in (None, False):
            lic = self.make_license(override=override)
            item = self.make_item(lic, cif="1500")
            self.debit(item, "10", "200")
            p = self.projection(lic, item)
            self.assertEqual(p.balance_source, "LICENSE")
            self.assertEqual(p.license_balance_cif, p.effective_row_balance)
            self.assertEqual(p.effective_row_balance, D("800.00"))

    def test_override_on_item_attributed_within_licence_balance(self):
        """CURRENT: override True -> item's own cif_fc - debit, below licence balance; unchanged."""
        lic = self.make_license(export_cif="1000", override=True)
        item = self.make_item(lic, cif="300")
        self.debit(item, "10", "100")
        p = self.projection(lic, item)
        self.assertEqual(p.balance_source, "IMPORT_ITEM_CIF")
        self.assertEqual(p.effective_row_balance, D("200.000"))

    def test_override_on_item_value_capped_at_positive_licence_balance(self):
        """D-A: item-attributed value (900) is capped at the licence balance (400); engine cap also 400."""
        lic = self.make_license(export_cif="1000", override=True)
        item = self.make_item(lic, cif="1500")
        self.debit(item, "10", "600")
        _lic, item = self.fresh(lic, item)
        licence_balance = _lic.get_balance_cif
        self.assertEqual(licence_balance, D("400.00"))
        # model property (item.available_value_calculated) = item-attributed path
        # D-A (owner 2026-11-20): was 900.000 (uncapped); now min(900, licence balance 400)
        self.assertEqual(item.available_value_calculated, D("400.00"))
        self.assertLessEqual(item.available_value_calculated, licence_balance)
        # calculate_item_balance already applies the cap today (D-A/D-B cap in engine)
        self.assertEqual(ItemBalanceCalculator.calculate_item_balance(item), D("400.00"))

    def test_licence_balance_negative_current_values(self):
        """D-A: licence balance -200 -> property, engine and projection are all 0 (capped at max(balance, 0))."""
        lic = self.make_license(export_cif="100", override=True)
        item = self.make_item(lic, cif="500")
        self.debit(item, "10", "300")
        _lic, item = self.fresh(lic, item)
        self.assertEqual(_lic.get_balance_cif, D("-200.00"))
        # D-A (owner 2026-11-20): was 200.000 (uncapped); now 0
        self.assertEqual(item.available_value_calculated, D("0"))
        self.assertEqual(ItemBalanceCalculator.calculate_item_balance(item), D("0.00"))
        p = self.projection(lic, item)
        self.assertEqual(p.effective_row_balance, D("0.00"))
        self.assertEqual(p.diagnostics["executable_available_cif"], D("0.00"))


class ItemCapAndQuantityTests(ItemCapCharacterisationBase):
    def test_item_cap_allotment_and_boe(self):
        """CURRENT: calculate_item_balance = cif_fc - BOE debit - outstanding allotment, <= licence cap; D-B."""
        lic = self.make_license(export_cif="1000")
        item = self.make_item(lic, cif="400")
        self.debit(item, "10", "100")
        self.allot(item, "5", "50")
        _lic, item = self.fresh(lic, item)
        self.assertEqual(ItemBalanceCalculator.calculate_item_credit_debit(item), (D("400"), D("150")))
        self.assertEqual(ItemBalanceCalculator.calculate_item_balance(item), D("250.000"))

    def test_item_cap_shared_ceiling_when_item_cif_zero(self):
        """CURRENT: cif_fc==0 -> credit is total export CIF, capped by licence balance; D-B."""
        lic = self.make_license(export_cif="1000")
        item = self.make_item(lic, cif="0")
        self.debit(item, "10", "100")
        _lic, item = self.fresh(lic, item)
        self.assertEqual(ItemBalanceCalculator.calculate_item_balance(item), D("900.000"))

    def test_available_qty_formula_no_whole_unit_floor(self):
        """CURRENT (RC13): qty - debited - allotted - direct sale = 83.0250, 4dp fraction kept (no whole-unit floor); D-F."""
        lic = self.make_license()
        item = self.make_item(lic, qty="100.500", cif="500")
        self.debit(item, "10.250", "10")
        self.allot(item, "5.125", "5")
        sale = LicenseTrade.objects.create(direction=LicenseTrade.DIR_SALE, from_company=self.company)
        LicenseTradeLine.objects.create(trade=sale, sr_number=item, mode=LicenseTradeLine.MODE_QTY, qty_kg=D("2.100"))
        _lic, item = self.fresh(lic, item)
        self.assertEqual(ItemBalanceCalculator.calculate_available_quantity(item), D("83.0250"))
        self.assertEqual(ItemBalanceCalculator.calculate_available_quantity_for_items([item])[item.id], D("83.0250"))

    def test_available_qty_floored_at_zero_when_over_used(self):
        """CURRENT: negative availability is clamped to 0 (not negative); unchanged."""
        lic = self.make_license()
        item = self.make_item(lic, qty="10")
        self.debit(item, "15", "1")
        _lic, item = self.fresh(lic, item)
        self.assertEqual(ItemBalanceCalculator.calculate_available_quantity(item), D("0"))
