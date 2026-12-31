"""Regression tests for Item Pivot defects DEF-012, 013, 014, 015, 017 (self-contained fixtures)."""
import uuid
from datetime import date, timedelta
from decimal import Decimal as D

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from apps.allotment.models import AllotmentItems, AllotmentModel
from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
from apps.core.constants import DEBIT, GE
from apps.core.models import CompanyModel, HSCodeModel, ItemNameModel, PurchaseStatus
from apps.license.models import LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel
from apps.license.services.balance_calculator import LicenseBalanceCalculator
from apps.license.services.item_usage import get_item_usage_for_items
from apps.trade.models import LicenseTrade, LicenseTradeLine

pytestmark = pytest.mark.django_db
URL, PARAMS = "/api/reports/item-pivot/", {"min_balance": 0, "license_status": "all"}


class World:
    def __init__(self):
        self.company = CompanyModel.objects.create(iec=f"95{uuid.uuid4().int % 10**8:08d}", name="D12 Co")
        self.other = CompanyModel.objects.create(iec=f"94{uuid.uuid4().int % 10**8:08d}", name="D12 Buyer")
        self.api = APIClient()
        self.api.force_authenticate(get_user_model().objects.create_superuser(username="d12", email="d12@example.com", password="x"))
        self.status, _ = PurchaseStatus.objects.get_or_create(code=GE, defaults={"label": "Global Exim"})
        self.hs, _ = HSCodeModel.objects.get_or_create(hs_code="39021000")
        self.n = 0

    def licence(self, items=((100, 500),)):
        """One licence (credit 1000) with import items [(qty, cif)] all sharing one description."""
        self.n += 1
        lic = LicenseDetailsModel.objects.create(
            license_number=f"D12-{self.n}", exporter=self.company, purchase_status=self.status,
            license_date=date.today() - timedelta(days=1), license_expiry_date=date.today() + timedelta(days=90))
        LicenseExportItemModel.objects.create(license=lic, cif_fc=D("1000.00"))
        rows = []
        for serial, (qty, cif) in enumerate(items, 1):
            i = LicenseImportItemsModel.objects.create(license=lic, serial_number=serial, description="D12 WIDGET", hs_code=self.hs,
                                                       quantity=D(qty), available_quantity=D(qty), cif_fc=D(cif))
            i.items.add(ItemNameModel.objects.get_or_create(name="D12 WIDGET")[0])
            rows.append(i)
        return lic, rows

    def sale(self, item, qty, cif, paired=False):
        trade = LicenseTrade.objects.create(direction=LicenseTrade.DIR_SALE, from_company=self.company, to_company=self.other,
                                            invoice_number=f"S{uuid.uuid4().hex[:6]}", invoice_date=date.today(), license_type="DFIA")
        if paired:
            purchase = LicenseTrade.objects.create(direction=LicenseTrade.DIR_PURCHASE, from_company=self.other, to_company=self.company,
                                                   invoice_number=f"P{uuid.uuid4().hex[:6]}", invoice_date=date.today(), license_type="DFIA", counterpart=trade)
            LicenseTrade.objects.filter(pk=trade.pk).update(counterpart=purchase)
        line = LicenseTradeLine.objects.create(trade=trade, sr_number=item, mode="QTY", qty_kg=D(qty), rate_inr_per_kg=D("1"), cif_fc=D(cif), amount_inr=D(cif))
        return trade, line

    def boe_row(self, item, qty, cif):
        b = BillOfEntryModel.objects.create(company=self.company, bill_of_entry_number=f"B{uuid.uuid4().hex[:6]}", bill_of_entry_date=date.today(), exchange_rate=D("1"))
        return RowDetails.objects.create(bill_of_entry=b, sr_number=item, transaction_type=DEBIT, qty=D(qty), cif_fc=D(cif), cif_inr=D(cif))

    def allotment(self, item, qty, cif):
        a = AllotmentModel.objects.create(company=self.company, item_name="X", required_quantity=D(qty), unit_value_per_unit=D("1"))
        return AllotmentItems.objects.create(allotment=a, item=item, qty=D(qty), cif_fc=D(cif), cif_inr=D(cif))

    def pivot(self):
        return self.api.get(URL, {**PARAMS, "marker": uuid.uuid4().hex}).json()  # unique marker bypasses the 5-min view cache


def _rows(payload):
    return {r["license_number"]: r for g in payload["groups"] for r in g["licenses"]}


def test_def012_licence_balance_is_financial_balance_including_direct_sale_cif():
    w = World()
    lic, (item,) = w.licence()
    w.boe_row(item, "10", "50")
    w.sale(item, "30", "60")
    p = w.pivot()
    row = _rows(p)[lic.license_number]
    assert D(row["balance_cif"]) == D("890") == LicenseBalanceCalculator.calculate_financial_balance(lic)  # 1000 - 50 - 60 (was 950)
    assert D(p["grand_total"]["summary"]["actual_balance_cif"]) == D("890")


def test_def013_paired_sale_does_not_reduce_available_but_direct_sale_does():
    w = World()
    lic, (item,) = w.licence()
    w.sale(item, "40", "0", paired=True)
    assert D(next(iter(_rows(w.pivot())[lic.license_number]["items"].values()))["balance_qty"]) == D("100")  # was 60
    w.sale(item, "25", "0")
    assert D(next(iter(_rows(w.pivot())[lic.license_number]["items"].values()))["balance_qty"]) == D("75")


def test_def014_merged_cell_keeps_billed_qty_so_item_summary_matches_group_total():
    w = World()
    lic, (a, b) = w.licence(items=((100, 500), (200, 400)))  # same category -> one merged cell
    w.sale(b, "30", "60")
    p = w.pivot()
    cell = next(iter(_rows(p)[lic.license_number]["items"].values()))
    assert D(cell["billed_qty"]) == D("30")
    group_balance = D(next(iter(p["groups"][0]["totals"]["items"].values()))["balance_qty"])
    assert group_balance == D("270")
    assert sum(D(i["balance_qty"]) for i in p["grand_total"]["item_summary"]) == group_balance  # was 300


def test_def015_source_items_are_live_before_any_balance_refresh():
    w = World()
    lic, (item,) = w.licence()
    w.boe_row(item, "10", "50")
    w.allotment(item, "20", "100")
    w.sale(item, "5", "10")
    LicenseImportItemsModel.objects.filter(pk=item.pk).update(available_quantity=D("100"), debited_quantity=D("0"), allotted_quantity=D("0"))  # stale
    src = next(iter(_rows(w.pivot())[lic.license_number]["items"].values()))["source_items"][0]
    assert (D(src["debited_quantity"]), D(src["allotted_quantity"]), D(src["billed_quantity"]), D(src["available_quantity"])) == (D("10"), D("20"), D("5"), D("65"))


def test_def017_partial_allocation_is_netted_in_usage_and_pivot():
    from apps.reconciliation.models import BOEAllotmentAllocation
    w = World()
    lic, (item,) = w.licence()
    ai = w.allotment(item, "50", "20")
    row = w.boe_row(item, "20", "8")
    BOEAllotmentAllocation.objects.create(row_details=row, allotment_item=ai, allocated_qty=D("20"), allocated_cif_fc=D("8"), allocated_cif_inr=D("8"))
    (usage_row,) = get_item_usage_for_items([item.id])[item.id]["allotments"]
    assert (usage_row.qty, usage_row.cif_fc) == (D("30"), D("12"))
    cell = next(iter(_rows(w.pivot())[lic.license_number]["items"].values()))
    assert (D(cell["allotted_qty"]), D(cell["allotted_cif"]), D(cell["debited_qty"]), D(cell["balance_qty"])) == (D("30"), D("12"), D("20"), D("50"))  # was 50/20, balance 30
    assert AllotmentItems.objects.get(pk=ai.pk).qty == D("50")  # stored row untouched


def test_pivot_query_count_is_flat_in_licences():
    w = World()

    def add():
        lic, (item,) = w.licence()
        w.boe_row(item, "1", "1")
        w.sale(item, "1", "1")

    def measure():
        with CaptureQueriesContext(connection) as ctx:
            w.pivot()
        return len(ctx)
    add()
    w.pivot()  # warm caches (content types, permissions)
    one = measure()
    counts = [one]
    for _ in range(3):
        add()
        counts.append(measure())
    print("COUNTS", counts)
    # 3 licences are added after the first measurement, so any per-licence query shows up as a spread of >= 3;
    # a spread of 1 appears under parallel runs from cache warm-up (flaky at <= 1).
    assert max(counts) - min(counts) <= 2, counts


def _cell(payload, lic):
    return next(iter(_rows(payload)[lic.license_number]["items"].values()))


def test_def013_billed_cif_follows_the_same_rule_as_billed_qty():
    """Transfers and BOE-represented sales are ignored for CIF exactly as for quantity; direct sales count."""
    from apps.reconciliation.models import InvoiceBOEAllocation

    w = World()
    lic, (item,) = w.licence(items=((1000, 500),))

    w.sale(item, "40", "8", paired=True)  # paired transfer: neither quantity nor CIF is consumed
    cell = _cell(w.pivot(), lic)
    assert (D(cell["billed_qty"]), D(cell["billed_cif"])) == (D("0"), D("0"))  # CIF was 8

    w.sale(item, "25", "5")  # direct sale counts in both
    cell = _cell(w.pivot(), lic)
    assert (D(cell["billed_qty"]), D(cell["billed_cif"])) == (D("25"), D("5"))

    trade, _line = w.sale(item, "10", "3")  # represented by a BOE attached to the trade: counts in neither
    row = w.boe_row(item, "10", "3")
    trade.boes.add(row.bill_of_entry)
    cell = _cell(w.pivot(), lic)
    assert (D(cell["billed_qty"]), D(cell["billed_cif"])) == (D("25"), D("5"))

    _t, line = w.sale(item, "40", "8")  # partly represented by a BOE allocation: only the remainder counts
    alloc_row = w.boe_row(item, "30", "6")
    InvoiceBOEAllocation.objects.create(trade_line=line, row_details=alloc_row, allocated_qty=D("30"),
                                        allocated_cif_fc=D("6"), allocated_cif_inr=D("6"))
    cell = _cell(w.pivot(), lic)
    assert (D(cell["billed_qty"]), D(cell["billed_cif"])) == (D("35"), D("7"))  # 25 + (40-30), 5 + (8-6)
