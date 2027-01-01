"""Item Pivot / Item Report totals against an independently hand-computed ledger.

The scenario below is small enough to verify on paper; every expected number in
EXPECTED is derived from the canonical rules (qty - BOE debits - outstanding
allotments - direct sales; allotments linked to a BOE do not count twice), NOT
read back from the code under test.

Licences (credit 1000 each), two item names FOIL and PAPER:
  L1  A1 FOIL  qty100 cif500 | BOE debit q10/c50 | outstanding allotment q20/c100
      A2 PAPER qty200 cif400 | BOE debit q50/c100 linked to an allotment q50/c100 (BOE wins, no double count)
                             | direct SALE (no BOE) q30 / cif60
  L2  B1 FOIL  qty300 cif600 | BOE debit q100/c200
  L3  C1 FOIL  qty50  cif100 | untouched
"""
import io
import uuid
from datetime import date, timedelta
from decimal import Decimal as D

import openpyxl
import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.allotment.models import AllotmentItems, AllotmentModel
from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
from apps.core.constants import DEBIT, GE
from apps.core.models import CompanyModel, HSCodeModel, ItemNameModel, PurchaseStatus
from apps.license.models import LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel
from apps.license.views.item_pivot_report import ItemPivotReportView
from apps.trade.models import LicenseTrade, LicenseTradeLine

pytestmark = pytest.mark.django_db
PIVOT_URL = "/api/reports/item-pivot/"
REPORT_URL = "/api/reports/item-report/"
PARAMS = {"min_balance": 0, "license_status": "all"}


@pytest.fixture
def ledger():
    company = CompanyModel.objects.create(iec=f"98{uuid.uuid4().int % 10**8:08d}", name="Trusted Co")
    other = CompanyModel.objects.create(iec=f"97{uuid.uuid4().int % 10**8:08d}", name="Buyer Co")
    api = APIClient()
    api.force_authenticate(get_user_model().objects.create_superuser(username="trusted", email="t@example.com", password="x"))
    status, _ = PurchaseStatus.objects.get_or_create(code=GE, defaults={"label": "Global Exim"})
    hs, _ = HSCodeModel.objects.get_or_create(hs_code="39021000")
    foil, paper = ItemNameModel.objects.create(name="TRUSTED FOIL"), ItemNameModel.objects.create(name="TRUSTED PAPER")

    def licence(number):
        lic = LicenseDetailsModel.objects.create(
            license_number=number, exporter=company, purchase_status=status,
            license_date=date.today() - timedelta(days=1), license_expiry_date=date.today() + timedelta(days=90))
        LicenseExportItemModel.objects.create(license=lic, cif_fc=D("1000.00"))
        return lic

    def item(lic, serial, name, qty, cif):
        i = LicenseImportItemsModel.objects.create(license=lic, serial_number=serial, description=f"{name.name} line", hs_code=hs,
                                                   quantity=D(qty), available_quantity=D(qty), cif_fc=D(cif))
        i.items.add(name)
        return i

    def boe(number, item_, qty, cif, allotment=None):
        b = BillOfEntryModel.objects.create(company=company, bill_of_entry_number=number, bill_of_entry_date=date.today(), exchange_rate=D("1"))
        RowDetails.objects.create(bill_of_entry=b, sr_number=item_, transaction_type=DEBIT, qty=D(qty), cif_fc=D(cif), cif_inr=D(cif))
        if allotment is not None:
            b.allotment.add(allotment)
        return b

    def allotment(item_, qty, cif):
        a = AllotmentModel.objects.create(company=company, item_name="X", required_quantity=D(qty), unit_value_per_unit=D("1"))
        AllotmentItems.objects.create(allotment=a, item=item_, qty=D(qty), cif_fc=D(cif), cif_inr=D(cif))
        return a

    l1, l2, l3 = licence("TRUST-L1"), licence("TRUST-L2"), licence("TRUST-L3")
    a1, a2 = item(l1, 1, foil, "100", "500"), item(l1, 2, paper, "200", "400")
    b1, c1 = item(l2, 1, foil, "300", "600"), item(l3, 1, foil, "50", "100")

    boe("TRUST-BOE-1", a1, "10", "50")
    allotment(a1, "20", "100")                       # outstanding (no BOE)
    linked = allotment(a2, "50", "100")
    boe("TRUST-BOE-2", a2, "50", "100", allotment=linked)  # allotment is realised by this BOE
    boe("TRUST-BOE-3", b1, "100", "200")
    sale = LicenseTrade.objects.create(direction=LicenseTrade.DIR_SALE, from_company=company, to_company=other, invoice_number="TRUST-S1",
                                       invoice_date=date.today(), license_type="DFIA")
    LicenseTradeLine.objects.create(trade=sale, sr_number=a2, mode="QTY", qty_kg=D("30"), rate_inr_per_kg=D("2"), cif_fc=D("60"), amount_inr=D("60"))
    return {"api": api, "items": {"A1": a1, "A2": a2, "B1": b1, "C1": c1}, "licences": {"L1": l1, "L2": l2, "L3": l3}}


# Hand-computed (see module docstring).
EXPECTED_ITEM_AVAILABLE_QTY = {"A1": D("70"), "A2": D("120"), "B1": D("200"), "C1": D("50")}
EXPECTED_LICENCE_BALANCE = {"L1": D("690"), "L2": D("800"), "L3": D("1000")}  # 1000-60-50-100-100 ; 1000-200 ; 1000


def _pivot(ledger):
    return ledger["api"].get(PIVOT_URL, PARAMS).json()


def _cell(payload, number):
    row = next(r for g in payload["groups"] for r in g["licenses"] if r["license_number"] == number)
    return row, next(iter(row["items"].values()))


def _report_rows(ledger):
    return {r["serial_number"] if False else (r["license_number"], r["serial_number"]): r
            for r in ledger["api"].get(REPORT_URL, {"min_balance": 0}).json()["items"]}


# ---- Item Report vs the hand ledger ------------------------------------------------

def test_item_report_available_qty_matches_hand_ledger(ledger):
    rows = _report_rows(ledger)
    got = {"A1": rows[("TRUST-L1", 1)], "A2": rows[("TRUST-L1", 2)], "B1": rows[("TRUST-L2", 1)], "C1": rows[("TRUST-L3", 1)]}
    assert {k: D(str(v["available_quantity"])) for k, v in got.items()} == EXPECTED_ITEM_AVAILABLE_QTY


def test_item_report_licence_balance_matches_hand_ledger(ledger):
    rows = _report_rows(ledger)
    got = {"L1": rows[("TRUST-L1", 1)], "L2": rows[("TRUST-L2", 1)], "L3": rows[("TRUST-L3", 1)]}
    assert {k: D(str(v["license_running_balance"])) for k, v in got.items()} == EXPECTED_LICENCE_BALANCE


def test_item_report_never_shows_item_value_above_licence_balance(ledger):  # owner rule D-A
    for row in _report_rows(ledger).values():
        assert D(str(row["available_balance"])) <= D(str(row["license_running_balance"]))


# ---- Item Pivot cells vs the hand ledger -------------------------------------------

def test_pivot_l1_cell_quantities_and_cif_match_hand_ledger(ledger):
    _, c = _cell(_pivot(ledger), "TRUST-L1")
    assert D(c["total_qty"]) == D("300")           # 100 + 200
    assert D(c["debited_qty"]) == D("60")          # BOE 10 + 50
    assert D(c["boe_used_cif"]) == D("150")        # 50 + 100
    assert D(c["allotted_qty"]) == D("20")         # outstanding only; the BOE-linked 50 must not be counted twice
    assert D(c["allotted_cif"]) == D("100")
    assert D(c["balance_qty"]) == D("190")         # 300 - 60 - 20 - direct sale 30


def test_pivot_l2_and_l3_cells_match_hand_ledger(ledger):
    p = _pivot(ledger)
    _, c2 = _cell(p, "TRUST-L2")
    _, c3 = _cell(p, "TRUST-L3")
    assert (D(c2["debited_qty"]), D(c2["boe_used_cif"]), D(c2["balance_qty"])) == (D("100"), D("200"), D("200"))
    assert (D(c3["debited_qty"]), D(c3["allotted_qty"]), D(c3["balance_qty"])) == (D("0"), D("0"), D("50"))


def test_pivot_cell_balance_equals_item_report_available_qty(ledger):
    p, rows = _pivot(ledger), _report_rows(ledger)
    for number, serials in (("TRUST-L1", (1, 2)), ("TRUST-L2", (1,)), ("TRUST-L3", (1,))):
        _, c = _cell(p, number)
        assert D(c["balance_qty"]) == sum(D(str(rows[(number, s)]["available_quantity"])) for s in serials), number


def test_pivot_source_items_agree_with_item_report(ledger):
    p, rows = _pivot(ledger), _report_rows(ledger)
    _, c = _cell(p, "TRUST-L1")
    got = {si["serial_number"]: D(si["available_quantity"]) for si in c["source_items"]}
    assert got == {s: D(str(rows[("TRUST-L1", s)]["available_quantity"])) for s in (1, 2)}


def test_pivot_source_items_agree_with_item_report_after_balance_refresh(ledger):
    from apps.license.tasks import update_all_license_balances
    update_all_license_balances.apply(args=["all"]).get()
    p, rows = _pivot(ledger), _report_rows(ledger)
    _, c = _cell(p, "TRUST-L1")
    got = {si["serial_number"]: D(si["available_quantity"]) for si in c["source_items"]}
    assert got == {s: D(str(rows[("TRUST-L1", s)]["available_quantity"])) for s in (1, 2)}
    assert {si["serial_number"]: D(si["debited_quantity"]) for si in c["source_items"]}[1] == D("10")
    assert {si["serial_number"]: D(si["allotted_quantity"]) for si in c["source_items"]}[1] == D("20")


# ---- Pivot totals: conservation anchors (docs/dynamic-pivot/05-financial-validation.md section 4) ----

def test_group_totals_equal_sum_of_licence_cells(ledger):
    p = _pivot(ledger)
    totals = p["groups"][0]["totals"]
    cells = [next(iter(r["items"].values())) for g in p["groups"] for r in g["licenses"]]
    item = next(iter(totals["items"].values()))
    for field in ("total_qty", "debited_qty", "allotted_qty", "balance_qty", "boe_used_cif", "allotted_cif"):
        assert D(item[field]) == sum(D(c[field]) for c in cells), field
    assert D(item["balance_qty"]) == D("440")      # 190 + 200 + 50, and equals the Item Report sum


def test_grand_total_cif_conservation_for_boe_and_allotment(ledger):
    s = _pivot(ledger)["grand_total"]["summary"]
    assert D(s["total_cif"]) == D("3000")          # 3 licences x 1000
    assert D(s["actual_boe_cif"]) == D("350")      # 50 + 100 + 200
    assert D(s["actual_allotment_cif"]) == D("100")  # linked allotment excluded


def test_item_summary_balance_equals_group_total_balance(ledger):
    p = _pivot(ledger)
    group_balance = D(next(iter(p["groups"][0]["totals"]["items"].values()))["balance_qty"])
    summary = p["grand_total"]["item_summary"]
    assert sum(D(i["balance_qty"]) for i in summary) == group_balance


def test_pivot_licence_balance_cif_equals_item_report_licence_balance(ledger):
    p, rows = _pivot(ledger), _report_rows(ledger)
    for number in ("TRUST-L1", "TRUST-L2", "TRUST-L3"):
        row, _ = _cell(p, number)
        assert D(row["balance_cif"]) == D(str(rows[(number, 1)]["license_running_balance"])), number


def test_grand_total_balance_equals_sum_of_licence_balances(ledger):
    s = _pivot(ledger)["grand_total"]["summary"]
    assert D(s["actual_balance_cif"]) == sum(EXPECTED_LICENCE_BALANCE.values())


# ---- Excel export vs JSON ----------------------------------------------------------

def test_excel_export_contains_the_json_grand_totals(ledger):
    p = _pivot(ledger)
    response = ItemPivotReportView().export_to_excel_streaming(min_balance=0, license_status="all")
    wb = openpyxl.load_workbook(io.BytesIO(b"".join(response.streaming_content)), data_only=True)
    numbers = set()
    for ws in wb.worksheets:
        for row in ws.iter_rows(values_only=True):
            for v in row:
                if isinstance(v, (int, float)):
                    numbers.add(round(float(v), 2))
                elif isinstance(v, str):
                    try:
                        numbers.add(round(float(v.replace(",", "")), 2))
                    except ValueError:
                        pass
    s = p["grand_total"]["summary"]
    missing = [k for k in ("total_cif", "actual_boe_cif", "actual_allotment_cif", "actual_balance_cif") if round(float(D(s[k])), 2) not in numbers]
    assert not missing, f"workbook lacks JSON totals for: {missing}"


# ---- F-03 / fixture F5: a paired SALE (transfer) is not a direct sale -----------------

@pytest.fixture
def paired_sale(ledger):
    """A SALE with a counterpart PURCHASE is one commercial transfer. It must not reduce item availability (canonical rule)."""
    company = CompanyModel.objects.get(name="Trusted Co")
    other = CompanyModel.objects.get(name="Buyer Co")
    purchase = LicenseTrade.objects.create(direction=LicenseTrade.DIR_PURCHASE, from_company=other, to_company=company, invoice_number="TRUST-P9",
                                           invoice_date=date.today(), license_type="DFIA")
    sale = LicenseTrade.objects.create(direction=LicenseTrade.DIR_SALE, from_company=company, to_company=other, invoice_number="TRUST-S9",
                                       invoice_date=date.today(), license_type="DFIA", counterpart=purchase)
    LicenseTrade.objects.filter(pk=purchase.pk).update(counterpart=sale)
    LicenseTradeLine.objects.create(trade=sale, sr_number=ledger["items"]["A1"], mode="QTY", qty_kg=D("40"), rate_inr_per_kg=D("1"), cif_fc=D("0"), amount_inr=D("40"))
    return ledger


def test_paired_sale_does_not_change_pivot_availability(paired_sale):
    p, rows = _pivot(paired_sale), _report_rows(paired_sale)
    _, c = _cell(p, "TRUST-L1")
    report_total = sum(D(str(rows[("TRUST-L1", s)]["available_quantity"])) for s in (1, 2))
    assert report_total == D("190")                  # Item Report unchanged by the transfer
    assert D(c["balance_qty"]) == report_total       # pivot must agree


# ======================================================================================
# L4: ARO, partial allocation (F3/F3b) and hidden BOE (F6d)
#
# One licence, credit 1000, item I1 qty 1000 / cif 400.
#   A1 AT   100/40  outstanding
#   A2 AT    50/20  partially realised: BOE-X debits 20/8 and an ACTIVE BOEAllotmentAllocation links 20/8 to A2
#   A3 AT    30/12  linked to BOE-Y (M2M); BOE-Y debits 30/12
#   A4 ARO   20/8   outstanding
#   BOE-H   300/120 hidden (invoice 'OTH' + latest HIDE log): must vanish from every figure
# Hand ledger: BOE debits 20+30 = 50 qty / 8+12 = 20 CIF (X, Y; H excluded).
#   Outstanding allotments: A1 100/40 + A2 remainder 30/12 + A4 20/8 = 150 qty / 60 CIF (A3 is realised by BOE-Y).
#   Item available qty = 1000 - 50 - 150 = 800 (ARO is "folded into debited": calculate_balance.py docstring).
#   Licence balance = 1000 - hidden previous-owner 120 - BOE 20 - outstanding allotments 60 = 800.
# ======================================================================================
L4_AVAILABLE_QTY, L4_BALANCE = D("800"), D("800")


@pytest.fixture
def l4():
    from apps.allotment.models import AllotmentItems
    from apps.core.constants import ARO
    from apps.reconciliation.models import BOEAllotmentAllocation, ReconciliationLog

    company = CompanyModel.objects.create(iec=f"96{uuid.uuid4().int % 10**8:08d}", name="L4 Co")
    api = APIClient()
    api.force_authenticate(get_user_model().objects.create_superuser(username="l4user", email="l4@example.com", password="x"))
    status, _ = PurchaseStatus.objects.get_or_create(code=GE, defaults={"label": "Global Exim"})
    hs, _ = HSCodeModel.objects.get_or_create(hs_code="39021000")
    name = ItemNameModel.objects.create(name="L4 ITEM")
    lic = LicenseDetailsModel.objects.create(license_number="L4-LIC", exporter=company, purchase_status=status,
                                             license_date=date.today() - timedelta(days=1), license_expiry_date=date.today() + timedelta(days=90))
    LicenseExportItemModel.objects.create(license=lic, cif_fc=D("1000.00"))
    item = LicenseImportItemsModel.objects.create(license=lic, serial_number=1, description="L4 ITEM line", hs_code=hs,
                                                  quantity=D("1000"), available_quantity=D("1000"), cif_fc=D("400"))
    item.items.add(name)

    def boe(number, qty, cif, invoice=None):
        b = BillOfEntryModel.objects.create(company=company, bill_of_entry_number=number, bill_of_entry_date=date.today(), exchange_rate=D("1"), invoice_no=invoice)
        row = RowDetails.objects.create(bill_of_entry=b, sr_number=item, transaction_type=DEBIT, qty=D(qty), cif_fc=D(cif), cif_inr=D(cif))
        return b, row

    def allot(qty, cif, kind=None):
        a = AllotmentModel.objects.create(company=company, item_name="L4", required_quantity=D(qty), unit_value_per_unit=D("1"), **({"type": kind} if kind else {}))
        return a, AllotmentItems.objects.create(allotment=a, item=item, qty=D(qty), cif_fc=D(cif), cif_inr=D(cif))

    allot("100", "40")
    _, a2_item = allot("50", "20")
    a3, _ = allot("30", "12")
    allot("20", "8", kind=ARO)
    _, x_row = boe("L4-BOE-X", "20", "8")
    BOEAllotmentAllocation.objects.create(row_details=x_row, allotment_item=a2_item, allocated_qty=D("20"), allocated_cif_fc=D("8"), allocated_cif_inr=D("8"))
    y, _ = boe("L4-BOE-Y", "30", "12")
    y.allotment.add(a3)
    h, _ = boe("L4-BOE-H", "300", "120", invoice="OTH")
    ReconciliationLog.objects.create(bill_of_entry=h, action=ReconciliationLog.ACTION_HIDE_BOE)
    return {"api": api}


def _l4_cell(ledger):
    p = ledger["api"].get(PIVOT_URL, PARAMS).json()
    row, cell = _cell(p, "L4-LIC")
    return p, row, cell


def _l4_report(ledger):
    rows = [r for r in ledger["api"].get(REPORT_URL, {"min_balance": 0}).json()["items"] if r["license_number"] == "L4-LIC"]
    assert len(rows) == 1
    return rows[0]


# ---- hidden BOE (F6d): previous-owner utilisation ---------------------------------------

def test_l4_hidden_boe_is_excluded_from_pivot_debits(l4):
    p, _, c = _l4_cell(l4)
    assert D(c["debited_qty"]) == D("50") and D(c["boe_used_cif"]) == D("20")   # X + Y only, never H (300/120)
    assert D(p["grand_total"]["summary"]["actual_boe_cif"]) == D("20")


def test_l4_bare_oth_invoice_without_a_hide_log_is_a_normal_debit(l4):
    """~40% of real BOEs carry 'OTH' as free text. Only a HIDE log makes one hidden: this one (7/2.80, no log) must count."""
    item = LicenseImportItemsModel.objects.get(license__license_number="L4-LIC")
    b = BillOfEntryModel.objects.create(company=item.license.exporter, bill_of_entry_number="L4-BOE-Z", bill_of_entry_date=date.today(), exchange_rate=D("1"), invoice_no="OTH")
    RowDetails.objects.create(bill_of_entry=b, sr_number=item, transaction_type=DEBIT, qty=D("7"), cif_fc=D("2.80"), cif_inr=D("2.80"))
    _, _, c = _l4_cell(l4)
    assert D(c["debited_qty"]) == D("57") and D(c["boe_used_cif"]) == D("22.80")


def test_l4_restoring_a_hidden_boe_brings_its_debit_back(l4):
    from apps.reconciliation.models import ReconciliationLog
    h = BillOfEntryModel.objects.get(bill_of_entry_number="L4-BOE-H")
    ReconciliationLog.objects.create(bill_of_entry=h, action=ReconciliationLog.ACTION_RESTORE_BOE)
    _, _, c = _l4_cell(l4)
    assert D(c["debited_qty"]) == D("350") and D(c["boe_used_cif"]) == D("140")   # 50 + 300 ; 20 + 120


def test_l4_licence_balance_subtracts_hidden_previous_owner_utilisation_once(l4):
    assert D(str(_l4_report(l4)["license_running_balance"])) == L4_BALANCE      # 1000 - 120 - 20 - 60


def test_l4_report_item_value_never_exceeds_licence_balance(l4):
    r = _l4_report(l4)
    assert D(str(r["available_balance"])) <= D(str(r["license_running_balance"]))


# ---- partial allocation (F3b) -------------------------------------------------------------

def test_l4_pivot_nets_partial_allocation_in_allotted_figures(l4):
    _, _, c = _l4_cell(l4)
    assert D(c["allotted_qty"]) == D("150")      # A1 100 + A2 remainder 30 + ARO 20
    assert D(c["allotted_cif"]) == D("60")       # 40 + 12 + 8


def test_l4_pivot_balance_qty_matches_hand_ledger(l4):
    _, _, c = _l4_cell(l4)
    assert D(c["balance_qty"]) == L4_AVAILABLE_QTY


# ---- ARO (F3) -----------------------------------------------------------------------------

def test_l4_report_item_available_qty_deducts_outstanding_aro(l4):
    assert D(str(_l4_report(l4)["available_quantity"])) == L4_AVAILABLE_QTY


def test_l4_licence_cif_balance_does_deduct_the_aro(l4):
    """Contrast with the item quantity above: the licence-level CIF balance (800) already subtracts the ARO's 8 CIF."""
    assert D(str(_l4_report(l4)["license_running_balance"])) == D("800")


def test_l4_pivot_counts_the_aro_once(l4):
    """The pivot includes the ARO's 20 qty in allotted exactly once (150 = 100 + 30 + 20; it is NOT also in debited).
    DEF-017: was 170 because A2 was counted at its full 50 although 20 is realised by BOE-X."""
    _, _, c = _l4_cell(l4)
    assert D(c["debited_qty"]) == D("50")
    assert D(c["allotted_qty"]) == D("150")


# ======================================================================================
# L5: percentage pools.   Licence credit 1000.
#   P1 "10%" item, P2 "10%" item (share ONE pool = 10% x 1000 = 100), P3 "5%" item (pool 50), Q open item.
#   Usage: BOE-1 debit P1 30/30; outstanding allotment on P2 20/20; direct SALE (no BOE) on P1 cif 10.
#   Hand ledger: 10% pool used = 30 + 20 + 10 = 60 -> remaining 40 (shared by P1 and P2).
#                5% pool: BOE-2 debits P3 10 -> remaining 40.
#   Licence balance = 1000 - 40 (BOE 30+10) - 20 (allotment) - 10 (sale) = 930.
#   Item available value = min(pool remaining, licence balance): P1 = P2 = P3 = 40; open item Q = its own CIF 750 (< 930).
#   Most the licence can still serve = 40 (shared 10% pool) + 40 (5% pool) + 750 (Q) = 830, below the 930 balance.
# ======================================================================================
@pytest.fixture
def l5():
    from apps.allotment.models import AllotmentItems

    company = CompanyModel.objects.create(iec=f"95{uuid.uuid4().int % 10**8:08d}", name="L5 Co")
    other = CompanyModel.objects.create(iec=f"94{uuid.uuid4().int % 10**8:08d}", name="L5 Buyer")
    api = APIClient()
    api.force_authenticate(get_user_model().objects.create_superuser(username="l5user", email="l5@example.com", password="x"))
    status, _ = PurchaseStatus.objects.get_or_create(code=GE, defaults={"label": "Global Exim"})
    hs, _ = HSCodeModel.objects.get_or_create(hs_code="39021000")
    lic = LicenseDetailsModel.objects.create(license_number="L5-LIC", exporter=company, purchase_status=status,
                                             license_date=date.today() - timedelta(days=1), license_expiry_date=date.today() + timedelta(days=90))
    LicenseExportItemModel.objects.create(license=lic, cif_fc=D("1000.00"))

    def item(serial, cond, qty="1000", cif="100"):
        i = LicenseImportItemsModel.objects.create(license=lic, serial_number=serial, description=f"L5 item {serial}", hs_code=hs, condition_type=cond,
                                                   quantity=D(qty), available_quantity=D(qty), cif_fc=D(cif))
        i.items.add(ItemNameModel.objects.create(name=f"L5 NAME {serial}"))
        return i

    p1, p2, p3, q = item(1, "10%"), item(2, "10%"), item(3, "5%", cif="50"), item(4, "", cif="750")  # item CIF sums to the 1000 credit

    def boe(number, it, qty, cif):
        b = BillOfEntryModel.objects.create(company=company, bill_of_entry_number=number, bill_of_entry_date=date.today(), exchange_rate=D("1"))
        RowDetails.objects.create(bill_of_entry=b, sr_number=it, transaction_type=DEBIT, qty=D(qty), cif_fc=D(cif), cif_inr=D(cif))

    boe("L5-BOE-1", p1, "30", "30")
    boe("L5-BOE-2", p3, "10", "10")
    a = AllotmentModel.objects.create(company=company, item_name="L5", required_quantity=D("20"), unit_value_per_unit=D("1"))
    AllotmentItems.objects.create(allotment=a, item=p2, qty=D("20"), cif_fc=D("20"), cif_inr=D("20"))
    sale = LicenseTrade.objects.create(direction=LicenseTrade.DIR_SALE, from_company=company, to_company=other, invoice_number="L5-S1", invoice_date=date.today(), license_type="DFIA")
    LicenseTradeLine.objects.create(trade=sale, sr_number=p1, mode="QTY", qty_kg=D("5"), rate_inr_per_kg=D("2"), cif_fc=D("10"), amount_inr=D("10"))
    return {"api": api, "lic": lic, "items": {"P1": p1, "P2": p2, "P3": p3, "Q": q}}


def _l5_report(l5):
    rows = [r for r in l5["api"].get(REPORT_URL, {"min_balance": 0}).json()["items"] if r["license_number"] == "L5-LIC"]
    return {r["serial_number"]: r for r in rows}


def _l5_available(l5):
    return {k: D(str(v.available_value_calculated)) for k, v in
            {k: LicenseImportItemsModel.objects.get(pk=i.pk) for k, i in l5["items"].items()}.items()}


def test_l5_pool_remaining_matches_hand_ledger(l5):
    from apps.license.services.condition_pool import compute_condition_pools
    assert compute_condition_pools(l5["lic"]) == {"10%": D("40"), "5%": D("40")}     # 100-(30+20+10) ; 50-10


def test_l5_item_available_value_is_min_of_pool_and_licence_balance(l5):
    assert _l5_available(l5) == {"P1": D("40"), "P2": D("40"), "P3": D("40"), "Q": D("750")}


def test_l5_report_matches_pools_and_licence_balance(l5):
    rep = _l5_report(l5)
    assert {s: D(str(r["available_balance"])) for s, r in rep.items()} == {1: D("40"), 2: D("40"), 3: D("40"), 4: D("750")}
    assert {D(str(r["license_running_balance"])) for r in rep.values()} == {D("930")}
    assert [rep[s]["is_restricted"] for s in (1, 2, 3, 4)] == [True, True, True, False]
    assert {s: D(str(r["available_quantity"])) for s, r in rep.items()} == {1: D("965"), 2: D("980"), 3: D("990"), 4: D("1000")}


def test_l5_usage_on_one_item_reduces_its_pool_sibling(l5):
    from apps.allotment.models import AllotmentItems
    a = AllotmentModel.objects.create(company=l5["lic"].exporter, item_name="L5", required_quantity=D("15"), unit_value_per_unit=D("1"))
    AllotmentItems.objects.create(allotment=a, item=l5["items"]["P1"], qty=D("15"), cif_fc=D("15"), cif_inr=D("15"))
    got = _l5_available(l5)
    assert (got["P1"], got["P2"], got["P3"]) == (D("25"), D("25"), D("40"))   # shared 10% pool 40 - 15; the 5% pool is untouched


def test_l5_exhausted_pool_floors_at_zero_never_negative(l5):
    item = l5["items"]["P3"]
    b = BillOfEntryModel.objects.create(company=l5["lic"].exporter, bill_of_entry_number="L5-BOE-BIG", bill_of_entry_date=date.today(), exchange_rate=D("1"))
    RowDetails.objects.create(bill_of_entry=b, sr_number=item, transaction_type=DEBIT, qty=D("60"), cif_fc=D("60"), cif_inr=D("60"))
    from apps.license.services.condition_pool import compute_condition_pools
    assert compute_condition_pools(l5["lic"])["5%"] == D("0")                  # 50 - 10 - 60 -> floored
    assert _l5_available(l5)["P3"] == D("0")


def _allocate(l5, name, item, qty, cif, restricted=True):
    a = AllotmentModel.objects.create(company=l5["lic"].exporter, item_name="L5", required_quantity=D("500"), unit_value_per_unit=D("1"))
    r = l5["api"].post(f"/api/allotment-actions/{a.id}/allocate-items/", {"allocations": [{
        "item_id": item.id, "qty": qty, "cif_fc": cif, "cif_inr": cif, "debit_based_on": "ACTUAL", "search_mode": "ACTUAL",
        "allocation_basis": "ACTUAL", "actual_item_id": item.items.first().id,
        **({"is_restricted": True} if restricted else {})}]}, format="json")
    return r


def test_l5_allocation_above_pool_is_rejected_and_within_pool_is_accepted(l5):
    """Owner rule D-D: with Is Restricted = Yes the shared %-pool is a hard ceiling. P2's 10% pool has 40 left."""
    p2 = l5["items"]["P2"]
    over = _allocate(l5, "over", p2, "50", "50")
    assert over.status_code == 400, over.content[:300]
    assert not AllotmentItems_for(p2).exists()
    ok = _allocate(l5, "ok", p2, "40", "40")
    assert ok.status_code == 201, ok.content[:300]
    again = _allocate(l5, "again", l5["items"]["P1"], "1", "1")      # sibling in the same, now exhausted, pool
    assert again.status_code == 400, again.content[:300]


def test_l5_characterization_pool_is_not_enforced_when_is_restricted_is_omitted(l5):
    """By design (D-D) the pool ceiling applies only when the request says Is Restricted = Yes. Recorded as OBS-002:
    the flag is client supplied, so an API caller that omits it can exceed the pool (here 50 against 40 remaining)."""
    r = _allocate(l5, "bypass", l5["items"]["P2"], "50", "50", restricted=False)
    assert r.status_code == 201, r.content[:300]


def AllotmentItems_for(item):
    from apps.allotment.models import AllotmentItems
    return AllotmentItems.objects.filter(item=item, cif_fc=D("50"))


@pytest.mark.xfail(strict=True, reason="D-B gap: pivot cell balance_cif is capacity-minus-usage (930) and ignores the items' %-condition pools; the licence can only still serve 830 (pools 40 + 40, open item 750)")
def test_l5_pivot_balance_cif_respects_the_percentage_pools(l5):
    p = l5["api"].get(PIVOT_URL, PARAMS).json()
    _, c = _cell(p, "L5-LIC")
    assert D(c["balance_cif"]) <= D("830")


def test_l5_pivot_debit_and_allotment_figures_match_hand_ledger(l5):
    p = l5["api"].get(PIVOT_URL, PARAMS).json()
    _, c = _cell(p, "L5-LIC")
    assert (D(c["debited_qty"]), D(c["boe_used_cif"]), D(c["allotted_qty"]), D(c["allotted_cif"])) == (D("40"), D("40"), D("20"), D("20"))


# ======================================================================================
# L6: mapped targets.  One source item I1 (qty 1000 / cif 4000) planned into two targets:
#   N1 600 qty / 2400 CIF, N2 400 qty / 1600 CIF  (Item Names deliberately in different product categories via description,
#   so each target gets its own pivot cell).
#   BOE-1 debits I1 200/800 and is mapped to N1;  allotment AM (AT) 100/400 is mapped to N2;
#   allotment AU (AT) 50/200 is UNMAPPED.
# Conservation rule (hand): across all cells the source's usage appears exactly once: BOE 200/800 and allotted 150/600.
# ======================================================================================
def _build_l6(boe_target, allot_targets, tag="L6", split_n1_rows=False):
    """boe_target / allot_targets are "n1", "n2" or None. Returns the api client."""
    from apps.allotment.models import AllotmentItems
    from apps.license.models import LicenseItemPlan

    company = CompanyModel.objects.create(iec=f"93{uuid.uuid4().int % 10**8:08d}", name=f"{tag} Co")
    api = APIClient()
    api.force_authenticate(get_user_model().objects.create_superuser(username=f"{tag.lower()}user", email=f"{tag.lower()}@example.com", password="x"))
    status, _ = PurchaseStatus.objects.get_or_create(code=GE, defaults={"label": "Global Exim"})
    hs, _ = HSCodeModel.objects.get_or_create(hs_code="17011490")
    names = {"n1": ItemNameModel.objects.create(name=f"{tag} SUGAR WHITE"), "n2": ItemNameModel.objects.create(name=f"{tag} SUGAR BROWN"), None: None}
    lic = LicenseDetailsModel.objects.create(license_number=f"{tag}-LIC", exporter=company, purchase_status=status,
                                             license_date=date.today() - timedelta(days=1), license_expiry_date=date.today() + timedelta(days=90))
    LicenseExportItemModel.objects.create(license=lic, cif_fc=D("10000.00"))
    i1 = LicenseImportItemsModel.objects.create(license=lic, serial_number=1, description="SUGAR", hs_code=hs, quantity=D("1000"), available_quantity=D("1000"), cif_fc=D("4000"))
    i1.items.add(names["n1"], names["n2"])
    if split_n1_rows:   # a split plan can persist several rows for one target/source; N1's 600 as 300 + 300
        for _ in range(2):
            LicenseItemPlan.objects.create(license=lic, import_item=i1, item_name=names["n1"], planned_quantity=D("300"), planned_cif_fc=D("1200"))
    else:
        LicenseItemPlan.objects.create(license=lic, import_item=i1, item_name=names["n1"], planned_quantity=D("600"), planned_cif_fc=D("2400"))
    LicenseItemPlan.objects.create(license=lic, import_item=i1, item_name=names["n2"], planned_quantity=D("400"), planned_cif_fc=D("1600"))
    b = BillOfEntryModel.objects.create(company=company, bill_of_entry_number=f"{tag}-BOE-1", bill_of_entry_date=date.today(), exchange_rate=D("1"),
                                        planning_target_item=names[boe_target], planning_mapping_status="MAPPED" if boe_target else "UNMAPPED_AMBIGUOUS")
    RowDetails.objects.create(bill_of_entry=b, sr_number=i1, transaction_type=DEBIT, qty=D("200"), cif_fc=D("800"), cif_inr=D("800"))
    for (qty, cif), target in zip((("100", "400"), ("50", "200")), allot_targets):
        a = AllotmentModel.objects.create(company=company, item_name=tag, required_quantity=D(qty), unit_value_per_unit=D("4"),
                                          planning_target_item=names[target], planning_mapping_status="MAPPED" if target else "UNMAPPED_AMBIGUOUS")
        AllotmentItems.objects.create(allotment=a, item=i1, qty=D(qty), cif_fc=D(cif), cif_inr=D(cif))
    return api


def _l6_check(tag, boe, allot, split_n1_rows=False):
    api = _build_l6(boe, allot, tag=tag, split_n1_rows=split_n1_rows)
    p = api.get(PIVOT_URL, PARAMS).json()
    row, _ = _cell(p, f"{tag}-LIC")
    totals = {k: sum(D(c[k]) for c in row["items"].values()) for k in ("debited_qty", "boe_used_cif", "allotted_qty", "allotted_cif", "balance_qty")}
    report = [r for r in api.get(REPORT_URL, {"min_balance": 0}).json()["items"] if r["license_number"] == f"{tag}-LIC"]
    return totals, D(str(report[0]["available_quantity"])), D(row["allotted_cif"])


# Hand ledger (conservation): the source's usage appears exactly once across cells: BOE 200/800, allotted 150/600, balance 650.
L6_EXPECTED = {"debited_qty": D("200"), "boe_used_cif": D("800"), "allotted_qty": D("150"), "allotted_cif": D("600"), "balance_qty": D("650")}


@pytest.mark.parametrize("tag,boe,allot", [("C1", None, (None, None)), ("C2", "n1", ("n1", "n1"))])
def test_l6_unmapped_or_single_target_usage_is_conserved(tag, boe, allot, db):
    totals, report_qty, _ = _l6_check(tag, boe, allot)
    assert totals == L6_EXPECTED
    assert report_qty == L6_EXPECTED["balance_qty"]              # Item Report agrees (1000 - 200 - 150)


@pytest.mark.parametrize("tag,boe,allot", [
    pytest.param("M2", "n1", ("n2", "n2"), id="boe->N1, both allotments->N2"),
    pytest.param("M3", "n2", ("n1", "n1"), id="boe->N2, both allotments->N1"),
    pytest.param("M4", None, ("n2", "n2"), id="boe unmapped, both allotments->N2"),
])
def test_l6_usage_mapped_to_the_second_target_is_not_dropped(tag, boe, allot, db):
    """DEF-018 (fixed, option B): each mapped slice is added once; the whole-source fallback is never added on top of it."""
    totals, report_qty, _ = _l6_check(tag, boe, allot)
    assert totals == L6_EXPECTED
    assert report_qty == L6_EXPECTED["balance_qty"]


@pytest.mark.parametrize("tag,boe,allot,lost", [
    pytest.param("M1", "n1", ("n2", None), "", id="boe->N1, allot->N2 + unmapped"),  # fixed: untargeted allotments are spread over the source's plan lines (D1)
    pytest.param("M5", "n1", (None, None), "allotted 90/360 instead of 150/600: N2's D1 share is still carried by no cell",
                 id="boe->N1, both allotments unmapped",
                 marks=pytest.mark.xfail(strict=True, reason="OPEN, owner rule needed (DEF-018 option C / D1-D2): the unmapped share of a second plan line on a source with mapped usage is carried by no cell. Mapped usage and the first line's share are conserved")),
])
def test_l6_unmapped_usage_next_to_mapped_usage_is_carried_by_some_cell(tag, boe, allot, lost, db):
    totals, _, _ = _l6_check(tag, boe, allot)
    assert totals == L6_EXPECTED, lost


@pytest.mark.parametrize("tag,boe,allot", [
    pytest.param("S1", "n1", ("n1", "n1"), id="all usage -> N1"),
    pytest.param("S2", "n1", ("n2", "n2"), id="boe->N1, both allotments->N2"),
    pytest.param("S3", "n2", ("n1", "n1"), id="boe->N2, both allotments->N1"),
])
def test_l6_repeated_plan_rows_for_one_target_count_mapped_usage_once(tag, boe, allot, db):
    """N1's plan is persisted as two rows on the same source; the merge must not add that source's mapped usage twice."""
    totals, report_qty, _ = _l6_check(tag, boe, allot, split_n1_rows=True)
    assert totals == L6_EXPECTED
    assert report_qty == L6_EXPECTED["balance_qty"]


def test_l6_licence_row_and_cells_tell_the_same_story_for_unmapped_usage(db):
    totals, _, row_allotted_cif = _l6_check("C3", None, (None, None))
    assert totals["allotted_cif"] == row_allotted_cif == D("600")


def test_l6_licence_row_and_cells_tell_the_same_story_for_mapped_usage(db):
    totals, _, row_allotted_cif = _l6_check("C4", "n1", ("n2", "n2"))
    assert totals["allotted_cif"] == row_allotted_cif


def test_l6_item_report_is_right_in_every_mapping_variant(db):
    """The report ignores mapping entirely and always shows 1000 - 200 - 150 = 650."""
    got = {tag: _l6_check(tag, boe, allot)[1] for tag, boe, allot in
           [("R1", None, (None, None)), ("R2", "n1", ("n2", None)), ("R3", "n2", ("n1", "n1"))]}
    assert set(got.values()) == {D("650")}
