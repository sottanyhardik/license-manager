"""D-A / D-D / D-F engine tests (owner 2026-11-20, docs/decisions/
2026-11-20-cross-surface-owner-decisions-da-df.md)."""
from decimal import Decimal

from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.core.scripts.calculate_balance import calculate_available_quantity, update_balance_values
from apps.license.models import LicenseImportItemsModel
from apps.license.services.balance_snapshot import get_snapshot_bulk
from apps.license.services.item_live_values import item_available_qty_map, item_available_value_map
from apps.license.signals import _update_all_import_items_available_value
from apps.license.tests.test_item_cap_characterisation_ws0 import ItemCapCharacterisationBase, LicenseTrade, LicenseTradeLine

D = Decimal


class DADItemValueTests(ItemCapCharacterisationBase):
    def _check(self, override, export_cif, item_cif, debit_cif, expected):
        lic = self.make_license(export_cif=export_cif, override=override)
        item = self.make_item(lic, cif=item_cif)
        if debit_cif:
            self.debit(item, "1", debit_cif)
        lic, item = self.fresh(lic, item)
        self.assertEqual(item.available_value_calculated, D(expected))
        self.assertEqual(item_available_value_map([item])[item.id], D(expected))

    def test_override_on_positive_balance(self):
        # attributed 1500-600=900 capped at licence balance 400
        self._check(True, "1000", "1500", "600", "400")
        # attributed 300-100=200 below the licence balance 900
        self._check(True, "1000", "300", "100", "200")

    def test_override_off_uses_licence_balance(self):
        # D-A (owner 2026-11-20): NULL/False no longer show the item-attributed value
        for override in (None, False):
            self._check(override, "1000", "300", "100", "900")

    def test_zero_balance(self):
        for override in (True, None, False):
            self._check(override, "100", "500", "100", "0")

    def test_negative_balance(self):
        for override in (True, None, False):
            self._check(override, "100", "500", "300", "0")

    def test_bulk_map_equals_per_item_across_licences(self):
        items = []
        for override, cif, deb in ((True, "300", "100"), (None, "300", "100"), (True, "1500", "600")):
            lic = self.make_license(export_cif="1000", override=override)
            item = self.make_item(lic, cif=cif)
            self.debit(item, "1", deb)
            items.append(item)
        items = list(LicenseImportItemsModel.objects.filter(pk__in=[i.pk for i in items]))
        bulk = item_available_value_map(items)
        for item in items:
            self.assertEqual(bulk[item.id], item.available_value_calculated)

    def test_query_count_bound(self):
        items = []
        for _ in range(2):
            lic = self.make_license(export_cif="1000", override=True)
            items += [self.make_item(lic, serial=n, cif="100") for n in (1, 2, 3)]
        items = list(LicenseImportItemsModel.objects.filter(pk__in=[i.pk for i in items]))
        with CaptureQueriesContext(connection) as small:
            item_available_value_map(items[:2])
            item_available_qty_map(items[:2])
        with CaptureQueriesContext(connection) as big:
            item_available_value_map(items)
            item_available_qty_map(items)
        self.assertLessEqual(len(big), len(small) + 2)  # not O(items)


class DFQuantityTests(ItemCapCharacterisationBase):
    def _item_with_usage(self):
        lic = self.make_license()
        item = self.make_item(lic, qty="100.500", cif="500")
        self.debit(item, "10.250", "10")
        self.allot(item, "5.125", "5")
        sale = LicenseTrade.objects.create(direction=LicenseTrade.DIR_SALE, from_company=self.company)
        LicenseTradeLine.objects.create(trade=sale, sr_number=item, mode=LicenseTradeLine.MODE_QTY, qty_kg=D("2.100"))
        return lic, item

    def test_qty_3dp_no_whole_floor(self):
        lic, item = self._item_with_usage()
        _lic, item = self.fresh(lic, item)
        self.assertEqual(item_available_qty_map([item])[item.id], D("83.025"))
        self.assertEqual(calculate_available_quantity(item), D("83.025"))

    def test_snapshot_subtracts_direct_sale(self):
        lic, item = self._item_with_usage()
        snap = get_snapshot_bulk([lic.pk])[lic.pk]["items"][item.pk]
        self.assertEqual(snap["available_quantity"], D("83.025"))

    def test_qty_floor_zero(self):
        lic = self.make_license()
        item = self.make_item(lic, qty="10")
        self.debit(item, "15", "1")
        _lic, item = self.fresh(lic, item)
        self.assertEqual(item_available_qty_map([item])[item.id], D("0.000"))


class DDSingleWriterTests(ItemCapCharacterisationBase):
    def test_signal_path_and_update_balance_values_identical(self):
        lic = self.make_license(export_cif="1000", override=True)
        a = self.make_item(lic, serial=1, qty="100.500", cif="1500")
        b = self.make_item(lic, serial=2, qty="50", cif="200")
        self.debit(a, "10.250", "600")
        self.debit(b, "1.5", "50")
        LicenseImportItemsModel.objects.filter(pk__in=[a.pk, b.pk]).update(available_value=0, available_quantity=0)

        _update_all_import_items_available_value(lic)
        via_signal = {i.pk: (i.available_value, i.available_quantity)
                      for i in LicenseImportItemsModel.objects.filter(license=lic)}

        LicenseImportItemsModel.objects.filter(pk__in=[a.pk, b.pk]).update(available_value=0, available_quantity=0)
        for i in LicenseImportItemsModel.objects.filter(license=lic):
            update_balance_values(i)
        via_update = {i.pk: (i.available_value, i.available_quantity)
                      for i in LicenseImportItemsModel.objects.filter(license=lic)}

        self.assertEqual(via_signal, via_update)
        # D-A cap: item a attributed 900 -> licence balance 350 (1000-600-50)
        self.assertEqual(via_signal[a.pk][0], D("350.00"))
        self.assertEqual(via_signal[a.pk][1], D("90.250"))
