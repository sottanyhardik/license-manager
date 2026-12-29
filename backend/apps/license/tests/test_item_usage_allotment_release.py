"""Item usage (pivot cells, usage drawer, PDF/Excel) uses the balance engine's allotment release rule (RC9 fix)."""
from decimal import Decimal

from django.test import TestCase

from apps.allotment.models import AllotmentItems, AllotmentModel
from apps.license.models import LicenseExportItemModel
from apps.license.services.balance_calculator import LicenseBalanceCalculator as LBC
from apps.license.services.item_usage import get_item_usage, get_item_usage_for_items
from apps.reconciliation.models import BOEAllotmentAllocation
from .test_balance_ledger_views import LicenseBalanceLedgerFixtureMixin


class ItemUsageAllotmentReleaseTests(LicenseBalanceLedgerFixtureMixin, TestCase):
    def setUp(self):
        self.company = self.make_company()
        self.license = self.make_license(self.company)
        LicenseExportItemModel.objects.create(license=self.license, cif_fc=Decimal("10000.00"))
        self.item = self.make_item(self.license, 1)

    def _allot(self, cif="100", qty="10", status=None, **fields):
        allotment = AllotmentModel.objects.create(company=self.company, item_name="X", **fields)
        row = AllotmentItems.objects.create(item=self.item, allotment=allotment, cif_fc=Decimal(cif), cif_inr=Decimal(cif), qty=Decimal(qty),
                                            **({"status": status} if status else {}))
        return allotment, row

    def _ids(self):
        bulk = [r.pk for r in get_item_usage_for_items([self.item.pk])[self.item.pk]["allotments"]]
        single = [r.pk for r in get_item_usage(self.item)["allotments"]]
        assert bulk == single
        return bulk

    def test_unlinked_allotment_counts_and_matches_the_engine(self):
        _, row = self._allot()
        assert self._ids() == [row.pk]
        assert LBC.calculate_allotment(self.license) == Decimal("100")
        usage = get_item_usage(self.item)["allotments"].get()
        assert (usage.contributed, usage.contributed_qty) == (usage.cif_fc, usage.qty)  # filter-only is safe: never partial

    def test_rowless_boe_link_keeps_the_allotment_outstanding_like_the_engine(self):
        allotment, row = self._allot()
        allotment.bill_of_entry.add(self.make_boe(self.company))  # BOE without any DEBIT row (DEC-03 C)
        assert self._ids() == [row.pk]
        assert LBC.calculate_allotment(self.license) == Decimal("100")

    def test_boe_with_a_debit_row_releases_it(self):
        allotment, _ = self._allot()
        boe = self.make_boe(self.company)
        self.make_debit_row(boe, self.item, Decimal("100"))
        allotment.bill_of_entry.add(boe)
        assert self._ids() == []
        assert LBC.calculate_allotment(self.license) == Decimal("0")

    def test_two_boes_one_rowless_one_with_debit_releases_without_duplicates(self):
        allotment, _ = self._allot()
        boe = self.make_boe(self.company)
        self.make_debit_row(boe, self.item, Decimal("100"))
        allotment.bill_of_entry.add(boe, self.make_boe(self.company))
        assert self._ids() == []

    def test_two_rowless_boes_give_one_row(self):
        allotment, row = self._allot()
        allotment.bill_of_entry.add(self.make_boe(self.company), self.make_boe(self.company))
        assert self._ids() == [row.pk]

    def test_formal_partial_allocation_without_a_link_releases_the_whole_row(self):
        allotment, row = self._allot()
        debit = self.make_debit_row(self.make_boe(self.company), self.item, Decimal("40"))
        BOEAllotmentAllocation.objects.create(row_details=debit, allotment_item=row, allocated_qty=Decimal("4"), allocated_cif_fc=Decimal("40"))
        assert self._ids() == []
        assert LBC.calculate_allotment(self.license) == Decimal("0")

    def test_released_and_completed_statuses_release(self):
        for status in ("RELEASED", "COMPLETED"):
            self._allot(status=status)
        assert self._ids() == []
        assert LBC.calculate_allotment(self.license) == Decimal("0")

    def test_aro_allotment_still_counts(self):
        _, row = self._allot(type="AR")
        assert self._ids() == [row.pk]
