"""P-024: every writer that row-locks a licence and its import items takes the LICENCE first, then the items.

Planning, replan, auto-plan and licence edits already lock licence -> items; mixing the opposite order (items -> licence)
in BOE/trade/allotment could deadlock against them, so these writers follow the majority order.
"""
import pytest
from django.db import connection, transaction
from django.test.utils import CaptureQueriesContext

from apps.allotment.tests.test_allotment_query_budgets import api, company, make_allotment, make_item  # noqa: F401
from apps.license.services.effective_cif_mode import lock_licences_then_sources

pytestmark = pytest.mark.django_db

LIC, ITEM = '"license_licensedetailsmodel"', '"license_licenseimportitemsmodel"'


def _lock_positions(ctx):
    """Index of the first licence row-lock and of the first item row-lock OR item UPDATE (an UPDATE also locks the row)."""
    qs = [q["sql"] for q in ctx.captured_queries]
    lic = next((i for i, sql in enumerate(qs) if "FOR UPDATE" in sql and f"FROM {LIC}" in sql), None)
    item = next((i for i, sql in enumerate(qs)
                 if ("FOR UPDATE" in sql and f"FROM {ITEM}" in sql) or sql.startswith(f"UPDATE {ITEM}")), None)
    return lic, item, [sql for sql in qs if "FOR UPDATE" in sql or sql.startswith(f"UPDATE {ITEM}")]


def test_helper_locks_licence_then_items_each_ascending(company):
    a, b = make_item(company), make_item(company)
    with transaction.atomic(), CaptureQueriesContext(connection) as ctx:
        lock_licences_then_sources({b.pk, a.pk, "not-an-int"})
    lic, item, sqls = _lock_positions(ctx)
    assert lic is not None and item is not None and lic < item, sqls
    assert all("ORDER BY" in s for s in sqls)


def test_allocate_items_locks_licence_before_items(api, company):
    item, allotment = make_item(company, qty="500.000", cif="5000.00"), make_allotment(company, 0)
    with CaptureQueriesContext(connection) as ctx:
        response = api.post(
            f"/api/allotment-actions/{allotment.id}/allocate-items/",
            {"allocations": [{"item_id": item.id, "qty": "10", "cif_fc": "100"}]}, format="json")
    assert response.status_code == 201, response.data
    lic, it, sqls = _lock_positions(ctx)
    assert lic is not None and it is not None and lic < it, sqls


def _allocate(api, allotment, item, qty="10", cif="100"):
    return api.post(f"/api/allotment-actions/{allotment.id}/allocate-items/",
                    {"allocations": [{"item_id": item.id, "qty": qty, "cif_fc": cif}]}, format="json")


def test_deallocate_locks_licence_before_item(api, company):
    from apps.allotment.models import AllotmentItems
    item, allotment = make_item(company, qty="500.000", cif="5000.00"), make_allotment(company, 0)
    assert _allocate(api, allotment, item).status_code == 201
    row = AllotmentItems.objects.get(allotment=allotment)
    with CaptureQueriesContext(connection) as ctx:
        response = api.delete(f"/api/allotment-actions/{allotment.id}/delete-item/{row.id}/")
    assert response.status_code == 200, response.data
    lic, it, sqls = _lock_positions(ctx)
    assert lic is not None and it is not None and lic < it, sqls


def _licence_with_item(company):
    from decimal import Decimal
    from apps.license.models import LicenseExportItemModel
    item = make_item(company, qty="500.000", cif="5000.00")
    LicenseExportItemModel.objects.get_or_create(license=item.license, defaults={"cif_fc": Decimal("5000")})
    return item


def test_boe_create_and_update_lock_licence_before_item(company):
    from datetime import date
    from apps.bill_of_entry.models import RowDetails
    from apps.bill_of_entry.serializers import BillOfEntrySerializer
    item = _licence_with_item(company)
    payload = {"company": company.pk, "bill_of_entry_number": "9990001", "bill_of_entry_date": date(2027, 1, 1).isoformat(),
               "exchange_rate": "84.50",
               "item_details": [{"sr_number": item.pk, "transaction_type": "D", "cif_inr": "8450.00", "cif_fc": "100.00", "qty": "10.000"}]}
    s = BillOfEntrySerializer(data=payload)
    assert s.is_valid(), s.errors
    with CaptureQueriesContext(connection) as ctx:
        boe = s.save()
    lic, it, sqls = _lock_positions(ctx)
    assert lic is not None and it is not None and lic < it, ("create", sqls)

    row = RowDetails.objects.get(bill_of_entry=boe)
    u = BillOfEntrySerializer(boe, partial=True, data={"item_details": [{
        "id": row.pk, "sr_number": item.pk, "transaction_type": "D", "cif_inr": "4225.00", "cif_fc": "50.00", "qty": "5.000"}]})
    assert u.is_valid(), u.errors
    with CaptureQueriesContext(connection) as ctx:
        u.save()
    lic, it, sqls = _lock_positions(ctx)
    assert lic is not None and it is not None and lic < it, ("update", sqls)


def _trade_payload(company, item, invoice, boes=None):
    from datetime import date
    other = type(company).objects.create(name="Lock buyer", iec=str(abs(hash(invoice)))[:10].ljust(10, "7"))
    data = {"direction": "SALE", "license_type": "DFIA", "from_company": company.pk, "to_company": other.pk,
            "invoice_number": invoice, "invoice_date": date(2027, 1, 1).isoformat(),
            "lines": [{"sr_number": item.pk, "mode": "QTY", "qty_kg": "1.000", "cif_fc": "10.00", "amount_inr": "10.00"}]}
    if boes is not None:
        data["boes"] = boes
    return data


def test_trade_create_locks_licence_before_item(company):
    from apps.trade.serializers import LicenseTradeSerializer
    item = _licence_with_item(company)
    s = LicenseTradeSerializer(data=_trade_payload(company, item, "LOCK/2026-27/0001"))
    assert s.is_valid(), s.errors
    with CaptureQueriesContext(connection) as ctx:
        s.save()
    lic, it, sqls = _lock_positions(ctx)
    assert lic is not None and it is not None and lic < it, sqls


def test_trade_update_locks_licence_before_the_boe_m2m_signal_touches_items(company):
    # boes.set() fires an m2m signal that UPDATEs the items of the trade's existing lines: the locks must come first.
    from datetime import date
    from apps.bill_of_entry.models import BillOfEntryModel
    from apps.trade.serializers import LicenseTradeSerializer
    item = _licence_with_item(company)
    s = LicenseTradeSerializer(data=_trade_payload(company, item, "LOCK/2026-27/0002"))
    assert s.is_valid(), s.errors
    trade = s.save()
    boe = BillOfEntryModel.objects.create(company=company, bill_of_entry_number="9990002",
                                          bill_of_entry_date=date(2027, 1, 1), exchange_rate="84.50")
    line = trade.lines.get()
    u = LicenseTradeSerializer(trade, partial=True, data={"boes": [boe.pk], "lines": [{
        "id": line.pk, "sr_number": item.pk, "mode": "QTY", "qty_kg": "1.000", "cif_fc": "10.00", "amount_inr": "10.00"}]})
    assert u.is_valid(), u.errors
    with CaptureQueriesContext(connection) as ctx:
        u.save()
    lic, it, sqls = _lock_positions(ctx)
    assert lic is not None and it is not None and lic < it, sqls


def _first_licence_lock_ids(ctx):
    import re
    for q in ctx.captured_queries:
        if "FOR UPDATE" in q["sql"] and f"FROM {LIC}" in q["sql"]:
            m = re.search(r'"id" IN \(([\d, ]+)\)', q["sql"]) or re.search(r'"id" = (\d+)', q["sql"])
            return sorted(int(x) for x in re.findall(r"\d+", m.group(1))) if m else None
    return None


def test_boe_update_locks_licences_of_rows_it_drops_not_only_the_payload_ones(company):
    # P-024 re-review blocker: omitted rows are deleted at the end; their post_delete signals lock THEIR licence.
    # If that licence is not in the up-front lock set, two BOE updates dropping each other's licences can deadlock.
    from datetime import date
    from decimal import Decimal
    from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
    from apps.bill_of_entry.serializers import BillOfEntrySerializer
    from apps.license.models import LicenseExportItemModel
    x, y = _licence_with_item(company), _licence_with_item(company)
    assert x.license_id < y.license_id
    boe = BillOfEntryModel.objects.create(company=company, bill_of_entry_number="9990101",
                                          bill_of_entry_date=date(2027, 1, 1), exchange_rate=Decimal("84.50"))
    rx = RowDetails.objects.create(bill_of_entry=boe, sr_number=x, transaction_type="D", qty=Decimal("1"), cif_fc=Decimal("10"), cif_inr=Decimal("845"))
    RowDetails.objects.create(bill_of_entry=boe, sr_number=y, transaction_type="D", qty=Decimal("1"), cif_fc=Decimal("10"), cif_inr=Decimal("845"))
    u = BillOfEntrySerializer(boe, partial=True, data={"item_details": [{
        "id": rx.pk, "sr_number": x.pk, "transaction_type": "D", "cif_inr": "845.00", "cif_fc": "10.00", "qty": "1.000"}]})
    assert u.is_valid(), u.errors
    with CaptureQueriesContext(connection) as ctx:
        u.save()  # payload mentions only x; y's row is dropped
    assert not RowDetails.objects.filter(bill_of_entry=boe, sr_number=y).exists()
    ok, pos = _boe_lock_before_licence_lock(ctx)  # the order destroy/merge must match
    assert ok, ("update() locks the BOE row before licences", pos)
    assert _first_licence_lock_ids(ctx) == sorted([x.license_id, y.license_id])
    lic, it, sqls = _lock_positions(ctx)
    assert lic is not None and it is not None and lic < it, sqls


def _two_licence_boes(company):
    from datetime import date
    from decimal import Decimal
    from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
    x, y = _licence_with_item(company), _licence_with_item(company)
    assert x.license_id < y.license_id

    def boe(number, item):
        b = BillOfEntryModel.objects.create(company=company, bill_of_entry_number=number,
                                            bill_of_entry_date=date(2027, 1, 1), exchange_rate=Decimal("84.50"))
        RowDetails.objects.create(bill_of_entry=b, sr_number=item, transaction_type="D", qty=Decimal("1"),
                                  cif_fc=Decimal("10"), cif_inr=Decimal("845"))
        return b
    return x, y, boe("9990201", x), boe("9990202", y)


def test_boe_merge_locks_both_boes_licences_before_items(company):
    from apps.bill_of_entry.services.boe_service import merge_boe
    x, y, target, source = _two_licence_boes(company)
    with CaptureQueriesContext(connection) as ctx:
        merge_boe(target, source_boe_id=source.pk)
    ok, pos = _boe_lock_before_licence_lock(ctx)
    assert ok, ("BOE row must be locked before licences", pos)
    assert _first_licence_lock_ids(ctx) == sorted([x.license_id, y.license_id])
    lic, it, sqls = _lock_positions(ctx)
    assert lic is not None and it is not None and lic < it, sqls


def test_boe_destroy_locks_the_rows_licences_before_items(company):
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Group
    from rest_framework.test import APIClient
    from rest_framework_simplejwt.tokens import RefreshToken
    from apps.bill_of_entry.models import BillOfEntryModel
    user = get_user_model().objects.create_user(username="boe-mgr", password="test-pass-123")
    user.groups.add(Group.objects.get_or_create(name="BOE_MANAGER")[0])
    api = APIClient()
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
    x, y, a, _ = _two_licence_boes(company)
    from apps.bill_of_entry.models import RowDetails
    from decimal import Decimal
    RowDetails.objects.create(bill_of_entry=a, sr_number=y, transaction_type="D", qty=Decimal("1"),
                              cif_fc=Decimal("5"), cif_inr=Decimal("422"))  # a spans both licences
    with CaptureQueriesContext(connection) as ctx:
        response = api.delete(f"/api/bill-of-entries/{a.pk}/")
    assert response.status_code == 204, getattr(response, "data", None)
    assert not BillOfEntryModel.objects.filter(pk=a.pk).exists()
    ok, pos = _boe_lock_before_licence_lock(ctx)
    assert ok, ("BOE row must be locked before licences", pos)
    assert _first_licence_lock_ids(ctx) == sorted([x.license_id, y.license_id])
    lic, it, sqls = _lock_positions(ctx)
    assert lic is not None and it is not None and lic < it, sqls


def _boe_lock_before_licence_lock(ctx):
    """First BOE-row lock must precede the first licence lock (BOE header row -> licence -> items, as BOE update does)."""
    from apps.bill_of_entry.models import BillOfEntryModel
    boe_tbl = f'"{BillOfEntryModel._meta.db_table}"'
    qs = [q["sql"] for q in ctx.captured_queries]
    boe = next((i for i, sql in enumerate(qs) if "FOR UPDATE" in sql and f"FROM {boe_tbl}" in sql), None)
    lic = next((i for i, sql in enumerate(qs) if "FOR UPDATE" in sql and f"FROM {LIC}" in sql), None)
    return boe is not None and lic is not None and boe < lic, (boe, lic)


# ---- 4th review: trade stamps BOE rows; reconciliation row-locks before the signals write items ----

def _first_lock_index(ctx, model):
    tbl = f'"{model._meta.db_table}"'
    return next((i for i, q in enumerate(ctx.captured_queries) if "FOR UPDATE" in q["sql"] and f"FROM {tbl}" in q["sql"]), None)


def _boe(company, number):
    from datetime import date
    from decimal import Decimal
    from apps.bill_of_entry.models import BillOfEntryModel
    return BillOfEntryModel.objects.create(company=company, bill_of_entry_number=number,
                                           bill_of_entry_date=date(2027, 1, 1), exchange_rate=Decimal("84.50"))


def test_trade_create_and_update_lock_linked_boe_rows_before_licences(company):
    # trade create/update later UPDATE the linked BOE rows (invoice_no stamp): BOE row -> licence -> items, as BOE update does.
    from apps.trade.serializers import LicenseTradeSerializer
    item = _licence_with_item(company)
    b1, b2 = _boe(company, "9990301"), _boe(company, "9990302")
    s = LicenseTradeSerializer(data=_trade_payload(company, item, "LOCK/2026-27/0401", boes=[b1.pk]))
    assert s.is_valid(), s.errors
    with CaptureQueriesContext(connection) as ctx:
        trade = s.save()
    ok, pos = _boe_lock_before_licence_lock(ctx)
    assert ok, ("create", pos)

    line = trade.lines.get()
    u = LicenseTradeSerializer(trade, partial=True, data={"boes": [b2.pk], "lines": [{
        "id": line.pk, "sr_number": item.pk, "mode": "QTY", "qty_kg": "1.000", "cif_fc": "10.00", "amount_inr": "10.00"}]})
    assert u.is_valid(), u.errors
    with CaptureQueriesContext(connection) as ctx:
        u.save()  # b1 is removed (saved), b2 is added (stamped): both must be locked up front
    ok, pos = _boe_lock_before_licence_lock(ctx)
    assert ok, ("update", pos)


def _recon_fixture(company):
    from decimal import Decimal
    from django.contrib.auth import get_user_model
    from apps.bill_of_entry.models import RowDetails
    from apps.trade.serializers import LicenseTradeSerializer
    item = _licence_with_item(company)
    s = LicenseTradeSerializer(data=_trade_payload(company, item, f"LOCK/2026-27/{abs(hash(company.pk)) % 9000 + 1000}"))
    assert s.is_valid(), s.errors
    line = s.save().lines.get()
    row = RowDetails.objects.create(bill_of_entry=_boe(company, "9990401"), sr_number=item, transaction_type="D",
                                    qty=Decimal("1"), cif_fc=Decimal("10"), cif_inr=Decimal("845"))
    user = get_user_model().objects.create_user(username="recon-user", password="x")
    return item, line, row, user


def _assert_licence_before_row_locks(ctx, *models):
    lic, it, sqls = _lock_positions(ctx)
    rows = [i for i in (_first_lock_index(ctx, m) for m in models) if i is not None]
    assert lic is not None and rows, (lic, rows, sqls)
    assert lic < min(rows), ("licence lock must precede the first row lock", lic, rows)
    assert it is None or lic < it, (lic, it)


def test_reconciliation_invoice_boe_create_and_reverse_lock_licence_first(company):
    from decimal import Decimal
    from apps.bill_of_entry.models import RowDetails
    from apps.reconciliation.services.allocation_service import create_invoice_boe_allocation, reverse_invoice_boe_allocation
    from apps.trade.models import LicenseTradeLine
    item, line, row, user = _recon_fixture(company)
    with CaptureQueriesContext(connection) as ctx:
        alloc = create_invoice_boe_allocation(line, row, Decimal("1"), Decimal("10"), Decimal("0"), user)
    _assert_licence_before_row_locks(ctx, LicenseTradeLine, RowDetails)
    with CaptureQueriesContext(connection) as ctx:
        reverse_invoice_boe_allocation(alloc, user, "test")
    lic, it, sqls = _lock_positions(ctx)
    from apps.reconciliation.models import InvoiceBOEAllocation
    _assert_licence_before_row_locks(ctx, InvoiceBOEAllocation)


def test_reconciliation_boe_allotment_create_locks_licence_first(api, company):
    from decimal import Decimal
    from apps.allotment.models import AllotmentItems
    from apps.bill_of_entry.models import RowDetails
    from apps.reconciliation.services.allocation_service import create_boe_allotment_allocation
    from django.contrib.auth import get_user_model
    item = _licence_with_item(company)
    allotment = make_allotment(company, 0)
    assert _allocate(api, allotment, item).status_code == 201
    a_item = AllotmentItems.objects.get(allotment=allotment)
    row = RowDetails.objects.create(bill_of_entry=_boe(company, "9990501"), sr_number=item, transaction_type="D",
                                    qty=Decimal("1"), cif_fc=Decimal("10"), cif_inr=Decimal("845"))
    user = get_user_model().objects.create_user(username="recon-user2", password="x")
    with CaptureQueriesContext(connection) as ctx:
        create_boe_allotment_allocation(row, a_item, Decimal("1"), Decimal("10"), Decimal("0"), user)
    _assert_licence_before_row_locks(ctx, RowDetails, AllotmentItems)
