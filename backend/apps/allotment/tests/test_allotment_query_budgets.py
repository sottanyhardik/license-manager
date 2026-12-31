"""Query-count budgets (N=1 vs N=20) for every allotment endpoint.

Each test builds an allotment with one detail row and another with twenty,
warms the request path once, then asserts the second request issues no more
queries than the first (plus a tiny fixed allowance where stated).
"""
import time
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.allotment.models import AllotmentItems, AllotmentModel
from apps.core.models import CompanyModel, ItemNameModel
from apps.license.models import LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel, LicenseItemPlan

pytestmark = pytest.mark.django_db
User = get_user_model()


@pytest.fixture
def api():
    user = User.objects.create_user(username="budget-user", password="test-pass-123")
    group, _ = Group.objects.get_or_create(name="ALLOTMENT_MANAGER")
    user.groups.add(group)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
    return client


@pytest.fixture
def company():
    return CompanyModel.objects.create(iec="8080808080", name="Budget Co")


_seq = iter(range(1, 10_000))


def make_item(company, *, qty="500.000", cif="5000.00"):
    n = next(_seq)
    lic = LicenseDetailsModel.objects.create(
        license_number=f"BUD-{n:05d}", exporter=company,
        license_date=date.today() - timedelta(days=1), license_expiry_date=date.today() + timedelta(days=90),
    )
    LicenseExportItemModel.objects.create(license=lic, cif_fc=Decimal(cif))
    item = LicenseImportItemsModel.objects.create(
        license=lic, serial_number=1, description="Budget Item",
        quantity=Decimal(qty), available_quantity=Decimal(qty), condition_type="",
    )
    lic.balance.balance_cif = Decimal(cif)
    lic.balance.save(update_fields=["balance_cif"])
    return item


def make_allotment(company, n_details, *, target=None):
    allot = AllotmentModel.objects.create(
        company=company, item_name="Budget Item", required_quantity=Decimal("100000.000"),
        unit_value_per_unit=Decimal("10.000"), planning_target_item=target,
    )
    for _ in range(n_details):
        AllotmentItems.objects.create(
            allotment=allot, item=make_item(company), qty=Decimal("1.000"),
            cif_fc=Decimal("10.00"), cif_inr=Decimal("830.00"),
        )
    return allot


def measure(fn):
    with CaptureQueriesContext(connection) as ctx:
        t0 = time.perf_counter()
        response = fn()
        ms = (time.perf_counter() - t0) * 1000
    return response, len(ctx), ms


def assert_bounded(label, fn_small, fn_large, allowance=0, ok=(200,)):
    fn_small()  # warm ContentTypes / permission caches
    r1, q1, t1 = measure(fn_small)
    r2, q2, t2 = measure(fn_large)
    print(f"QBUDGET {label}: N=1 -> {q1}q {t1:.0f}ms ; N=20 -> {q2}q {t2:.0f}ms")
    assert r1.status_code in ok and r2.status_code in ok, (r1.status_code, r2.status_code, getattr(r2, "data", None))
    assert q2 <= q1 + allowance, f"{label}: {q1} queries at N=1 but {q2} at N=20"


def test_retrieve_detail(api, company):
    a1, a20 = make_allotment(company, 1), make_allotment(company, 20)
    assert_bounded("retrieve", lambda: api.get(f"/api/allotments/{a1.id}/"), lambda: api.get(f"/api/allotments/{a20.id}/"))


def test_list_with_many_details(api, company):
    make_allotment(company, 1)
    one = lambda: api.get("/api/allotments/", {"type": "AT", "is_boe": "all", "is_allotted": "all"})
    r1, q1, t1 = measure(one)
    for _ in range(19):
        make_allotment(company, 2)
    r2, q2, t2 = measure(one)
    print(f"QBUDGET list: 1 row -> {q1}q {t1:.0f}ms ; 20 rows -> {q2}q {t2:.0f}ms")
    assert r2.data["count"] == 20 and q2 <= q1 + 1


def test_allocation_initialization(api, company):
    def build(n):
        target = ItemNameModel.objects.create(name=f"TARGET-{n}-{next(_seq)}")
        allot = make_allotment(company, 0, target=target)
        for _ in range(n):
            item = make_item(company)
            LicenseItemPlan.objects.create(
                license=item.license, import_item=item, item_name=target,
                planned_quantity=Decimal("10.000"), unit_price=Decimal("1.00"), planned_cif_fc=Decimal("10.00"),
                remaining_quantity=Decimal("10.000"), remaining_cif_fc=Decimal("10.00"),
            )
        return allot
    a1, a20 = build(1), build(20)
    assert_bounded("allocation-initialization", lambda: api.get(f"/api/allotment-actions/{a1.id}/allocation-initialization/"),
                   lambda: api.get(f"/api/allotment-actions/{a20.id}/allocation-initialization/"))


def test_available_licenses_actual(api, company):
    a = make_allotment(company, 0)
    make_item(company)
    url = f"/api/allotment-actions/{a.id}/available-licenses/"
    small = lambda: api.get(url, {"page_size": 1})
    small()
    r1, q1, t1 = measure(small)
    for _ in range(19):
        make_item(company)
    r2, q2, t2 = measure(lambda: api.get(url, {"page_size": 50}))
    print(f"QBUDGET available-licenses ACTUAL: 1 row -> {q1}q {t1:.0f}ms ; 20 rows -> {q2}q {t2:.0f}ms")
    assert len(r2.data["available_items"]) >= 20, r2.data
    assert q2 <= q1 + 2


def test_generate_pdf(api, company):
    a1, a20 = make_allotment(company, 1), make_allotment(company, 20)
    assert_bounded("generate-pdf", lambda: api.get(f"/api/allotment-actions/{a1.id}/generate-pdf/"),
                   lambda: api.get(f"/api/allotment-actions/{a20.id}/generate-pdf/"))


def test_grouped_export_xlsx(api, company):
    make_allotment(company, 1)
    one = lambda: api.get("/api/allotments/download/", {"_export": "xlsx", "type": "AT", "is_boe": "all", "is_allotted": "all"})
    one()
    r1, q1, t1 = measure(one)
    for _ in range(19):
        make_allotment(company, 2)
    r2, q2, t2 = measure(one)
    print(f"QBUDGET export-xlsx: 1 allotment -> {q1}q {t1:.0f}ms ; 20 -> {q2}q {t2:.0f}ms")
    assert r1.status_code == r2.status_code == 200
    assert q2 <= q1


def test_allocate_items_response_and_delete(api, company):
    def build(n):
        allot = make_allotment(company, n)
        return allot, make_item(company)
    (a1, i1), (a20, i20) = build(1), build(20)

    def allocate(a, i):
        return lambda: api.post(f"/api/allotment-actions/{a.id}/allocate-items/",
                                {"allocations": [{"item_id": i.id, "qty": "1", "cif_fc": "10.00"}]}, format="json")
    r1, q1, t1 = measure(allocate(a1, i1))
    r2, q2, t2 = measure(allocate(a20, i20))
    print(f"QBUDGET allocate-items: 1 existing -> {q1}q {t1:.0f}ms ; 20 existing -> {q2}q {t2:.0f}ms")
    assert r1.status_code == r2.status_code == 201, (r1.data, r2.data)
    assert q2 <= q1 + 1


def test_available_licenses_allotment_payload_with_many_details(api, company):
    """The echoed allotment (nested allotment_details) must not add per-detail queries."""
    a1, a20 = make_allotment(company, 1), make_allotment(company, 20)
    make_item(company)
    assert_bounded("available-licenses/allotment-details",
                   lambda: api.get(f"/api/allotment-actions/{a1.id}/available-licenses/"),
                   lambda: api.get(f"/api/allotment-actions/{a20.id}/available-licenses/"))


def test_available_licenses_legacy_cif_matches_licence_balance(api, company):
    """Batched legacy CIF must equal the licence's live financial balance (and stay >= 0)."""
    allotment = make_allotment(company, 0)
    held = make_item(company, qty="500.000", cif="5000.00")
    other = make_allotment(company, 0)
    AllotmentItems.objects.create(allotment=other, item=held, qty=Decimal("10.000"), cif_fc=Decimal("100.00"), cif_inr=Decimal("0"))
    rows = api.get(f"/api/allotment-actions/{allotment.id}/available-licenses/").data["available_items"]
    row = next(r for r in rows if r["source_row_id"] == held.id)
    held.license.refresh_from_db()
    expected = max(held.license.get_balance_cif, Decimal("0"))
    assert Decimal(row["raw_available_cif"]) == expected == Decimal("4900.00")


def make_individual_item(company, *, item_cif="400.00"):
    """An individual-CIF licence (override True) with its own CIF on the row."""
    item = make_item(company)
    LicenseDetailsModel.objects.filter(pk=item.license_id).update(individual_item_cif_override=True)
    LicenseImportItemsModel.objects.filter(pk=item.pk).update(cif_fc=Decimal(item_cif))
    return item


def test_available_licenses_individual_cif_is_bounded_and_unchanged(api, company):
    from apps.license.services.effective_cif_mode import effective_source_row_cif_available
    a = make_allotment(company, 0)
    held = make_individual_item(company)
    # Part of this row's own CIF is already allotted elsewhere.
    AllotmentItems.objects.create(
        allotment=make_allotment(company, 0), item=held, qty=Decimal("10.000"),
        cif_fc=Decimal("100.00"), cif_inr=Decimal("0"),
    )
    url = f"/api/allotment-actions/{a.id}/available-licenses/"
    small = lambda: api.get(url, {"page_size": 1})
    small()
    r1, q1, t1 = measure(small)
    items = [held] + [make_individual_item(company, item_cif=str(100 + i)) for i in range(19)]
    zero_cif = make_individual_item(company, item_cif="0.00")  # no CIF of its own -> licence balance
    items.append(zero_cif)
    r2, q2, t2 = measure(lambda: api.get(url, {"page_size": 50}))
    print(f"QBUDGET available-licenses INDIVIDUAL: 1 row -> {q1}q {t1:.0f}ms ; 21 rows -> {q2}q {t2:.0f}ms")

    rows = {r["source_row_id"]: r for r in r2.data["available_items"]}
    assert all(item.id in rows for item in items)
    assert all(rows[item.id]["cif_mode"] == "INDIVIDUAL" for item in items)
    # Batching must not change any value: compare with the per-row projection.
    for item in items:
        fresh = LicenseImportItemsModel.objects.select_related("license").get(pk=item.pk)
        expected = effective_source_row_cif_available(
            licence=fresh.license, item=fresh, legacy_available=lambda: Decimal("0"),
        )
        assert Decimal(rows[item.id]["raw_available_cif"]) == expected, item.id
    assert Decimal(rows[held.id]["raw_available_cif"]) == Decimal("300.00")
    assert Decimal(rows[zero_cif.id]["raw_available_cif"]) == Decimal("5000.00")
    assert q2 <= q1 + 2, f"{q1} queries at 1 row but {q2} at 21 rows"
