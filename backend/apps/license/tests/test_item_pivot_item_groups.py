from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase
from openpyxl import Workbook

from apps.allotment.models import AllotmentItems, AllotmentModel
from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
from apps.core.constants import DEBIT
from apps.core.models import CompanyModel, ItemNameModel
from apps.license.api.views.item_pivot_excel import _write_item_name_groups
from apps.license.models import LicenseDetailsModel, LicenseImportItemsModel, LicenseItemPlan
from apps.license.services.item_pivot_service import ItemPivotService
from apps.trade.models import LicenseTrade, LicenseTradeLine


class ItemPivotItemGroupTests(TestCase):
    def setUp(self):
        self.company = CompanyModel.objects.create(iec="GROUPPIVOT", name="Group Pivot Exporter")
        self.licence = LicenseDetailsModel.objects.create(
            license_number="GROUP-PIVOT-001", license_date=date.today(),
            license_expiry_date=date.today() + timedelta(days=30), exporter=self.company,
        )
        self.parent = ItemNameModel.objects.create(name="Pivot Item Group")
        self.child_a = ItemNameModel.objects.create(name="Pivot Child A", parent=self.parent)
        self.child_b = ItemNameModel.objects.create(name="Pivot Child B", parent=self.parent)
        self.item = LicenseImportItemsModel.objects.create(
            license=self.licence, serial_number=1, quantity=100, cif_fc=200,
        )
        self.item.items.add(self.parent)

    def debit(self, product, child=None):
        boe = BillOfEntryModel.objects.create(
            company=self.company, bill_of_entry_number="GROUP-PIVOT", bill_of_entry_date=date.today(),
            exchange_rate=80, product_name=product,
        )
        row = RowDetails.objects.create(
            bill_of_entry=boe, sr_number=self.item, transaction_type=DEBIT, qty=10, cif_fc=20, cif_inr=1600,
        )
        if child:
            RowDetails.objects.filter(pk=row.pk).update(attributed_sub_item=child)
        return row

    def report(self):
        return ItemPivotService.build([self.licence])["groups"][0]["licenses"][0]

    def test_parent_entitlement_once_and_children_keep_verified_transactions(self):
        plan = LicenseItemPlan.objects.create(
            import_item=self.item, item_name=self.child_a, planned_quantity=30, planned_cif_fc=60,
        )
        LicenseItemPlan.objects.create(
            import_item=self.item, item_name=self.child_b, planned_quantity=0,
        )
        boe = self.debit("Original BOE product text", self.child_b)
        allotment = AllotmentModel.objects.create(company=self.company, item_name="Allocation")
        allocation = AllotmentItems.objects.create(
            allotment=allotment, item=self.item, plan_line=plan, qty=5, cif_fc=10, cif_inr=800,
        )
        row = self.report()
        group, = row["item_name_groups"]
        self.assertEqual(sum(Decimal(cell["total_qty"]) for cell in row["items"].values()), 100)
        self.assertEqual(sum(Decimal(cell["item_total_cif"]) for cell in row["items"].values()), 200)
        self.assertEqual(Decimal(group["entitlement_qty"]), 100)
        self.assertEqual(Decimal(group["child_planned_qty"]), 30)
        self.assertEqual(Decimal(group["unallocated_qty"]), 70)
        self.assertEqual(Decimal(group["remaining_qty"]), 85)
        child_a, child_b = group["children"]
        self.assertEqual(Decimal(child_a["remaining_planned_qty"]), 25)
        self.assertEqual(child_a["transactions"][0]["row_id"], allocation.pk)
        self.assertEqual(child_b["transactions"][0]["row_id"], boe.pk)
        self.assertEqual(child_b["transactions"][0]["transaction_description"], "Original BOE product text")
        self.assertTrue(child_b["unplanned_debit"])
        self.assertFalse(group["unattributed_transactions"])

        workbook = Workbook()
        _write_item_name_groups(workbook, [{"licenses": [row]}])
        group_rows = list(workbook["Item Name Groups"].values)
        self.assertEqual([record[5] for record in group_rows[1:]], [100, None, None])
        transaction_rows = list(workbook["Item Group Transactions"].values)
        self.assertIn("Original BOE product text", [record[7] for record in transaction_rows[1:]])

    def test_ambiguous_parent_is_flagged_without_choosing_a_child(self):
        other = ItemNameModel.objects.create(name="Other Pivot Item")
        self.item.items.add(other)
        debit = self.debit("Unknown product")
        row = self.report()
        self.assertFalse(row["item_name_groups"])
        exception, = row["item_group_parent_exceptions"]
        self.assertEqual(exception["row_id"], debit.pk)
        self.assertEqual(exception["exception"], "ambiguous_item_name")

    def test_mixed_legacy_plan_cannot_count_the_group_source_twice(self):
        standalone = ItemNameModel.objects.create(name="Standalone Pivot Item")
        source = LicenseImportItemsModel.objects.create(
            license=self.licence, serial_number=2, quantity=60, cif_fc=120,
        )
        source.items.add(standalone)
        LicenseItemPlan.objects.create(
            import_item=source, item_name=standalone, planned_quantity=50, planned_cif_fc=100,
            allocation_provenance={"source_item_ids": [source.pk, self.item.pk], "total_quantity": "160"},
        )
        row = self.report()
        self.assertEqual(sum(Decimal(cell["total_qty"]) for cell in row["items"].values()), 160)
        self.assertEqual(sum(Decimal(cell["item_total_cif"]) for cell in row["items"].values()), 320)
        self.assertEqual(len(row["item_name_groups"]), 1)

    def test_boe_linked_allotment_remains_traceable_without_reserving_entitlement_twice(self):
        plan = LicenseItemPlan.objects.create(import_item=self.item, item_name=self.child_a, planned_quantity=30)
        debit = self.debit("Pivot Child A", self.child_a)
        allotment = AllotmentModel.objects.create(company=self.company, item_name="Allocation")
        allocation = AllotmentItems.objects.create(
            allotment=allotment, item=self.item, plan_line=plan, qty=10, cif_fc=20, cif_inr=1600,
        )
        debit.bill_of_entry.allotment.add(allotment)
        group, = self.report()["item_name_groups"]
        child = group["children"][0]
        self.assertEqual(Decimal(group["remaining_qty"]), 90)
        self.assertEqual(Decimal(group["allotted_qty"]), 0)
        self.assertEqual(Decimal(child["remaining_planned_qty"]), 20)
        self.assertEqual(
            {(transaction["kind"], transaction["row_id"]) for transaction in child["transactions"]},
            {("BOE", debit.pk), ("ALLOTMENT", allocation.pk)},
        )


    def test_paired_sale_does_not_reduce_parent_remaining_quantity(self):
        self.debit("Pivot Child A", self.child_a)
        purchase = LicenseTrade.objects.create(direction=LicenseTrade.DIR_PURCHASE, from_company=self.company)
        sale = LicenseTrade.objects.create(
            direction=LicenseTrade.DIR_SALE, from_company=self.company, counterpart=purchase,
        )
        purchase.counterpart = sale
        purchase.save(update_fields=["counterpart"])
        LicenseTradeLine.objects.create(trade=sale, sr_number=self.item, mode=LicenseTradeLine.MODE_QTY, qty_kg=10)
        group, = self.report()["item_name_groups"]
        self.assertEqual(Decimal(group["remaining_qty"]), 90)
