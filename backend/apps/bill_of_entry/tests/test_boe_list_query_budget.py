"""PERF-001: GET /api/bill-of-entries/ ran ~45 SQL queries per BOE (1,120 for 25 rows on real data).

Two guarantees:
  * parity  - every computed list field equals a plain per-row reference computation, for default and individual-mode licences;
  * budget  - the query count does not grow with the number of BOEs on the page.
"""
import uuid
from datetime import date, timedelta
from decimal import Decimal as D

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from apps.allotment.models import AllotmentModel
from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
from apps.core.constants import DEBIT, GE
from apps.core.models import CompanyModel, HSCodeModel, ItemNameModel, PurchaseStatus
from apps.license.models import LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel
from apps.license.services.effective_cif_mode import effective_source_row_cif_available

pytestmark = pytest.mark.django_db
URL = "/api/bill-of-entries/"


def _enrich(individual_items):
    """Make individual-mode balances non-trivial: outstanding and BOE-linked allotments, a hidden BOE, a zero-CIF row."""
    from apps.allotment.models import AllotmentItems
    from apps.reconciliation.models import ReconciliationLog

    company = individual_items[0].license.exporter
    out = AllotmentModel.objects.create(company=company, item_name="X", required_quantity=D("7"), unit_value_per_unit=D("1"))
    AllotmentItems.objects.create(allotment=out, item=individual_items[0], qty=D("7"), cif_fc=D("35"), cif_inr=D("35"))
    linked = AllotmentModel.objects.create(company=company, item_name="X", required_quantity=D("3"), unit_value_per_unit=D("1"))
    AllotmentItems.objects.create(allotment=linked, item=individual_items[1], qty=D("3"), cif_fc=D("15"), cif_inr=D("15"))
    real = BillOfEntryModel.objects.create(company=company, bill_of_entry_number=f"LNK-{uuid.uuid4().hex[:6]}", bill_of_entry_date=date.today(), exchange_rate=D("83"))
    RowDetails.objects.create(bill_of_entry=real, sr_number=individual_items[1], transaction_type=DEBIT, qty=D("3"), cif_fc=D("15"), cif_inr=D("1245"))
    real.allotment.add(linked)
    hidden = BillOfEntryModel.objects.create(company=company, bill_of_entry_number=f"HID-{uuid.uuid4().hex[:6]}", bill_of_entry_date=date.today(), exchange_rate=D("83"), invoice_no="OTH")
    RowDetails.objects.create(bill_of_entry=hidden, sr_number=individual_items[0], transaction_type=DEBIT, qty=D("9"), cif_fc=D("45"), cif_inr=D("3735"))
    ReconciliationLog.objects.create(bill_of_entry=hidden, action=ReconciliationLog.ACTION_HIDE_BOE)


def _build(n_boes, rich=False):
    company = CompanyModel.objects.create(iec=f"91{uuid.uuid4().int % 10**8:08d}", name="Budget Co")
    status, _ = PurchaseStatus.objects.get_or_create(code=GE, defaults={"label": "Global Exim"})
    hs, _ = HSCodeModel.objects.get_or_create(hs_code="39021000")
    name = ItemNameModel.objects.create(name=f"BUDGET ITEM {uuid.uuid4().hex[:6]}")

    def licence(number, individual):
        lic = LicenseDetailsModel.objects.create(
            license_number=number, exporter=company, purchase_status=status, individual_item_cif_override=individual,
            license_date=date.today() - timedelta(days=1), license_expiry_date=date.today() + timedelta(days=90))
        LicenseExportItemModel.objects.create(license=lic, cif_fc=D("1000"))
        items = []
        for serial in (1, 2):
            i = LicenseImportItemsModel.objects.create(license=lic, serial_number=serial, description=f"line {serial}", hs_code=hs,
                                                       quantity=D("500"), available_quantity=D("500"), cif_fc=D("400"))
            i.items.add(name)
            items.append(i)
        return items

    default_items = licence(f"BUD-DEF-{uuid.uuid4().hex[:6]}", None)
    individual_items = licence(f"BUD-IND-{uuid.uuid4().hex[:6]}", True)
    if rich:
        _enrich(individual_items)
        zero = licence(f"BUD-ZERO-{uuid.uuid4().hex[:6]}", True)
        LicenseImportItemsModel.objects.filter(pk=zero[0].pk).update(cif_fc=D("0"))   # a zero-CIF row in individual mode
        zero_boe = BillOfEntryModel.objects.create(company=company, bill_of_entry_number=f"ZER-{uuid.uuid4().hex[:6]}", bill_of_entry_date=date.today(), exchange_rate=D("83"))
        for it in zero:
            RowDetails.objects.create(bill_of_entry=zero_boe, sr_number=it, transaction_type=DEBIT, qty=D("2"), cif_fc=D("4"), cif_inr=D("332"))
    for k in range(n_boes):
        b = BillOfEntryModel.objects.create(company=company, bill_of_entry_number=f"BUD-{uuid.uuid4().hex[:8]}", bill_of_entry_date=date.today() - timedelta(days=k),
                                            exchange_rate=D("83"), planning_target_item=name, planning_mapping_status="MAPPED")
        for item in (default_items[k % 2], individual_items[k % 2]):
            RowDetails.objects.create(bill_of_entry=b, sr_number=item, transaction_type=DEBIT, qty=D("5"), cif_fc=D("10"), cif_inr=D("830"))
        a = AllotmentModel.objects.create(company=company, item_name="X", required_quantity=D("1"), unit_value_per_unit=D("1"))
        b.allotment.add(a)


def _client():
    c = APIClient()
    c.force_authenticate(get_user_model().objects.create_superuser(username=f"u{uuid.uuid4().hex[:6]}", email=f"b{uuid.uuid4().hex[:6]}@example.com", password="x"))
    return c


def _list(client, **params):
    with CaptureQueriesContext(connection) as q:
        r = client.get(URL, {"page_size": 50, **params}, HTTP_HOST="localhost")
    assert r.status_code == 200, r.content[:300]
    return r.json()["results"], len(q)


def test_list_fields_equal_the_per_row_reference():
    _build(6, rich=True)
    results, _ = _list(_client())
    assert len(results) == 8   # 6 + the linked and zero-CIF BOEs (the hidden BOE is not listed as it carries the OTH invoice marker)
    seen_modes = set()
    for boe in results:
        model = BillOfEntryModel.objects.get(pk=boe["id"])
        rows = list(RowDetails.objects.filter(bill_of_entry=model).select_related("sr_number__license"))
        assert D(str(boe["total_fc"])) == sum(r.cif_fc for r in rows)
        assert D(str(boe["total_inr"])) == sum(r.cif_inr for r in rows)
        assert D(str(boe["total_quantity"])) == sum(r.qty for r in rows)
        assert sorted(boe["licenses"].split(", ")) == sorted(r.sr_number.license.license_number for r in rows)
        for api_row in boe["item_details"]:
            rd = next(r for r in rows if r.id == api_row["id"])
            item = rd.sr_number
            reference = effective_source_row_cif_available(licence=item.license, item=item,
                                                           legacy_available=lambda i=item: D(str(i.available_value_calculated or 0)))
            assert D(api_row["authoritative_available_cif"]) == reference, (api_row["license_number"], api_row["authoritative_available_cif"], reference)
            assert api_row["purchase_status"] == item.license.purchase_status.code
            seen_modes.add(item.license.individual_item_cif_override)
    assert seen_modes == {None, True}, "fixture must exercise both the default and the individual-item CIF modes"


def test_query_count_does_not_grow_with_the_number_of_boes():
    _build(3)
    _, small = _list(_client())
    _build(12)  # 15 BOEs in total now
    _, large = _list(_client())
    assert large - small <= 6, f"query count grew from {small} (3 BOEs) to {large} (15 BOEs): per-BOE queries are back"


def test_absolute_query_budget_for_a_full_page():
    _build(25)
    _, n = _list(_client())
    assert n <= 60, f"{n} queries for 25 BOEs"


def test_detail_endpoint_returns_the_same_values_as_the_list():
    _build(2, rich=True)
    client = _client()
    listed, _ = _list(client)
    for boe in listed:
        r = client.get(f"{URL}{boe['id']}/", HTTP_HOST="localhost")
        assert r.status_code == 200
        detail = r.json()
        assert {x["id"]: x["authoritative_available_cif"] for x in detail["item_details"]} == {x["id"]: x["authoritative_available_cif"] for x in boe["item_details"]}
        assert (detail["total_fc"], detail["total_inr"], detail["total_quantity"], detail["unit_price"]) == (boe["total_fc"], boe["total_inr"], boe["total_quantity"], boe["unit_price"])


def test_report_counts():
    """Informational: prints the measured query counts (see PERF-001)."""
    _build(25)
    _, n25 = _list(_client())
    print("BOE_LIST_QUERIES_25", n25)
    assert n25 <= 60
